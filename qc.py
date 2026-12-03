"""SHOBS-DATA M5: the quality check. Looks at every light frame of a night before anyone reduces it.

Frames are only READ: never moved, changed or deleted (John, 3 Dec 2026). The result is one small JSON file in the
night folder (night_quality.json); for a folder outside the library it goes in ~/.shobs/data_quality/ instead, so
nothing is ever written into someone else's folder. SHOBS-P and FLUX may read the file later (M6); without it they
work as today.

Per frame:
  starlight lost  stars are matched ON THE SKY through each frame's own WCS (that copes with a meridian flip, a
                  recentre and field rotation), each star's aperture flux is compared with its own best (90th
                  percentile) over the night, and the frame's loss is the median over its stars, in magnitudes.
                  Checked on 2Dec26 HD 219134 against SHOBS-P 2.3.6's comp star: slope 0.95, scatter 0.03 mag.
                  Frames with no WCS fall back on matching by pixel shift (no rotation).
  sky level       the background in ADU (judged only for exposures of 5 s or more: shorter frames show the bias)
  star size       half-flux radius (HFR) of the brightest unsaturated stars, in arcseconds when the scale is known
  star shape      elongation (long ÷ short axis) of the same stars; not judged when the stars are defocused donuts
  target          found by its position (name with J-coordinates, a cached SIMBAD answer with proper motion, or
                  none): the nearest source to where the frame's WCS puts it; its raw peak against the linear limit
Per night: gaps between frames (a gap where the field turns ~180° is named as the meridian flip), and the verdict:
  ✖ Don't bother   cloud-hit frames above the "don't bother" share, or fewer usable frames than the minimum
  ⚠ Marginal       cloud-hit frames above the "marginal" share, or the target off the frame / over the linear limit
                   on more than that share
  ✔ Worth reducing otherwise
Everything else is a plain note (house rule: ⚠/✖ only for the night's verdict)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.parse
import urllib.request
import warnings
from datetime import datetime, timezone

import numpy as np

import fitsinfo
import settings

RESULT_NAME = "night_quality.json"
FORMAT = "shobs-data-quality"
FORMAT_VERSION = 1
OK, MARGINAL, BAD = "ok", "marginal", "bad"
VERDICT_WORDS = {OK: "✔ Worth reducing", MARGINAL: "⚠ Marginal", BAD: "✖ Don't bother"}

# the limits on the Settings page: key → (default, low, high, whole number?)
LIMITS = {
    "qc_cloud_mag": (0.50, 0.05, 5.0, False),
    "qc_marginal_pct": (20, 1, 99, True),
    "qc_bother_pct": (80, 2, 100, True),
    "qc_min_usable": (20, 1, 100000, True),
    "qc_gap_min": (10, 1, 1440, True),
    "qc_grow_pct": (30, 5, 500, True),
    "qc_elong": (1.5, 1.05, 10.0, False),
}
LINEAR_FROM = ("flux", "typed")        # qc_linear: the SHOBS-FLUX camera profile, or the number typed (qc_linear_adu)
SKY_MIN_EXPTIME = 5.0                  # s: shorter frames show the bias level, not the sky
MATCH_ARCSEC = 8.0                     # a star in a frame matches a reference star within this, after the frame's shift
TARGET_ARCSEC = 15.0                   # the target is the nearest source this close to its predicted place…
TARGET_WIDE_ARCSEC = 60.0              # …or, failing that, the brightest within this
EXTINCTION = 0.20                      # mag per airmass: a frame's light is first put back to airmass 1 with this, so
                                       # a target sinking in the west is not taken for cloud (only frames whose
                                       # airmass is known: AIRMASS in the header, or the site and the frame's WCS)


class Stopped(Exception):
    pass


# ---- limits ---------------------------------------------------------------------------------------------------------
def limit(prefs: dict, key: str):
    """A limit from the settings, checked; the default for anything missing or out of range."""
    d, lo, hi, whole = LIMITS[key]
    v = prefs.get(key, d)
    try:
        v = float(v)
    except (TypeError, ValueError, OverflowError):
        return d
    if not math.isfinite(v) or not lo <= v <= hi:
        return d
    return int(round(v)) if whole else round(v, 3)


def limits(prefs: dict) -> dict:
    out = {k: limit(prefs, k) for k in LIMITS}
    if out["qc_bother_pct"] <= out["qc_marginal_pct"]:          # nonsense pair: both back to their defaults
        out["qc_marginal_pct"], out["qc_bother_pct"] = LIMITS["qc_marginal_pct"][0], LIMITS["qc_bother_pct"][0]
    out["qc_linear"] = prefs.get("qc_linear") if prefs.get("qc_linear") in LINEAR_FROM else "flux"
    out["qc_linear_adu"] = linear_typed(prefs.get("qc_linear_adu"))
    return out


def linear_typed(v):
    try:
        n = int(float(str(v).replace(",", "")))
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 100 <= n <= 10_000_000 else None


def flux_linear_limit(header: dict) -> tuple[float | None, str]:
    """The linear limit from SHOBS-FLUX's camera profile for this frame's camera, gain, offset and binning:
    (ADU, words) or (None, why not)."""
    try:
        import shobs_profile as sp
        key = sp.setup_key(header)
        prof = sp.find_camera_profile(key["camera_id"])
    except Exception as exc:                      # a damaged profile folder must not stop the check
        settings.log(f"quality check: no camera profile: {exc!r}")
        return None, "the SHOBS-FLUX camera profile could not be read"
    if not prof:
        return None, f"SHOBS-FLUX has no camera profile for {key['camera_id']}"
    v = None
    for ch in (None, "G"):
        v, _rec = sp.camera_value(prof, "linear_limit_adu", ch)
        if v is not None:
            break
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None, f"the SHOBS-FLUX profile {key['camera_id']} has no linear limit yet"
    if not math.isfinite(v) or v <= 0:
        return None, f"the SHOBS-FLUX profile {key['camera_id']} has no linear limit yet"
    return v, f"SHOBS-FLUX profile {key['camera_id']}"


# ---- where is the target -------------------------------------------------------------------------------------------
_JNAME = re.compile(r"J(\d{6})\.?(\d*)\s*([+-])(\d{6})\.?(\d*)(?!\d)", re.I)


def coords_from_name(name: str):
    """RA, Dec (degrees) from a J-coordinate name: 2MASS J02481220+5052548 (hhmmss.ss ddmmss.s, the dots left out)
    or APASS J024812.2+505255."""
    m = _JNAME.search(name or "")
    if not m:
        return None
    r, rf, sg, d, df = m.groups()
    ra = 15 * (int(r[:2]) + int(r[2:4]) / 60 + float(r[4:6] + "." + (rf or "0")) / 3600)
    dec = (int(d[:2]) + int(d[2:4]) / 60 + float(d[4:6] + "." + (df or "0")) / 3600) * (-1 if sg == "-" else 1)
    if not (0 <= ra < 360 and -90 <= dec <= 90) or int(r[2:4]) > 59 or int(d[2:4]) > 59:
        return None
    return ra, dec


def star_name(name: str) -> str:
    """The host star of a planet name (HD 219134 b → HD 219134); other names as they are."""
    n = (name or "").strip()
    return re.sub(r"(?<=[\d)])\s*[b-h]$", "", n).strip() if re.search(r"\d\s*[b-h]$", n) else n


def _target_cache_path() -> str:
    return os.path.join(settings.data_dir(), "data_target_cache.json")


def _target_cache() -> dict:
    try:
        with open(_target_cache_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


SESAME = "https://cds.unistra.fr/cgi-bin/nph-sesame/-oI/SNV?"


def ask_simbad(name: str, timeout: float = 8.0):
    """(ra, dec, pmra mas/yr, pmdec mas/yr) from CDS Sesame, or None (no answer, not known)."""
    try:
        req = urllib.request.Request(SESAME + urllib.parse.quote(name), headers={"User-Agent": settings.WRITTEN_BY})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(100000).decode("utf-8", "replace")
    except Exception as exc:
        settings.log(f"quality check: SIMBAD gave no answer for {name!r}: {exc!r}")
        return None
    pos = re.search(r"^%J\s+([-+]?[\d.]+)\s+([-+]?[\d.]+)", body, re.M)
    if not pos:
        return None
    pm = re.search(r"^%P\s+([-+]?[\d.]+)\s+([-+]?[\d.]+)", body, re.M)
    return (float(pos.group(1)), float(pos.group(2)),
            float(pm.group(1)) if pm else 0.0, float(pm.group(2)) if pm else 0.0)


def target_position(name: str, ask=ask_simbad):
    """(ra, dec, pmra, pmdec, how) for the target, or None. A J-name needs no network; SIMBAD answers are cached
    (a failed lookup is not, so it is tried again next time)."""
    star = star_name(name)
    if not star:
        return None
    c = coords_from_name(star)
    if c:
        return c[0], c[1], 0.0, 0.0, "from its name"
    key = star.lower()
    got = _target_cache().get(key)
    if isinstance(got, list) and len(got) == 4:
        return got[0], got[1], got[2], got[3], "SIMBAD (remembered)"
    ans = ask(star) if ask else None
    if ans is None:
        return None
    try:
        cache = _target_cache()
        cache[key] = list(ans)
        settings.write_json(_target_cache_path(), cache)
    except OSError:
        pass
    return ans[0], ans[1], ans[2], ans[3], "SIMBAD"


def at_epoch(pos, when: datetime | None):
    """The target's place on the night (proper motion from J2000; mas/yr → degrees)."""
    ra, dec, pmra, pmdec = pos[:4]
    if when is None or not (pmra or pmdec):
        return ra, dec
    yrs = (when - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / (365.25 * 86400)
    cd = max(math.cos(math.radians(dec)), 1e-6)
    return ra + pmra * yrs / 3.6e6 / cd, dec + pmdec * yrs / 3.6e6


# ---- one frame ------------------------------------------------------------------------------------------------------
def airmass_of(header: dict, w, shape, when) -> float | None:
    """AIRMASS from the header, else worked out from the site (SITELAT/SITELONG), the frame centre and the time."""
    x = fitsinfo.num(header, "AIRMASS")
    if x and 1.0 <= x < 40:
        return float(x)
    lat, lon = fitsinfo.num(header, "SITELAT"), fitsinfo.longitude(header)
    if lat is None or lon is None or w is None or when is None:
        return None
    try:
        ra, dec = w.all_pix2world([shape[1] / 2], [shape[0] / 2], 0)
        ra, dec = float(ra[0]), float(dec[0])
    except Exception:
        return None
    d = when.timestamp() / 86400 + 2440587.5 - 2451545.0
    lst = (280.46061837 + 360.98564736629 * d + lon) % 360
    ha, dr, la = math.radians((lst - ra) % 360), math.radians(dec), math.radians(lat)
    s = math.sin(la) * math.sin(dr) + math.cos(la) * math.cos(dr) * math.cos(ha)
    alt = math.degrees(math.asin(max(-1.0, min(1.0, s))))
    if alt <= 3:
        return None
    return 1.0 / (math.sin(math.radians(alt)) + 0.50572 * (alt + 6.07995) ** -1.6364)     # Kasten & Young 1989


def _wcs(header: dict):
    """An astropy WCS from the header when it has a usable celestial one, else None."""
    if not header.get("CTYPE1") or not header.get("CTYPE2"):
        return None
    try:
        from astropy.io import fits
        from astropy.wcs import WCS
        h = fits.Header()
        for k, v in header.items():
            if k in ("HISTORY", "COMMENT", "") or isinstance(v, (list, dict)):
                continue
            try:
                h[k] = v
            except (ValueError, KeyError, TypeError):
                continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            w = WCS(h, naxis=2)
        if not w.has_celestial:
            return None
        return w
    except Exception:
        return None


def _rotation(w) -> float | None:
    """The field's position angle in degrees (for telling a meridian flip)."""
    try:
        cd = w.pixel_scale_matrix
        return math.degrees(math.atan2(cd[0, 1], cd[1, 1]))
    except Exception:
        return None


def _scale_arcsec(w, header: dict) -> float | None:
    try:
        if w is not None:
            from astropy.wcs.utils import proj_plane_pixel_scales
            s = float(np.mean(proj_plane_pixel_scales(w))) * 3600
            if 0.01 < s < 100:
                return s
    except Exception:
        pass
    px, fl = fitsinfo.num(header, "XPIXSZ"), fitsinfo.num(header, "FOCALLEN")
    b = fitsinfo.num(header, "XBINNING") or 1
    if px and fl and px > 0 and fl > 0:
        return 206.265 * px * b / fl
    return None


def _background(img: np.ndarray, box: int):
    """Background map (block medians, smoothed back up) and the noise (MAD of what is left)."""
    from scipy import ndimage
    ny, nx = img.shape
    by, bx = max(1, ny // box), max(1, nx // box)
    if ny >= box and nx >= box:
        blocks = img[:by * box, :bx * box].reshape(by, box, bx, box)
        med = np.median(blocks, axis=(1, 3))
        med = ndimage.median_filter(med, size=3, mode="nearest")
        bkg = ndimage.zoom(med, (ny / by, nx / bx), order=1, mode="nearest")[:ny, :nx]
        if bkg.shape != img.shape:
            bkg = np.pad(bkg, ((0, ny - bkg.shape[0]), (0, nx - bkg.shape[1])), mode="edge")
    else:
        bkg = np.full(img.shape, float(np.median(img)), dtype=np.float32)
    rest = (img - bkg)[::3, ::3]
    sig = 1.4826 * float(np.median(np.abs(rest - np.median(rest))))
    return bkg.astype(np.float32), max(sig, 1e-3)


def measure_frame(path: str, header: dict | None = None, data: np.ndarray | None = None) -> dict:
    """Everything the check needs from one light frame. Raises on a frame that cannot be read."""
    from scipy import ndimage
    if data is None:
        from astropy.io import fits
        with fits.open(path, memmap=False) as hd:
            data = hd[0].data
            if header is None:
                header = {k: v for k, v in hd[0].header.items()}
    if header is None:
        header = fitsinfo.read_header(path)
    if data is None or data.ndim < 2:
        raise ValueError("the frame holds no image")
    raw = np.asarray(data if data.ndim == 2 else data[0], dtype=np.float32)
    bayer = isinstance(header.get("BAYERPAT"), str) and header.get("BAYERPAT", "").strip().upper() in (
        "RGGB", "BGGR", "GRBG", "GBRG")
    k = 2 if (bayer or raw.shape[1] > 2500) else 1         # Bayer: 2×2 superpixels; big mono frames: 2×2 bins
    if k == 2:
        ny, nx = raw.shape[0] // 2 * 2, raw.shape[1] // 2 * 2
        r = raw[:ny, :nx]
        img = r[0::2, 0::2] + r[0::2, 1::2] + r[1::2, 0::2] + r[1::2, 1::2]
    else:
        img = raw.copy()
    bkg, sig = _background(img, 64 if img.shape[1] > 600 else 32)
    sub = img - bkg
    minarea = 12 if img.shape[1] > 600 else 5
    lab, n = ndimage.label(sub > 5 * sig)
    stars = []
    satv = fitsinfo.num(header, "DATAMAX", "SATURATE")
    sat_raw = 0.95 * (satv if satv and satv > 0 else (65535.0 if float(raw.max()) > 4096 else float(raw.max())))
    if n:
        idx = np.arange(1, n + 1)
        npix = ndimage.sum_labels(np.ones_like(sub), lab, idx)
        keep = idx[npix >= minarea]
        if len(keep):
            flux = ndimage.sum_labels(sub, lab, keep)
            order = keep[np.argsort(flux)[::-1]][:150]
            objs = ndimage.find_objects(lab)
            for lb in order:
                sl = objs[lb - 1]
                cut = sub[sl]
                m = lab[sl] == lb
                w = np.where(m, np.clip(cut, 0, None), 0.0)
                tot = float(w.sum())
                if tot <= 0:
                    continue
                yy, xx = np.mgrid[sl[0], sl[1]]
                cx, cy = float((w * xx).sum() / tot), float((w * yy).sum() / tot)
                dx, dy = xx - cx, yy - cy
                x2, y2, xy = (w * dx * dx).sum() / tot, (w * dy * dy).sum() / tot, (w * dx * dy).sum() / tot
                tr, det = x2 + y2, x2 * y2 - xy * xy
                disc = math.sqrt(max(tr * tr / 4 - det, 0.0))
                a2, b2 = tr / 2 + disc, max(tr / 2 - disc, 1e-6)
                rsl = (slice(sl[0].start * k, sl[0].stop * k), slice(sl[1].start * k, sl[1].stop * k))
                rpeak = float(raw[rsl].max())
                stars.append({"x": cx, "y": cy, "iso": tot, "elong": math.sqrt(a2 / b2), "rpeak": rpeak,
                              "sat": rpeak >= sat_raw, "npix": int(m.sum())})
    good = [s for s in stars if not s["sat"]][:60]
    hfr = None
    donut = False
    if good:
        rads, centres = [], 0
        for q, s in enumerate(good[:25]):
            r = _hfr(sub, s["x"], s["y"], max(6.0, 3 * math.sqrt(s["npix"] / math.pi)))
            if r:
                rads.append(r)
            if q < 8 and _hollow(sub, s["x"], s["y"], r):      # the brightest few: faint ones are too noisy
                centres += 1
        hfr = float(np.median(rads)) if rads else None
        top = min(len(good), 8)
        donut = top >= 3 and centres >= 0.5 * top
    rap = min(max(3.0 * (hfr or 2.0), 3.0), 60.0)
    for s in stars:
        s["flux"] = _aperture(sub, s["x"], s["y"], rap)
    w = _wcs(header)
    scale = _scale_arcsec(w, header)
    when = fitsinfo.date_obs(header)
    exp = fitsinfo.num(header, "EXPTIME", "EXPOSURE")
    am = airmass_of(header, w, raw.shape, when)
    return {
        "file": os.path.basename(path), "time": when, "exptime": exp,
        "sky": float(np.median(bkg)) / (k * k), "noise": sig / k,
        "hfr_px": (hfr * k) if hfr else None, "scale": scale,
        "hfr_arcsec": (hfr * k * scale) if (hfr and scale) else None,
        "elong": float(np.median([s["elong"] for s in good[:25]])) if good else None,
        "donut": donut, "n_stars": len(stars),
        "stars": [{"x": (s["x"] + 0.5) * k - 0.5, "y": (s["y"] + 0.5) * k - 0.5, "flux": s["flux"],
                   "rpeak": s["rpeak"], "sat": s["sat"]} for s in stars],
        "wcs": w, "rotation": _rotation(w) if w is not None else None, "shape": raw.shape, "airmass": am,
        "header": header,
    }


def _cutout(sub, x, y, r):
    ny, nx = sub.shape
    x0, x1 = max(int(x - r - 1), 0), min(int(x + r + 2), nx)
    y0, y1 = max(int(y - r - 1), 0), min(int(y + r + 2), ny)
    c = sub[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    return c, np.hypot(xx - x, yy - y)


def _aperture(sub, x, y, r) -> float:
    c, d = _cutout(sub, x, y, r)
    return float(c[d <= r].sum())


def _hfr(sub, x, y, r) -> float | None:
    c, d = _cutout(sub, x, y, r)
    inside = d <= r
    v, dd = np.clip(c[inside], 0, None), d[inside]
    tot = v.sum()
    if tot <= 0:
        return None
    o = np.argsort(dd)
    cum = np.cumsum(v[o])
    i = int(np.searchsorted(cum, tot / 2))
    return float(dd[o][min(i, len(o) - 1)]) or 0.5


def _hollow(sub, x, y, hfr) -> bool:
    """A defocused donut: the middle is clearly darker than the ring."""
    if not hfr or hfr < 2.5:
        return False
    c, d = _cutout(sub, x, y, 2 * hfr)
    mid = c[d <= max(1.0, 0.3 * hfr)]
    ring = c[(d > 0.6 * hfr) & (d <= 1.4 * hfr)]
    if not len(mid) or not len(ring):
        return False
    return float(np.mean(mid)) < 0.6 * float(np.percentile(ring, 90))


# ---- the night ------------------------------------------------------------------------------------------------------
def light_files(folders: list) -> list:
    out = []
    for f in folders:
        try:
            names = sorted(os.listdir(f))
        except OSError:
            continue
        for n in names:
            p = os.path.join(f, n)
            if n.lower().endswith((".fit", ".fits", ".fts")) and os.path.isfile(p):
                out.append(p)
    return out


def _sky_xy(fr):
    s = fr["stars"][:80]
    if not s:
        return None
    xy = np.array([[t["x"], t["y"]] for t in s])
    if fr["wcs"] is not None:
        try:
            ra, dec = fr["wcs"].all_pix2world(xy[:, 0], xy[:, 1], 0)
            return np.c_[ra, dec], True
        except Exception:
            pass
    return xy, False


def starlight_loss(frames: list) -> list:
    """Per frame: magnitudes lost against the night's clearest, or None (could not be matched)."""
    pts = [_sky_xy(f) for f in frames]
    on_sky = all(p is None or p[1] for p in pts)
    if not on_sky:                                  # one frame without a WCS: everyone by pixels
        pts = [None if not f["stars"] else (np.array([[t["x"], t["y"]] for t in f["stars"][:80]]), False)
               for f in frames]
    best = max(range(len(frames)), key=lambda i: 0 if pts[i] is None else len(pts[i][0]), default=None)
    if best is None or pts[best] is None:
        return [None] * len(frames)
    R = pts[best][0][:60]
    if on_sky:
        cd = math.cos(math.radians(float(np.mean(R[:, 1]))))
        scale = 3600.0
    else:
        cd, scale = 1.0, 1.0
    arcsec_px = next((f["scale"] for f in frames if f.get("scale")), 1.0)
    tol = MATCH_ARCSEC if on_sky else max(3.0, MATCH_ARCSEC / arcsec_px)
    binw = tol * 0.75
    table = np.full((len(frames), len(R)), np.nan)
    for i, (f, p) in enumerate(zip(frames, pts)):
        if p is None:
            continue
        a = p[0][:40]
        am = f.get("airmass")
        back = 10 ** (0.4 * EXTINCTION * (am - 1.0)) if am else 1.0      # the light back at airmass 1
        fl = [t["flux"] * back for t in f["stars"][:40]]
        sat = [t["sat"] for t in f["stars"][:40]]
        dx = ((R[None, :, 0] - a[:, None, 0]) * cd * scale).ravel()
        dy = ((R[None, :, 1] - a[:, None, 1]) * scale).ravel()
        span = 900.0 if on_sky else 4000.0
        ok = (np.abs(dx) < span) & (np.abs(dy) < span)
        if not ok.any():
            continue
        H, xe, ye = np.histogram2d(dx[ok], dy[ok], bins=[np.arange(-span, span + binw, binw)] * 2)
        j, k = np.unravel_index(H.argmax(), H.shape)
        if H[j, k] < 3:
            continue
        ox, oy = xe[j] + binw / 2, ye[k] + binw / 2
        for q, (pt, fx, st) in enumerate(zip(a, fl, sat)):
            d = np.hypot((R[:, 0] - pt[0]) * cd * scale - ox, (R[:, 1] - pt[1]) * scale - oy)
            m = int(d.argmin())
            if d[m] < tol * 1.5 and not st and fx > 0 and np.isnan(table[i, m]):
                table[i, m] = fx
    seg = segments(frames)
    good_cols = np.sum(~np.isnan(table), axis=0) >= 3
    table = table[:, good_cols]
    if not table.shape[1]:
        return [None] * len(frames)
    out = [None] * len(frames)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        whole = np.nanpercentile(table, 90, axis=0)
        for g in sorted(set(seg)):
            rows = [i for i in range(len(frames)) if seg[i] == g]
            part = table[rows]
            # each star against its own best IN THIS POINTING: after a flip or recentre a star sits elsewhere on the
            # chip, and uncalibrated frames lose light towards the edges (vignetting), so pointings are not mixed
            top = np.nanpercentile(part, 90, axis=0) if len(rows) >= 5 else whole
            seen = np.sum(~np.isnan(part), axis=0)
            top = np.where(seen >= min(3, len(rows)), top, np.nan) if len(rows) >= 5 else top
            for i in rows:
                row = table[i]
                ok = ~np.isnan(row) & ~np.isnan(top)
                if ok.sum() >= 3:
                    out[i] = float(np.median(-2.5 * np.log10(row[ok] / top[ok])))
    vals = [v for v in out if v is not None]
    if vals:                                       # 0 = the clearest frames of the night
        zero = float(np.percentile(vals, 5))
        out = [None if v is None else max(v - zero, 0.0) for v in out]
    return out


def segments(frames: list) -> list:
    """A pointing number per frame: a new one where the field turns (meridian flip) or moves more than 2′ (a
    recentre), or, with no WCS, shifts more than 100 pixels."""
    out, g, prev = [], 0, None
    for f in frames:
        cur = None
        w = f.get("wcs")
        ny, nx = f["shape"]
        if w is not None:
            try:
                ra, dec = w.all_pix2world([nx / 2], [ny / 2], 0)
                cur = ("sky", float(ra[0]), float(dec[0]), f.get("rotation"))
            except Exception:
                cur = None
        if prev is not None and cur is not None and prev[0] == "sky":
            cd = math.cos(math.radians(cur[2]))
            moved = math.hypot((cur[1] - prev[1]) * cd, cur[2] - prev[2]) * 3600 > 120
            turned = (cur[3] is not None and prev[3] is not None
                      and abs(((cur[3] - prev[3] + 180) % 360) - 180) > 90)
            if moved or turned:
                g += 1
        out.append(g)
        prev = cur if cur is not None else prev
    return out


def find_target(fr: dict, place) -> tuple[bool | None, float | None]:
    """(on the frame?, raw peak) for the target, (None, None) when it cannot be judged."""
    w = fr["wcs"]
    if place is None or w is None:
        return None, None
    try:
        x, y = w.all_world2pix(place[0], place[1], 0)
        x, y = float(x), float(y)
    except Exception:
        return None, None
    ny, nx = fr["shape"]
    if not (math.isfinite(x) and math.isfinite(y)):
        return None, None
    if not (0 <= x < nx and 0 <= y < ny):
        return False, None
    sc = fr.get("scale") or 1.0
    near = [(math.hypot(s["x"] - x, s["y"] - y), s) for s in fr["stars"]]
    close = [p for p in near if p[0] * sc <= TARGET_ARCSEC]
    if close:
        s = min(close, key=lambda p: p[0])[1]
    else:
        wide = [p for p in near if p[0] * sc <= TARGET_WIDE_ARCSEC]
        if not wide:
            return True, None                      # on the chip, too faint (or clouded) to find
        s = max(wide, key=lambda p: p[1]["flux"])[1]
    edge = 8
    on = edge <= s["x"] < nx - edge and edge <= s["y"] < ny - edge
    return on, s["rpeak"]


def _runs(flags: list) -> list:
    out, start = [], None
    for i, f in enumerate(flags + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i - 1))
            start = None
    return out


def local_hm(t: datetime | None) -> str:
    if t is None:
        return "?"
    try:
        return t.astimezone().strftime("%H:%M")
    except (ValueError, OverflowError, OSError):
        return t.strftime("%H:%M")


def _span_words(runs, times, n_min: int = 3, most: int = 3) -> str:
    big = sorted([r for r in runs if r[1] - r[0] + 1 >= n_min], key=lambda r: r[0] - r[1])[:most]
    big.sort()
    return ", ".join(f"{local_hm(times[a])}–{local_hm(times[b])}" for a, b in big)


def check(paths: list, target: str, prefs: dict, step=None, cancel=None, ask=ask_simbad) -> dict:
    """Check one night's light frames (paths). Returns the result (as written to the results file)."""
    lim = limits(prefs)
    frames, skipped = [], []
    for i, p in enumerate(paths):
        if cancel is not None and cancel.is_set():
            raise Stopped()
        if step:
            step(f"frame {i + 1} of {len(paths)}")
        try:
            frames.append(measure_frame(p))
        except Exception as exc:
            settings.log(f"quality check: could not read {p}: {exc!r}")
            skipped.append(os.path.basename(p))
    frames.sort(key=lambda f: (f["time"] is None, f["time"] or datetime.min.replace(tzinfo=timezone.utc)))
    n = len(frames)
    res = {"format": FORMAT, "format_version": FORMAT_VERSION, "written_by": settings.WRITTEN_BY,
           "checked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "target": target,
           "limits": lim, "n_files": len(paths), "skipped": skipped, "frames": [], "checks": [], "notes": []}
    if not n:
        res.update(verdict=BAD, summary="No light frame here could be read.", n_frames=0)
        res["checks"].append(["Frames", f"{len(paths)} files, none readable" if paths else "No light frames found"])
        return res
    if step:
        step("matching the stars across the night")
    loss = starlight_loss(frames)
    times = [f["time"] for f in frames]
    # the target
    pos = target_position(target, ask=ask)
    lin_adu, lin_words = (None, "")
    if lim["qc_linear"] == "typed" and lim["qc_linear_adu"]:
        lin_adu, lin_words = float(lim["qc_linear_adu"]), "typed in Settings"
    else:
        lin_adu, lin_words = flux_linear_limit(frames[0]["header"])
        if lin_adu is None and lim["qc_linear_adu"]:
            lin_adu, lin_words = float(lim["qc_linear_adu"]), f"typed in Settings ({lin_words})"
    tgt = []
    for f in frames:
        place = at_epoch(pos, f["time"]) if pos else None
        tgt.append(find_target(f, place))
    # per frame flags
    cloud = [v is not None and v >= lim["qc_cloud_mag"] for v in loss]
    off = [t[0] is False for t in tgt]
    over = [lin_adu is not None and t[1] is not None and t[1] >= lin_adu for t in tgt]
    usable = [not (c or o or v) for c, o, v in zip(cloud, off, over)]
    hfr = [f["hfr_arcsec"] if f["hfr_arcsec"] is not None else f["hfr_px"] for f in frames]
    unit = "″" if any(f["hfr_arcsec"] for f in frames) else " px"
    donut = sum(f["donut"] for f in frames) > 0.5 * n
    for i, f in enumerate(frames):
        res["frames"].append({
            "file": f["file"], "time": f["time"].strftime("%Y-%m-%dT%H:%M:%SZ") if f["time"] else None,
            "exptime": f["exptime"], "starlight_lost_mag": None if loss[i] is None else round(loss[i], 3),
            "sky_adu": round(f["sky"], 1), "airmass": None if f.get("airmass") is None else round(f["airmass"], 3), "hfr": None if hfr[i] is None else round(hfr[i], 2),
            "elongation": None if f["elong"] is None else round(f["elong"], 2), "stars": f["n_stars"],
            "target_on_frame": tgt[i][0], "target_peak_adu": None if tgt[i][1] is None else round(tgt[i][1]),
            "cloud": cloud[i], "usable": usable[i]})
    exps = sorted({f["exptime"] for f in frames if f["exptime"]})
    exp_words = (f"{exps[0]:g} s" if len(exps) == 1 else f"{exps[0]:g}–{exps[-1]:g} s") if exps else "exposure unknown"
    chk, notes = res["checks"], res["notes"]
    # clouds
    nc = sum(cloud)
    nloss = sum(v is not None for v in loss)
    pct = 100.0 * nc / n
    runs = _runs(cloud)
    if nloss == 0:
        chk.append(["Clouds", "Not judged: too few stars matched from frame to frame"])
    elif nc:
        worst = max(range(n), key=lambda i: -1 if loss[i] is None else loss[i])
        chk.append(["Clouds", f"{nc} frame{'s' * (nc != 1)} cloud-hit ({lim['qc_cloud_mag']:g} mag or more lost)"
                              f"{'; mostly ' + _span_words(runs, times) if _span_words(runs, times) else ''}; "
                              f"worst {loss[worst]:.2f} mag at {local_hm(times[worst])}"])
    else:
        mx = max((v for v in loss if v is not None), default=0.0)
        chk.append(["Clouds", f"None: the most starlight lost on any frame is {mx:.2f} mag"])
    # sky
    sky = [f["sky"] for f in frames]
    if not exps or exps[-1] < SKY_MIN_EXPTIME:
        chk.append(["Sky level", f"Not judged: {exp_words} frames show only the bias level ({np.median(sky):,.0f} ADU)"])
        res["sky_judged"] = False
    else:
        chk.append(["Sky level", f"{min(sky):,.0f}–{max(sky):,.0f} ADU"])
        res["sky_judged"] = True
    # target
    tname = star_name(target) or "the target"
    if pos is None:
        chk.append(["Target on the frame", f"Not judged: where {tname} is could not be found (no J-coordinates in "
                                           "its name and SIMBAD did not answer)"])
    elif not any(t[0] is not None for t in tgt):
        chk.append(["Target on the frame", "Not judged: the frames carry no sky position (WCS)"])
    else:
        noff = sum(off)
        chk.append(["Target on the frame", f"All {n} frames" if not noff else
                    f"Off the frame on {noff} of {n} (from {local_hm(times[off.index(True)])})"])
        if noff:
            notes.append(f"The target is off the frame on {noff} frame{'s' * (noff != 1)}.")
    peaks = [t[1] for t in tgt if t[1] is not None]
    if peaks:
        if lin_adu:
            no = sum(over)
            chk.append(["Target brightness", f"Peak {min(peaks):,.0f}–{max(peaks):,.0f} ADU: " +
                        (f"under the linear limit ({lin_adu:,.0f}, {lin_words}) on every frame" if not no else
                         f"at or over the linear limit ({lin_adu:,.0f}, {lin_words}) on {no} frame"
                         f"{'s' * (no != 1)}")])
            if no:
                notes.append(f"The target is at or over the linear limit on {no} frame{'s' * (no != 1)}.")
        else:
            chk.append(["Target brightness", f"Peak {min(peaks):,.0f}–{max(peaks):,.0f} ADU (no linear limit: "
                                             f"{lin_words}; type one in Settings)"])
    # star size and shape
    hv = [v for v in hfr if v is not None]
    if hv:
        med = float(np.median(hv))
        grown = [v is not None and v > med * (1 + lim["qc_grow_pct"] / 100.0) for v in hfr]
        ng = sum(grown)
        words = f"HFR {np.percentile(hv, 5):.1f}–{np.percentile(hv, 95):.1f}{unit}"
        words += ", steady" if not ng else f"; {ng} frame{'s' * (ng != 1)} {lim['qc_grow_pct']}% or more above typical"
        if donut:
            words += ". Stars defocused on purpose, so shape is not judged"
        chk.append(["Star size", words])
        if ng:
            g = _span_words(_runs(grown), times, n_min=2)
            notes.append(f"Stars grew on {ng} frame{'s' * (ng != 1)}{' (' + g + ')' if g else ''}: focus drift, dew "
                         "or seeing.")
        if not donut:
            ev = [f["elong"] for f in frames if f["elong"] is not None]
            if ev:
                ne = sum(v > lim["qc_elong"] for v in ev)
                chk.append(["Star shape", f"Elongation {np.median(ev):.2f} typical" +
                            (f"; {ne} frame{'s' * (ne != 1)} over {lim['qc_elong']:g}" if ne else ", round stars")])
                if ne:
                    notes.append(f"Stretched stars on {ne} frame{'s' * (ne != 1)}: tracking or wind.")
    else:
        chk.append(["Star size", "Not judged: no unsaturated stars found"])
    # gaps
    gaps = []
    for i in range(1, n):
        a, b = times[i - 1], times[i]
        if a and b and (b - a).total_seconds() > lim["qc_gap_min"] * 60:
            r0, r1 = frames[i - 1]["rotation"], frames[i]["rotation"]
            flip = r0 is not None and r1 is not None and abs(((r1 - r0 + 180) % 360) - 180) > 90
            gaps.append((i, flip, (b - a).total_seconds() / 60))
    if gaps:
        words = "; ".join(f"{local_hm(times[i - 1])}–{local_hm(times[i])} ({m:.0f} min)"
                          f"{', the meridian flip' if fl else ''}" for i, fl, m in gaps[:4])
        chk.append(["Gaps", f"{len(gaps)}: {words}" if len(gaps) > 1 else f"One: {words}"])
    else:
        chk.append(["Gaps", f"None over {lim['qc_gap_min']} min"])
    res["gaps"] = [{"after": frames[i - 1]["file"], "before": frames[i]["file"], "minutes": round(m, 1),
                    "meridian_flip": fl} for i, fl, m in gaps]
    t0, t1 = times[0], times[-1]
    chk.append(["Frames", f"{n} lights, {exp_words}, {local_hm(t0)}–{local_hm(t1)}" +
                (f"; {len(skipped)} could not be read" if skipped else "")])
    if skipped:
        notes.append(f"{len(skipped)} file{'s' * (len(skipped) != 1)} could not be read: "
                     + ", ".join(skipped[:5]) + ("…" if len(skipped) > 5 else ""))
    # the verdict
    nu = sum(usable)
    noff, nover = sum(off), sum(over)
    if pct > lim["qc_bother_pct"] or nu < lim["qc_min_usable"]:
        verdict = BAD
    elif (pct > lim["qc_marginal_pct"] or 100.0 * noff / n > lim["qc_marginal_pct"]
          or 100.0 * nover / n > lim["qc_marginal_pct"]):
        verdict = MARGINAL
    else:
        verdict = OK
    res.update(verdict=verdict, n_frames=n, n_cloud=nc, n_usable=nu, cloud_pct=round(pct, 1),
               linear_limit_adu=lin_adu, linear_limit_from=lin_words, donut=donut)
    res["summary"] = summary(res, runs, times, loss)
    return res


def summary(res: dict, runs, times, loss) -> str:
    n, nc, nu = res["n_frames"], res["n_cloud"], res["n_usable"]
    lim = res["limits"]
    span = _span_words(runs, times)
    if res["verdict"] == BAD:
        if nu < lim["qc_min_usable"]:
            return (f"Only {nu} of {n} frames are usable (the minimum is {lim['qc_min_usable']})"
                    + (f"; {nc} lost {lim['qc_cloud_mag']:g} mag or more of starlight" if nc else "") +
                    ". Not worth reducing.")
        return (f"Cloud most of the run: {nc} of {n} frames lost {lim['qc_cloud_mag']:g} mag or more of starlight"
                + (f" (mostly {span})" if span else "") + ". Not worth reducing.")
    if res["verdict"] == MARGINAL:
        if nc and res["cloud_pct"] > lim["qc_marginal_pct"]:
            return (f"Cloud came and went: {nc} of {n} frames lost {lim['qc_cloud_mag']:g} mag or more of starlight"
                    + (f" (mostly {span})" if span else "") +
                    ". Worth reducing; expect larger error bars than on a clear night.")
        return f"{n - nu} of {n} frames have the target off the frame or over the linear limit. Worth reducing " \
               "with care."
    if nc:
        return f"Mostly clear: {nc} of {n} frames lost {lim['qc_cloud_mag']:g} mag or more of starlight."
    return "Clear all run. Worth reducing."


# ---- the results file -----------------------------------------------------------------------------------------------
def outside_store(folder: str) -> str:
    h = hashlib.sha1(os.path.normcase(os.path.abspath(folder)).encode("utf-8")).hexdigest()[:16]
    return os.path.join(settings.data_dir(), "data_quality", f"{h}.json")


def result_path(folder: str, in_library: bool) -> str:
    return os.path.join(folder, RESULT_NAME) if in_library else outside_store(folder)


def write(folder: str, res: dict, in_library: bool = True) -> str:
    p = result_path(folder, in_library)
    out = dict(res)
    out["folder"] = folder
    settings.write_json(p, out)
    return p


def read(folder: str, in_library: bool = True) -> dict | None:
    """The saved result, None when there is none; a damaged or newer file reads as None with 'problem' logged."""
    p = result_path(folder, in_library)
    try:
        with open(p, encoding="utf-8") as fh:
            got = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        settings.log(f"quality check: could not read {p}: {exc!r}")
        return {"problem": "its results file can't be read"}
    if not isinstance(got, dict) or got.get("format") != FORMAT:
        return {"problem": "its results file is not one SHOBS-DATA wrote"}
    if not isinstance(got.get("format_version"), int) or got["format_version"] > FORMAT_VERSION:
        return {"problem": "its results file was written by a newer SHOBS-DATA"}
    if got.get("verdict") not in VERDICT_WORDS:
        return {"problem": "its results file has no verdict"}
    return got
