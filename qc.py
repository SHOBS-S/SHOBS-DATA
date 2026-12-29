"""SHOBS-DATA M5: the quality check. Looks at every light frame of a night before anyone reduces it.

Frames are only READ: never moved, changed or deleted (John, 3 Dec 2026). The result is one small JSON file in the
night folder (night_quality.json); for a folder outside the library it goes in ~/.shobs/data_quality/ instead, so
nothing is ever written into someone else's folder. SHOBS-P and FLUX may read the file later (M6); without it they
work as today.

Per frame:
  starlight lost  stars are matched ON THE SKY through each frame's own WCS (that copes with a meridian flip, a
                  recentre and field rotation). Each star's light (per second, put back to airmass 1 with 0.2 mag per
                  airmass when the airmass is known) is compared with its own best (90th percentile) within its
                  pointing and its filter/gain/binning; the frame's loss is the median over its stars, in magnitudes.
                  Pointings are kept apart because uncalibrated frames vignette and a recentre moves stars across the
                  vignette; pointings at the SAME place (a pure meridian flip) are tied together again, so a whole
                  pointing under cloud still shows. A frame with too few stars to measure, on a night where others
                  could be, is cloud-hit (lost more than can be measured).
                  Checked on 2Dec26 HD 219134 against SHOBS-P 2.3.6's comp star (slope ~1, scatter 0.04 mag).
                  A night with no WCS at all is matched by pixel shift instead; on a night with WCS, a frame without
                  one is left unjudged.
  sky level       the background in ADU (judged only for exposures of 5 s or more: shorter frames show the bias)
  star size       half-flux radius (HFR) of the brightest unsaturated stars, in arcseconds when every frame's scale
                  is known (WCS, or XPIXSZ and FOCALLEN), else in pixels
  star shape      elongation (long ÷ short axis) of the same stars; not judged when the stars are defocused donuts
  target          found by its position (a name with J-coordinates, a cached SIMBAD answer with proper motion, or
                  none): the source nearest where the frame's WCS puts it, within 15″; its peak (the second-highest
                  raw pixel of its own pixels, so one hot pixel can't count) against the linear limit
Per night: gaps between frames (end of one to start of the next; a gap where the field turns ~180° is named as the
meridian flip), and the verdict:
  Not worth reducing  cloud-hit frames above the "not worth reducing" share, fewer usable frames than the minimum
                      (3 by default), or no stars on any frame
  Marginal            cloud-hit frames above the "marginal" share, the target off the frame / over the linear limit
                      on more than that share, or clouds not judged at all
  Worth reducing      otherwise
1.1.0 (Fable review S-11, X-18, DATA-12): the verdict is a plain word in its own color, as SHOBS-P and SHOBS-FLUX show
it (clouds are not a fault: no ✔/⚠/✖). ⚠ is kept for what needs the user: the target off the frame or over the
linear limit. Everything else is a plain note."""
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
import lco_header
import settings
import shobs_data_link

RESULT_NAME = "night_quality.json"
FORMAT = "shobs-data-quality"
FORMAT_VERSION = 1
OK, MARGINAL, BAD = "ok", "marginal", "bad"
VERDICT_WORDS = dict(shobs_data_link.VERDICT_WORDS)      # 1.1.0: one set of plain words in every app (S-11 / X-18)

# the limits on the Settings page: key → (default, low, high, whole number?, what the box is called)
LIMITS = {
    "qc_cloud_mag": (0.50, 0.05, 5.0, False, "cloud-hit"),
    "qc_marginal_pct": (20, 1, 99, True, "Marginal share"),
    "qc_bother_pct": (80, 2, 100, True, "Not worth reducing share"),
    "qc_min_usable": (3, 1, 100000, True, "usable frames"),       # 1.1.0 (DATA-12): was 20, which condemned every
                                                                  # short clear run (12 x 600 s, an AAVSO snapshot)
    "qc_gap_min": (10, 1, 1440, True, "gap"),
    "qc_grow_pct": (30, 5, 500, True, "star growth"),
    "qc_elong": (1.5, 1.05, 10.0, False, "stretched stars"),
    "qc_drift_px": (250, 10, 5000, True, "field drift"),          # 1.4.2 (#12): #12 suggested 50; John's ordinary nights
                                                                  # (2 and 21 Dec 2026) creep 175 px and reduce well
}
LINEAR_FROM = ("flux", "typed")        # qc_linear: the SHOBS-FLUX camera profile, or the number typed (qc_linear_adu)
SKY_MIN_EXPTIME = 5.0                  # s: shorter frames show the bias level, not the sky
MATCH_ARCSEC = 8.0                     # a star in a frame matches a reference star within this, after the frame's shift
TARGET_ARCSEC = 15.0                   # the target is the nearest source this close to its predicted place
EXTINCTION = 0.20                      # mag per airmass: a frame's light is first put back to airmass 1 with this, so
                                       # a target sinking in the west is not taken for cloud (only frames whose
                                       # airmass is known: AIRMASS in the header, or the site and the frame's WCS)
EXTINCTION_BY_FILTER = {"U": 0.50, "B": 0.30, "V": 0.20, "R": 0.13, "RC": 0.13, "I": 0.08, "IC": 0.08,
                        "SG": 0.18, "SR": 0.10, "SI": 0.06}      # typical values; any other filter (TG, CV, L…): 0.20
RECENTRE_ARCSEC = 120.0                # a pointing that moved more than this is a new pointing (a recentre)
RECENTRE_TIE_MAG = 1.0                 # a recentred pointing this much fainter than the one before: more than any
                                       # vignetting, so cloud
TIE_MAG = 0.75                         # a pure flip's pointing whose stars are MORE than this fainter than the other
                                       # pointing's at the same place: the difference is cloud, put back in. Smaller
                                       # steps at a flip are the rig, not the sky: 2Dec26 HD 219134 showed 0.48 mag
                                       # at the flip, and SHOBS-P's clearest frame of the night came right after it.
                                       # Every step found is said in a note either way.
SHAPE_STARS = 3                        # 1.4.2 (#14): a frame's star shape needs this many stars behind it ...
SHAPE_MOST = 10.0                      # ... and no real star is this stretched: past it the shape is noise
CLEAR_MIN = 3                          # clear frames needed to judge the night's star size and shape
WANDER_ARCMIN = 3.0                    # 1.4.2 (#12): header pointing that moves this much more than the stars do
FAR_DEG = 3.0                          # a looked-up place this far from where the frames point is not believed


class Stopped(Exception):
    pass


class NotChecked(Exception):
    """The night could not be checked (folder gone, frames unreadable): nothing is saved, an old result stays."""


# ---- limits ---------------------------------------------------------------------------------------------------------
def limit(prefs: dict, key: str):
    """A limit from the settings, checked; the default for anything missing or out of range."""
    d, lo, hi, whole, _name = LIMITS[key]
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
        f = float(str(v).replace(",", ""))
        if not math.isfinite(f):
            return None
        n = int(f)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 100 <= n <= 10_000_000 else None


def camera_words(header: dict) -> str:
    """The frames' camera in words for a message ('ZWO ASI2600MC Air at gain 100, offset 50, bin 1'), never the
    profile's internal key."""
    if fitsinfo.is_mobs(header):
        return "the MicroObservatory camera"
    inst = str(header.get("INSTRUME") or "").strip() or "this camera"
    bits = []
    for k, w in (("GAIN", "gain"), ("OFFSET", "offset"), ("XBINNING", "bin")):
        v = fitsinfo.num(header, k)
        if v is not None:
            bits.append(f"{w} {v:g}")
    return inst + (" at " + ", ".join(bits) if bits else "")


def flux_camera_profile(cam_id: str):
    """1.1.0 (Fable review X-10, as SHOBS-P 2.4.0): the SHOBS-FLUX camera profile for cam_id as (profile or None, why):
    why is "" when found, "none" when there is no such file, "newer" when a newer SHOBS-FLUX wrote it, "damaged" when
    it cannot be read. shobs_profile.find_camera_profile gives None for all three, so a newer or damaged profile read
    as "no profile" before."""
    import shobs_profile as sp
    if not cam_id:
        return None, "none"
    try:
        path = sp.profile_path("cameras", cam_id, make=False)
    except Exception:
        return None, "none"
    if not os.path.exists(path):
        return None, "none"
    try:
        return sp.load(path), ""
    except sp.NewerFormatError:
        return None, "newer"
    except Exception:
        return None, "damaged"


def flux_linear_limit(header: dict) -> tuple[float | None, str]:
    """The linear limit from SHOBS-FLUX's camera profile for this frame's camera, gain, offset and binning:
    (ADU, words) or (None, why not)."""
    try:
        import shobs_profile as sp
        key = sp.setup_key(header)
        prof, why = flux_camera_profile(key["camera_id"])
    except Exception as exc:                      # a damaged profile folder must not stop the check
        settings.log(f"quality check: no camera profile: {exc!r}")
        return None, "the SHOBS-FLUX camera profile could not be read"
    if not prof:
        if why == "newer":
            return None, (f"the SHOBS-FLUX profile for {camera_words(header)} was written by a newer SHOBS-FLUX "
                          "(the file is fine: update SHOBS-DATA to read it)")
        if why == "damaged":
            return None, (f"the SHOBS-FLUX profile for {camera_words(header)} could not be read (damaged: open it in "
                          "SHOBS-FLUX)")
        return None, f"SHOBS-FLUX has no camera profile for {camera_words(header)}"
    v = None
    for ch in (None, "G"):
        v, _rec = sp.camera_value(prof, "linear_limit_adu", ch)
        if v is not None:
            break
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None, f"the SHOBS-FLUX profile for {camera_words(header)} has no linear limit yet"
    if not math.isfinite(v) or v <= 0:
        return None, f"the SHOBS-FLUX profile for {camera_words(header)} has no linear limit yet"
    return v, f"SHOBS-FLUX's profile of {camera_words(header)}"


# ---- where is the target -------------------------------------------------------------------------------------------
_JNAME = re.compile(r"J(\d{6})\.?(\d*)\s*([+-])(\d{6})\.?(\d*)(?!\d)", re.I)


def coords_from_name(name: str):
    """RA, Dec (degrees) from a J-coordinate name: 2MASS J02481220+5052548 (hhmmss.ss ddmmss.s, the dots left out)
    or APASS J024812.2+505255."""
    m = _JNAME.search(name or "")
    if not m:
        return None
    r, rf, sg, d, df = m.groups()
    if int(r[:2]) > 23 or int(r[2:4]) > 59 or int(r[4:6]) > 59 or int(d[:2]) > 90 or int(d[2:4]) > 59 \
            or int(d[4:6]) > 59:
        return None
    ra = 15 * (int(r[:2]) + int(r[2:4]) / 60 + float(r[4:6] + "." + (rf or "0")) / 3600)
    dec = (int(d[:2]) + int(d[2:4]) / 60 + float(d[4:6] + "." + (df or "0")) / 3600) * (-1 if sg == "-" else 1)
    if not (0 <= ra < 360 and -90 <= dec <= 90):
        return None
    return ra, dec


def star_name(name: str) -> str:
    """The host star of a planet name (HD 219134 b → HD 219134, TOI-3462.01 → TOI-3462); other names as they are."""
    n = (name or "").strip()
    if re.match(r"^(toi|koi|ctoi|tic|kic|epic|k2)[\s\-_]*\d+\.\d{1,2}$", n, re.I):
        return re.sub(r"\.\d{1,2}$", "", n)
    if re.search(r"\d\s*[b-h]$", n) and not re.match(r"^(ngc|ic|m|sh2|ldn|lbn|vdb|abell)[\s\-]*\d", n, re.I):
        return re.sub(r"(?<=[\d)])\s*[b-h]$", "", n).strip()
    return n


def _target_cache_path() -> str:
    return os.path.join(settings.data_dir(), "data_target_cache.json")


def _target_cache() -> dict:
    try:
        with open(_target_cache_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


SESAME = "https://cds.unistra.fr/cgi-bin/nph-sesame/-oI/S?"     # SIMBAD only (NED/VizieR resolve too loosely)
NO_ANSWER = "no answer"
NOT_KNOWN = "not known"


def ask_simbad(name: str, timeout: float = 8.0):
    """(ra, dec, pmra mas/yr, pmdec mas/yr) from CDS Sesame (SIMBAD), NOT_KNOWN, or NO_ANSWER."""
    try:
        req = urllib.request.Request(SESAME + urllib.parse.quote(name), headers={"User-Agent": settings.WRITTEN_BY})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(100000).decode("utf-8", "replace")
    except Exception as exc:
        settings.log(f"quality check: SIMBAD gave no answer for {name!r}: {exc!r}")
        return NO_ANSWER
    pos = re.search(r"^%J\s+([-+]?[\d.]+)\s+([-+]?[\d.]+)", body, re.M)
    if not pos:
        return NOT_KNOWN
    pm = re.search(r"^%P\s+([-+]?[\d.]+)\s+([-+]?[\d.]+)", body, re.M)
    return (float(pos.group(1)), float(pos.group(2)),
            float(pm.group(1)) if pm else 0.0, float(pm.group(2)) if pm else 0.0)


def _good_pos(v) -> bool:
    return (isinstance(v, (list, tuple)) and len(v) == 4
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)
            and 0 <= v[0] < 360 and -90 <= v[1] <= 90)


def _half_field_arcmin(header: dict):
    """(half the frame's shorter side, half its diagonal) in arcminutes, from the plate scale (IM_SCALE, as
    MicroObservatory writes it, else XPIXSZ and FOCALLEN) and the frame's size; None when the header can't say."""
    scale = fitsinfo.num(header, "IM_SCALE", "PIXSCALE", "SCALE")
    if scale is None:
        pix, fl = fitsinfo.num(header, "XPIXSZ"), fitsinfo.num(header, "FOCALLEN")
        scale = 206.265 * pix / fl if pix and fl else None
    w, h = fitsinfo.num(header, "NAXIS1"), fitsinfo.num(header, "NAXIS2")
    if not scale or not w or not h or scale <= 0:
        return None
    a, b = w * scale / 120.0, h * scale / 120.0
    return min(a, b), math.hypot(a, b)


def _sep_deg(ra1, dec1, ra2, dec2) -> float:
    a, b = math.radians(dec1), math.radians(dec2)
    c = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(math.radians(ra1 - ra2))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def target_position(name: str, ask=None, near=None):
    """(ra, dec, pmra, pmdec, how) for the target, or (None, why not). A J-name needs no network; SIMBAD answers are
    cached only when they fall near where the frames point (near = (ra, dec)), so a name resolved to something else
    is neither used nor remembered; a failed lookup is not cached, so it is tried again next time."""
    ask = ask_simbad if ask is None else ask
    star = star_name(name)
    if not star:
        return None, "the frames name no target"
    c = coords_from_name(star)
    if c:
        if near and _sep_deg(c[0], c[1], *near) > FAR_DEG:
            return None, f"the place in its name is {_sep_deg(c[0], c[1], *near):.0f}° from where these frames point"
        return (c[0], c[1], 0.0, 0.0, "from its name"), ""
    key = star.lower()
    got = _target_cache().get(key)
    if _good_pos(got) and (not near or _sep_deg(got[0], got[1], *near) <= FAR_DEG):
        return (float(got[0]), float(got[1]), float(got[2]), float(got[3]), "SIMBAD (remembered)"), ""
    ans = ask(star) if ask else NO_ANSWER
    if ans == NO_ANSWER or ans is None:
        return None, f"SIMBAD did not answer for {star} (no J-coordinates in the name)"
    if ans == NOT_KNOWN or not _good_pos(ans):
        return None, f"SIMBAD does not know {star} (no J-coordinates in the name)"
    if near and _sep_deg(ans[0], ans[1], *near) > FAR_DEG:
        return None, (f"SIMBAD's place for {star} is {_sep_deg(ans[0], ans[1], *near):.0f}° from where these frames "
                      "point")
    try:
        cache = _target_cache()
        cache[key] = [float(x) for x in ans]
        settings.write_json(_target_cache_path(), cache)
    except OSError:
        pass
    return (float(ans[0]), float(ans[1]), float(ans[2]), float(ans[3]), "SIMBAD"), ""


def at_epoch(pos, when: datetime | None):
    """The target's place on the night (proper motion from J2000; mas/yr → degrees)."""
    ra, dec, pmra, pmdec = pos[:4]
    if when is None or not (pmra or pmdec):
        return ra, dec
    yrs = (when - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / (365.25 * 86400)
    cd = max(math.cos(math.radians(dec)), 1e-6)
    return ra + pmra * yrs / 3.6e6 / cd, dec + pmdec * yrs / 3.6e6


# ---- one frame ------------------------------------------------------------------------------------------------------
def _centre(w, shape):
    try:
        ra, dec = w.all_pix2world([shape[1] / 2], [shape[0] / 2], 0)
        ra, dec = float(ra[0]), float(dec[0])
        return (ra, dec) if math.isfinite(ra) and math.isfinite(dec) else None
    except Exception:
        return None


def airmass_of(header: dict, centre, when) -> float | None:
    """AIRMASS from the header, else worked out from the site (SITELAT/SITELONG), the frame centre and the time."""
    x = fitsinfo.num(header, "AIRMASS")
    if x and 1.0 <= x < 40:
        return float(x)
    lat = fitsinfo.num(header, "SITELAT", "LAT-OBS", "OBSGEO-B")
    if lat is None:
        for k in ("SITELAT", "LAT-OBS"):
            if header.get(k) is not None:
                lat = fitsinfo.sexagesimal(header.get(k))
                if lat is not None:
                    break
    lon = fitsinfo.longitude(header)
    if lat is None or lon is None or centre is None or when is None or not -90 <= lat <= 90:
        return None
    ra, dec = centre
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
    if px and fl and px > 0 and fl > 0:           # ASIAIR, N.I.N.A. and MaxIm write XPIXSZ already binned
        return 206.265 * px / fl
    return None


def _saturation_guessed(header: dict) -> bool:
    s = fitsinfo.num(header, "SATURATE")
    if s and s > 0:
        return False
    dm = fitsinfo.num(header, "DATAMAX")
    if dm and dm > 0:
        p = 2 ** round(math.log2(dm + 1))
        return abs(dm + 1 - p) > 0.02 * p
    return True


def _saturation(header: dict, raw: np.ndarray) -> float:
    """The raw level counted as saturated: SATURATE, else DATAMAX when it looks like a converter's top (near a power
    of two; some programs write the frame's own maximum there), else 65,535 for 16-bit data, else the frame's top."""
    s = fitsinfo.num(header, "SATURATE")
    if s and s > 0:
        return 0.95 * s
    dm = fitsinfo.num(header, "DATAMAX")
    if dm and dm > 0:
        p = 2 ** round(math.log2(dm + 1))
        if abs(dm + 1 - p) <= 0.02 * p:
            return 0.95 * dm
    top = float(np.nanmax(raw)) if np.isfinite(raw).any() else 65535.0
    for full in (4095.0, 16383.0, 65535.0):         # 12-, 14- and 16-bit data written as they come
        if top <= full:
            return 0.95 * full
    return 0.95 * top


def _background(img: np.ndarray, box: int):
    """Background map (block medians, smoothed back up) and the noise (MAD of what is left)."""
    from scipy import ndimage
    ny, nx = img.shape
    by, bx = max(1, ny // box), max(1, nx // box)
    if ny >= box and nx >= box:
        blocks = img[:by * box, :bx * box].reshape(by, box, bx, box)
        med = np.nanmedian(blocks, axis=(1, 3))
        med = np.where(np.isfinite(med), med, np.nanmedian(med) if np.isfinite(med).any() else 0.0)
        med = ndimage.median_filter(med, size=3, mode="nearest")
        bkg = ndimage.zoom(med, (ny / by, nx / bx), order=1, mode="nearest")[:ny, :nx]
        if bkg.shape != img.shape:
            bkg = np.pad(bkg, ((0, ny - bkg.shape[0]), (0, nx - bkg.shape[1])), mode="edge")
    else:
        m = np.nanmedian(img) if np.isfinite(img).any() else 0.0
        bkg = np.full(img.shape, float(m), dtype=np.float32)
    rest = (img - bkg)[::3, ::3]
    rest = rest[np.isfinite(rest)]
    sig = 1.4826 * float(np.median(np.abs(rest - np.median(rest)))) if rest.size else 1.0
    return bkg.astype(np.float32), max(sig, 1e-3)


def measure_frame(path: str, header: dict | None = None, data: np.ndarray | None = None) -> dict:
    """Everything the check needs from one light frame. Raises on a frame that cannot be read."""
    from scipy import ndimage
    if data is None:
        from astropy.io import fits
        with fits.open(path, memmap=False) as hd:
            if hd[0].data is None:                    # 1.4.2 (#15): an fpacked frame, or its image in an extension
                why = lco_header.pieces_problem(hd)
                if why:
                    raise ValueError(why)
                x = next((e for e in hd[1:] if isinstance(e, (fits.ImageHDU, fits.CompImageHDU))
                          and e.header.get("NAXIS", 0) >= 2), hd[0])
                data = x.data
            else:
                data = hd[0].data
                if header is None:
                    header = {k: v for k, v in hd[0].header.items()}
        if header is None:
            header = fitsinfo.read_header(path)
        if data is not None and data.ndim == 2 and lco_header.is_lco(header):
            ny, nx = int(header["NAXIS2"]), int(header["NAXIS1"])   # the overscan strip is neither sky nor stars
            data = data[:ny, :nx]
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
    sub = np.nan_to_num(img - bkg, nan=0.0, posinf=0.0, neginf=0.0)
    minarea = 12 if img.shape[1] > 600 else 5
    lab, n = ndimage.label(sub > 5 * sig)
    stars = []
    sat_raw = _saturation(header, raw)
    rbg = float(np.nanmedian(raw[::7, ::7])) if np.isfinite(raw).any() else 0.0     # odd step: every colour
    if n:
        npix = np.bincount(lab.ravel(), minlength=n + 1)
        keep = np.nonzero(npix >= minarea)[0]
        keep = keep[keep > 0]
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
                # the star's width with its top clipped at its third-highest pixel: a hot pixel on it can't shrink it
                vv = np.sort(w[m])[::-1]
                wc = np.minimum(w, vv[min(2, vv.size - 1)])
                tc = float(wc.sum())
                sig_c = math.sqrt(max(((wc * (xx - cx) ** 2).sum() + (wc * (yy - cy) ** 2).sum()) / tc / 2, 0.0)) \
                    if tc > 0 else 0.0
                # the peak from the star's OWN raw pixels, leaving out lone spikes (hot pixels)
                rsl = (slice(sl[0].start * k, sl[0].stop * k), slice(sl[1].start * k, sl[1].stop * k))
                rm = np.kron(m, np.ones((k, k), dtype=bool)) if k > 1 else m
                rpeak = _peak(raw, rsl, rm, rbg, sig_c * k)
                stars.append({"x": cx, "y": cy, "elong": math.sqrt(a2 / b2), "rpeak": rpeak,
                              "sat": rpeak >= sat_raw, "npix": int(m.sum())})
    good = [s for s in stars if not s["sat"]][:60]
    hfr = None
    donut = flat = False
    if good:
        rads, centres, flats = [], 0, 0
        for q, s in enumerate(good[:25]):
            r = _hfr(sub, s["x"], s["y"], max(6.0, 3 * math.sqrt(s["npix"] / math.pi)))
            if r:
                rads.append(r)
            mid = _middle(sub, s["x"], s["y"], r) if q < 8 else None      # the brightest few: faint ones are too noisy
            centres += mid is not None and mid < DONUT_MIDDLE
            flats += mid is not None and mid < FLAT_MIDDLE
        hfr = float(np.median(rads)) if rads else None
        top = min(len(good), 8)
        donut = top >= 3 and centres >= 0.5 * top
        flat = not donut and top >= 3 and flats >= 0.75 * top
    rap = min(max(3.0 * (hfr or 2.0), 3.0), 60.0)
    for s in stars:
        s["flux"] = _aperture(sub, s["x"], s["y"], rap)
    w = _wcs(header)
    scale = _scale_arcsec(w, header)
    when = fitsinfo.date_obs(header)
    exp = fitsinfo.num(header, "EXPTIME", "EXPOSURE")
    centre = _centre(w, raw.shape) if w is not None else None
    sky = float(np.median(bkg)) / (k * k)
    return {
        "file": os.path.basename(path), "path": path, "time": when, "exptime": exp,
        "sky": sky if math.isfinite(sky) else None, "noise": sig / k,
        "hfr_px": (hfr * k) if hfr else None, "scale": scale,
        "hfr_arcsec": (hfr * k * scale) if (hfr and scale) else None,
        "elong": _shape(good),
        "donut": donut, "flat": flat, "n_stars": len(stars),
        "stars": [{"x": (s["x"] + 0.5) * k - 0.5, "y": (s["y"] + 0.5) * k - 0.5, "flux": s["flux"],
                   "rpeak": s["rpeak"], "sat": s["sat"]} for s in stars],
        "wcs": w, "rotation": _rotation(w) if w is not None else None, "shape": raw.shape, "centre": centre,
        "airmass": airmass_of(header, centre, when),
        "setup": (str(header.get("FILTER") or "").strip().upper(), fitsinfo.num(header, "GAIN"),
                  fitsinfo.num(header, "XBINNING") or 1),
        "sat_level": sat_raw, "sat_guessed": _saturation_guessed(header),
        "header": header,
    }


def _shape(good: list) -> float | None:
    """The frame's star shape: the median elongation of its brightest stars. 1.4.2 (#14): None with fewer than
    SHAPE_STARS stars, or past SHAPE_MOST (elongations of 29 to 2,897 were measured on noise under thick cloud)."""
    if len(good) < SHAPE_STARS:
        return None
    v = float(np.median([s["elong"] for s in good[:25]]))
    return v if v <= SHAPE_MOST else None


def _peak(raw, rsl, rm, bg: float, sigma_raw: float) -> float:
    """The highest raw pixel of a star's own pixels, leaving out hot pixels. On a star at least ~2.4 raw pixels wide
    (sigma ≥ 1) its brightest pixels are close together in value, so a pixel more than twice as far above the
    background as the star's third-highest pixel can't be the star: it is passed over (two hot pixels side by side
    too). On sharper stars a colour pixel can stand alone like that, so the brightest pixel is used as it is."""
    box = raw[rsl]
    mask = rm[:box.shape[0], :box.shape[1]] & np.isfinite(box)
    if not mask.any():
        return 0.0
    vals = np.sort(box[mask].astype(np.float64))[::-1]
    if sigma_raw < 0.95 or vals.size < 4:
        return float(vals[0])
    for i in range(min(3, vals.size - 3)):
        third = vals[i + 2]
        if (vals[i] - bg) <= 2.0 * max(third - bg, 1.0):
            return float(vals[i])
    return float(vals[3])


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


def _middle(sub, x, y, hfr) -> float | None:
    """How bright a star's middle is against the ring around it: about 1.3 or more in focus, 1.0 for a flat top, under 1
    when a trace of a defocused star's hole is left, under 0.6 for a donut. None: too small a star to tell."""
    if not hfr or hfr < 2.5:
        return None
    c, d = _cutout(sub, x, y, 2 * hfr)
    mid = c[d <= max(1.0, 0.3 * hfr)]
    ring = c[(d > 0.6 * hfr) & (d <= 1.4 * hfr)]
    top = float(np.percentile(ring, 90)) if len(ring) else 0.0
    return float(np.mean(mid)) / top if len(mid) and top > 0 else None


DONUT_MIDDLE = 0.6                       # a donut's middle is under this share of its ring
FLAT_MIDDLE = 0.95                       # 1.4.2: a defocused disk whose hole the seeing filled in is under this


# ---- the night ------------------------------------------------------------------------------------------------------
def has_lights(folder: str) -> bool:
    """Whether the folder holds a light frame (stops at the first one: quick even on a big folder)."""
    return bool(light_files([folder], first=True))


_CAL_NAME_RX = re.compile(r"^(master[_ -]?)?(dark|flat|bias|offset|zero)", re.I)   # as catalogue._CAL_NAME_RX


def light_files(folders: list, by_header: bool = True, cancel=None, first: bool = False) -> list:
    """The light frames in these folders: FITS files, never dot files (macOS ._ copies). by_header (an outside folder,
    which can hold flats, darks and bias beside the lights): only frames whose header says light (or says nothing),
    and none named as a calibration frame (Dark_…, Flat_…, MasterBias…; the Catalogue's rule).
    A library night's Lights folder holds lights by where it is, so its files are all taken; 1.1.0 (Fable review
    DATA-4): a library night with its frames loose in the night folder itself is listed by header, as an outside
    folder is (a dark or flat beside the lights was counted as a cloud-hit light)."""
    out = []
    for f in folders:
        try:
            names = sorted(os.listdir(f))
        except OSError:
            continue
        hdr = by_header or not shobs_data_link.LIGHT_DIR_RX.match(os.path.basename(os.path.normpath(f)))
        for n in names:
            p = os.path.join(f, n)
            if n.startswith(".") or not n.lower().endswith(shobs_data_link.FITS_EXT) or not os.path.isfile(p):
                continue
            if cancel is not None and cancel.is_set():
                raise Stopped()
            if not hdr:
                out.append(p)
                continue
            if _CAL_NAME_RX.match(n):
                continue
            try:
                h = fitsinfo.read_header(p)
                kind = fitsinfo.frame_kind(h, "") if any(h.get(x) for x in ("IMAGETYP", "FRAMETYP", "FRAME")) \
                    else None
            except Exception:
                kind = None                       # unreadable: kept, so the check says it could not be read
            if kind in (None, "light"):
                out.append(p)
                if first:
                    return out
    return out


def segments(frames: list, use_wcs: bool = True) -> list:
    """(pointing number, place number) per frame, by position only. A new pointing starts where the field turns (a
    meridian flip: the WCS turns ~180°, or, with no WCS, the stars match only turned half a turn) or moves more than
    2′ (a recentre); frames with no WCS stay in the pointing they are in. The place number is the same for pointings
    at the same place (a flip with no recentre), so those can be tied together. Filters, gains and binnings are told
    apart in starlight_loss, inside each pointing, so interleaved filters share their pointing."""
    out, g, prev = [], 0, None
    places: list = []                              # centre per place number (None until one is known)
    place_of: dict = {}
    for f in frames:
        cur = (f.get("centre"), f.get("rotation"), f.get("pix_flip")) if use_wcs else (None, None, f.get("pix_flip"))
        if prev is not None:
            new = False
            if cur[0] is not None and prev[0] is not None:
                moved = _sep_deg(*cur[0], *prev[0]) * 3600 > RECENTRE_ARCSEC
                turned = (cur[1] is not None and prev[1] is not None
                          and abs(((cur[1] - prev[1] + 180) % 360) - 180) > 90)
                new = moved or turned
            elif cur[0] is None and prev[0] is None:
                new = bool(cur[2]) != bool(prev[2])          # no WCS: the half turn the matching found
            if new:
                g += 1
        if g not in place_of:
            place_of[g] = None
        if place_of[g] is None and cur[0] is not None:      # a pointing gets its place from its first WCS frame
            pl = next((i for i, c in enumerate(places) if c is not None
                       and _sep_deg(*c, *cur[0]) * 3600 <= RECENTRE_ARCSEC), None)
            if pl is None:
                places.append(cur[0])
                pl = len(places) - 1
            place_of[g] = pl
        out.append(g)
        if cur[0] is not None or prev is None or prev[0] is None:
            prev = cur
    # pointings with no WCS: matched by pixel shift, so they are at the same place unless the matching says
    # otherwise (a recentre can't be told from a flip there; every such pointing counts as the same place)
    return [(gg, place_of[gg] if place_of[gg] is not None else -1) for gg in out]


def _band(name: str) -> str:
    """A filter name as the extinction table knows it: Rc, R', Red, Sloan r, SDSS r', Johnson B, R (Bessell) … → RC, SR, R …"""
    n = re.sub(r"[^A-Za-z']", "", str(name or "")).upper()
    if n.startswith(("SLOAN", "SDSS")):
        n = "S" + n[5:].replace("'", "") if n.startswith("SLOAN") else "S" + n[4:].replace("'", "")
    elif n.endswith("'") or n.endswith("P") and len(n) == 2:
        n = "S" + n[0]
    # the system's name before or after the letter, Bessell with one l or two (29 Dec 2026: "Bessell B" got V's 0.20)
    m = re.fullmatch(r"(?:JOHNSON|KRON|COUSINS|BESSELL?)+([UBVRI]C?)|([UBVRI]C?)(?:JOHNSON|KRON|COUSINS|BESSELL?)+", n)
    if m:
        return m.group(1) or m.group(2)
    n = {"RED": "R", "GREEN": "V", "BLUE": "B"}.get(n, n)
    return n


def _extinction(setup) -> float:
    return EXTINCTION_BY_FILTER.get(_band((setup or ("",))[0]), EXTINCTION)


def _match(R, a, cd, scale, binw, span):
    """The shift (in R's units) that lines a up with R, and how many pairs agree; (None, 0) when none does."""
    dx = ((R[None, :, 0] - a[:, None, 0]) * cd * scale).ravel()
    dy = ((R[None, :, 1] - a[:, None, 1]) * scale).ravel()
    ok = (np.abs(dx) < span) & (np.abs(dy) < span)
    if not ok.any():
        return None, 0
    H, xe, ye = np.histogram2d(dx[ok], dy[ok], bins=[np.arange(-span, span + binw, binw)] * 2)
    j, k = np.unravel_index(H.argmax(), H.shape)
    return (xe[j] + binw / 2, ye[k] + binw / 2), int(H[j, k])


def starlight_loss(frames: list) -> tuple[list, list, dict]:
    """Per frame: magnitudes lost against the night's clearest (None when it can't be told), and why not
    ('few stars': too few stars to measure, which the check counts as cloud; 'no wcs': a frame without a plate solution
    on a night matched by WCS; 'other field': stars, but none of the night's; 'no exposure': EXPTIME missing while
    other frames have one; 'few in filter': one to three frames of a filter at a pointing; '' when measured). Also
    what was found at flips and recentres (for the notes)."""
    n = len(frames)
    info: dict = {"steps": [], "mode": "sky"}
    has_wcs = [f["wcs"] is not None for f in frames]
    on_sky = sum(has_wcs) >= 0.5 * n                # most frames solved: match on the sky; else by pixel shift
    info["mode"] = "sky" if on_sky else "pixels"
    why = [""] * n
    exps = {f.get("exptime") for f in frames if f.get("exptime")}
    pts = []
    for i, f in enumerate(frames):
        s = f["stars"][:80]
        f["pix_flip"] = False
        if on_sky and not has_wcs[i]:
            pts.append(None)
            why[i] = "no wcs"
            continue
        if len(s) < 3:
            pts.append(None)
            why[i] = "few stars"
            continue
        if not f.get("exptime") and exps:
            pts.append(None)
            why[i] = "no exposure"
            continue
        xy = np.array([[t["x"], t["y"]] for t in s])
        if on_sky:
            try:
                ra, dec = f["wcs"].all_pix2world(xy[:, 0], xy[:, 1], 0)
                xy = np.c_[ra, dec]
            except Exception:
                pts.append(None)
                why[i] = "no wcs"
                continue
        pts.append(xy)
    usable = [i for i in range(n) if pts[i] is not None]
    if not usable:
        return [None] * n, why, info
    order = sorted(usable, key=lambda i: -len(pts[i]))
    tried, picks = set(), []
    best = order[0]
    while True:                                   # the reference: the frame with most stars OF THE MAIN FIELD
        tried.add(best)
        got = _match_all(frames, pts, usable, best, on_sky)
        picks.append((len(got[0]), best, got))
        missed = [i for i in order if i not in got[0] and i not in tried]
        if len(got[0]) >= 0.6 * len(usable) or not missed or len(tried) >= 3:
            break
        best = missed[0]
    _n, best, (matched, table, flips) = max(picks, key=lambda x: x[0])
    for i in range(n):
        frames[i]["pix_flip"] = i in flips
        if i in usable and i not in matched:
            why[i] = "other field"
    out: list = [None] * n
    if not table.shape[1]:
        return out, [w or "few stars" for w in why], info
    seg = segments(frames, use_wcs=on_sky)
    groups_and_steps = _compare(frames, table, seg, info, why)
    out = groups_and_steps
    vals = [v for v in out if v is not None]
    if vals:                                       # 0 = the clearest frames of the night
        zero = float(np.percentile(vals, 5))
        out = [None if v is None else max(v - zero, 0.0) for v in out]
    return out, why, info


def _match_all(frames, pts, usable, best, on_sky):
    """Match every usable frame's stars with the reference frame's: (frames matched, frames × stars table of light
    per second at airmass 1, frames matched only turned half a turn)."""
    n = len(frames)
    R = pts[best][:60].copy()
    if on_sky:
        ref_ra = float(R[0, 0])
        cd = math.cos(math.radians(float(np.mean(R[:, 1]))))
        scale = 3600.0
        R[:, 0] = (R[:, 0] - ref_ra + 180) % 360 - 180          # RA as an offset: no trouble across 0h
        span = 900.0
    else:
        ref_ra, cd, scale = 0.0, 1.0, 1.0
        span = 4000.0
    arcsec_px = next((f["scale"] for f in frames if f.get("scale")), 1.0)
    tol = MATCH_ARCSEC if on_sky else max(3.0, MATCH_ARCSEC / arcsec_px)
    binw = tol * 0.75
    table = np.full((n, len(R)), np.nan)
    ny, nx = frames[best]["shape"]
    matched, flips = set(), set()
    for i in usable:
        f = frames[i]
        a = pts[i][:40].copy()
        if on_sky:
            a[:, 0] = (a[:, 0] - ref_ra + 180) % 360 - 180
        need = max(3, min(len(a), len(R)) // 4)
        off, votes = _match(R, a, cd, scale, binw, span)
        flipped = False
        if not on_sky and votes < need:             # no WCS: maybe the field turned half a turn (a meridian flip)
            b = np.c_[(nx - 1) - a[:, 0], (ny - 1) - a[:, 1]]
            off2, votes2 = _match(R, b, cd, scale, binw, span)
            if votes2 > votes:
                a, off, votes, flipped = b, off2, votes2, True
        if off is None or votes < 3:
            continue
        matched.add(i)
        if flipped:
            flips.add(i)
        am = f.get("airmass")
        back = 10 ** (0.4 * _extinction(f.get("setup")) * (am - 1.0)) if am else 1.0   # the light back at airmass 1
        per_s = 1.0 / f["exptime"] if f.get("exptime") and f["exptime"] > 0 else 1.0
        fl = [t["flux"] * back * per_s for t in f["stars"][:40]]
        sat = [t["sat"] for t in f["stars"][:40]]
        ox, oy = off
        for pt, fx, st in zip(a, fl, sat):
            d = np.hypot((R[:, 0] - pt[0]) * cd * scale - ox, (R[:, 1] - pt[1]) * scale - oy)
            m = int(d.argmin())
            if d[m] < tol * 1.5 and not st and fx > 0 and np.isnan(table[i, m]):
                table[i, m] = fx
    keep = np.sum(~np.isnan(table), axis=0) >= 3
    return matched, table[:, keep], flips


def _compare(frames, table, seg, info, why) -> list:
    """Starlight lost per frame (before the night's zero is taken off): each star against its 90th percentile within
    its (pointing, filter/gain/binning) group; pointings of one setup tied where the step is cloud. Steps found go
    into info['steps']."""
    n = len(frames)
    out: list = [None] * n
    group = [(seg[i][0], frames[i].get("setup")) for i in range(n)]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tops, rows_of = {}, {}
        for gk in dict.fromkeys(group):
            rows = [i for i in range(n) if group[i] == gk]
            rows_of[gk] = rows
            part = table[rows]
            seen = np.sum(~np.isnan(part), axis=0)
            top = np.nanpercentile(part, 90, axis=0)
            tops[gk] = np.where(seen >= min(3, len(rows)), top, np.nan)
        offset = {gk: 0.0 for gk in tops}
        by_setup: dict = {}
        for gk in tops:
            by_setup.setdefault(gk[1], []).append(gk)
        for gks in by_setup.values():
            gks = sorted(gks, key=lambda g: min(rows_of[g]))
            for j, gk in enumerate(gks):
                if j == 0:
                    continue
                prev = gks[j - 1]                   # each pointing against the one before it (same filter)
                ok = ~np.isnan(tops[gk]) & ~np.isnan(tops[prev])
                if ok.sum() < 3:
                    continue
                d = float(np.median(-2.5 * np.log10(tops[gk][ok] / tops[prev][ok]))) + offset[prev]
                same = seg[rows_of[gk][0]][1] == seg[rows_of[prev][0]][1]
                kind = "flip" if same else "recentre"
                if abs(d) <= 0.05:
                    continue
                limit = TIE_MAG if same else RECENTRE_TIE_MAG
                faint, later = (gk, True) if d > 0 else (prev, False)
                counted = abs(d) > limit
                info["steps"].append({"time": frames[min(rows_of[gk])]["time"], "mag": abs(d), "kind": kind,
                                      "counted": counted, "after": later, "filter": gk[1][0] if gk[1] else "",
                                      "pointing": gk[0]})
                if counted:
                    if d > 0:
                        offset[gk] = d
                    else:                           # the side before was the faint one
                        for g in gks[:j]:
                            offset[g] = offset[g] - d if offset[g] >= 0 else offset[g]
        for gk, rows in rows_of.items():
            if len(rows) < 4 and len(tops) > 1:      # one to three frames of a filter in a pointing: too few to judge
                for i in rows:
                    if not why[i]:
                        why[i] = "few in filter"
                continue
            top = tops[gk]
            for i in rows:
                row = table[i]
                ok = ~np.isnan(row) & ~np.isnan(top)
                if ok.sum() >= 3:
                    out[i] = float(np.median(-2.5 * np.log10(row[ok] / top[ok]))) + offset[gk]
                elif not why[i]:
                    why[i] = "few stars"                          # stars there, but too few of the night's to measure
    return out


# ---- 1.4.2 (#12): does the field hold still? -----------------------------------------------------------------------
DRIFT_STARS = 30
MARKS_MOST = 12                         # chip defects seen under cloud: at most this many "stars", and they stand still
MARKS_STILL = 0.3                       # px
DRIFT_SAID_PX = 50.0                   # a drift this long is said on its line; past the Settings limit it counts


def _shift(a: list, b: list, half_turn: bool = False):
    """How far the field moved between two frames (b minus a, in pixels), from their brightest stars: the shift most star
    pairs agree on, then the median over those pairs. None when fewer than five (half, in a sparse field; a quarter of the stars, in a rich one) agree."""
    if len(a) < 3 or len(b) < 3:
        return None
    A, B = np.array(a[:DRIFT_STARS], float), np.array(b[:DRIFT_STARS], float)
    if half_turn:
        B = -B
    dx = B[None, :, 0] - A[:, None, 0]
    dy = B[None, :, 1] - A[:, None, 1]
    best, votes = None, 0
    fx, fy = dx.ravel(), dy.ravel()
    order = np.argsort(np.hypot(fx, fy))              # the smallest shift wins a tie
    cell = 6.0
    seen: dict = {}
    for i in order:
        seen.setdefault((int(fx[i] // cell), int(fy[i] // cell)), []).append(i)
    for (cx, cy), got in seen.items():
        n = sum(len(seen.get((cx + i, cy + j), ())) for i in (0, 1) for j in (0, 1))
        if n > votes:
            best, votes = (cx, cy), n
    few = min(len(A), len(B))                         # three pairs agree by chance among a dozen noise peaks; five do not
    if best is None or votes < max(3, min(5, few // 2), few // 4):
        return None
    idx = [k for i in (0, 1) for j in (0, 1) for k in seen.get((best[0] + i, best[1] + j), ())]
    return float(np.median(fx[idx])), float(np.median(fy[idx]))


def _stars_xy(fr: dict) -> list:
    return [(s["x"], s["y"]) for s in fr["stars"] if not s["sat"]] if sum(not s["sat"] for s in fr["stars"]) >= 5 else \
        [(s["x"], s["y"]) for s in fr["stars"]]


def _wait(frames: list, i: int, j: int) -> float:
    """The time from frame i to frame j in minutes, or the number of frames when the times are not known."""
    a, b = frames[i].get("time"), frames[j].get("time")
    return max((b - a).total_seconds() / 60, 1e-6) if a and b else float(j - i)


def field_moves(frames: list, limit_px: float = DRIFT_SAID_PX) -> dict:
    """Where the field sits on the chip through the night, from the stars alone (no plate solution, no comp list).
    {"at": [(dx, dy) or None per frame, from its own run's first frame], "run": [run number per frame],
    "drifts": [{"run", "px", "arcmin", "from", "to", "rate"}], "jumps": [{"i", "px", "kind": "flip" | "recenter" |
    "step" | "moved"}], "most": the farthest any frame is from its run's start, "judged": frames measured}.
    A meridian flip (the field turned half a turn) and a recenter (one jump with a steady field before and after it)
    start a new run and are never counted as drift."""
    n = len(frames)
    at: list = [None] * n
    run = [0] * n
    jumps = []
    anchor = None                                     # the frame the next ones are measured from
    proved, misses = False, 0                         # another frame agreed with it; frames in a row that did not
    agree = 0                                         # frames that agreed with it
    before = None                                     # an earlier anchor, kept in case its field comes back:
    r = top_run = 0                                   # (frame, proved, run, the first frame tried after it)

    def compare(j: int, i: int):
        """Frame i against frame j: the shift, "flip", or None (too few stars in common)."""
        ra, rb = frames[j].get("rotation"), frames[i].get("rotation")
        p, q = _stars_xy(frames[j]), _stars_xy(frames[i])
        if ra is not None and rb is not None and abs(((rb - ra + 180) % 360) - 180) > 90:
            return "flip"
        got_ = _shift(p, q)
        return got_ if got_ is not None else ("flip" if _shift(p, q, True) is not None else None)

    def forget(since: int, keep: int):
        """The frames measured on a field that was only noise, or cloud, since a frame: not measured after all."""
        for q in range(since, n):
            if at[q] is not None and run[q] != keep:
                at[q] = None
        jumps[:] = [j for j in jumps if j["i"] < since]

    for i, f in enumerate(frames):
        run[i] = r
        if len(_stars_xy(f)) < 3:
            continue
        if anchor is None:
            at[i], anchor = (0.0, 0.0), i
            continue
        s = compare(anchor, i)
        trying = before is not None and agree < 3     # the newer field is not proved yet
        if before is not None and (s is None or (trying and isinstance(s, str))):
            back = compare(before[0], i)              # is the field before it back (a cloud passed)?
            if back is not None:
                s = back
                if trying:
                    forget(before[3], before[2])
                else:                                 # a real field in between: the telescope came back
                    jumps.append({"i": i, "px": None, "kind": "moved"})
                anchor, proved, r = before[:3]
                before, agree, run[i] = None, 3, r
            elif trying:
                s = None
        if s is None:                                 # too few stars in common (cloud): the next frame tries again
            misses += 1
            if misses >= (6 if proved else 3):        # Fable D142-5, D142-9: a bad first frame, or a field moved right
                if before is None or agree >= 3:      # away, never holds up the rest of the night: try this one as the
                    before = (anchor, proved, r, i)   # start of a new run, the old one kept in case it comes back
                else:
                    forget(before[3], before[2])
                    before = before[:3] + (i,)
                top_run += 1
                r = run[i] = top_run
                at[i], anchor, proved, misses, agree = (0.0, 0.0), i, False, 0, 0
            continue
        misses = 0
        # marks that stay on the chip under cloud are few, far fewer than the field's stars, and never move at all: they
        # never prove a new field, and give way to one without a word (Fable D142-17, D142-24)
        here, was = len(_stars_xy(f)), len(_stars_xy(frames[before[0]])) if before is not None else 0
        if not (trying and before is not None and before[1] and here <= MARKS_MOST and here < 0.5 * was
                and not isinstance(s, str) and math.hypot(*s) < MARKS_STILL):
            agree += 1
        if before is not None and agree == 3 and trying:   # three frames agree with the newer field: it is real
            if before[1] and was <= MARKS_MOST and was < 0.5 * here and all(
                    math.hypot(*at[q]) < MARKS_STILL for q in range(before[3]) if run[q] == before[2] and at[q]):
                for q in range(before[3]):
                    if run[q] == before[2]:
                        at[q] = None
                before = None
            elif before[1]:
                jumps.append({"i": before[3], "px": None, "kind": "moved"})
            else:
                at[before[0]] = None                  # nothing ever agreed with the first one
                before = None
        if isinstance(s, str):
            top_run += 1
            r = run[i] = top_run
            jumps.append({"i": i, "px": None, "kind": "flip"})
            at[i], anchor, proved, before, agree = (0.0, 0.0), i, False, None, 0
            continue
        proved = True
        at[i] = (at[anchor][0] + s[0], at[anchor][1] + s[1])
        if math.hypot(*s) > 0.1 * min(f["shape"]) or i - anchor >= 20:
            anchor = i                                # far enough that stars are leaving: measure from here on
    if before is not None and agree < 3:              # the night ended while a newer field was only being tried
        forget(before[3], before[2])
    whole, side = list(at), list(run)                 # before the recenters: the field's place on each side of a flip
    # one jump between two steady stretches is a recenter
    got = [i for i in range(n) if at[i] is not None]
    for k in range(1, len(got)):
        i, j = got[k - 1], got[k]
        if run[i] != run[j]:
            continue
        step = math.hypot(at[j][0] - at[i][0], at[j][1] - at[i][1])
        if step <= max(20.0, 0.5 * limit_px):
            continue
        near = [q for q in range(max(1, k - 4), min(len(got), k + 5)) if q != k and run[got[q]] == run[got[q - 1]]]
        others = [math.hypot(at[got[q]][0] - at[got[q - 1]][0], at[got[q]][1] - at[got[q - 1]][1]) for q in near]
        # the field's own slow drift, carried on over the frames cloud took or a pause in shooting, is no jump: the step
        # then goes the way the drift goes, and about as far (Fable D142-25). From the calm steps only: the next dither
        # is not drift (D142-15)
        calm = [q for q, o in zip(near, others) if o <= max(20.0, 0.5 * limit_px)]
        span = sum(_wait(frames, got[q - 1], got[q]) for q in calm) or 1.0
        wait = _wait(frames, i, j) / span
        gone = [wait * sum(at[got[q]][k_] - at[got[q - 1]][k_] for q in calm) for k_ in (0, 1)]
        carried = math.hypot(at[j][0] - at[i][0] - gone[0], at[j][1] - at[i][1] - gone[1]) < 0.5 * step
        if len(others) >= 2 and float(np.median(others)) < 0.2 * step and not carried:
            jumps.append({"i": j, "px": step, "kind": "recenter"})
            base = at[j]
            r += 1
            old = run[j]
            for q in range(j, n):
                if run[q] == old:
                    run[q] = r
                    if at[q] is not None:
                        at[q] = (at[q][0] - base[0], at[q][1] - base[1])
    scale = next((f["scale"] for f in frames if f.get("scale")), None)
    drifts, most = [], 0.0

    def farthest(idx, place, q):
        """(the farthest the field gets from where it began, a drift entry when that is past the limit)."""
        first = np.median([place[i] for i in idx[:min(5, max(1, len(idx) // 5))]], axis=0)
        d = [math.hypot(place[i][0] - first[0], place[i][1] - first[1]) for i in idx]
        smooth = [float(np.median(d[max(0, k - 1):k + 2])) for k in range(len(d))]    # one bad match is no drift
        top = max(smooth)
        if top <= limit_px:
            return top, None
        k1 = smooth.index(top)
        quiet = max(8.0, 0.02 * top)
        k0 = max([k for k in range(k1) if smooth[k] <= quiet], default=0)
        a, b = idx[k0], idx[k1]
        ta, tb = frames[a]["time"], frames[b]["time"]
        mins = (tb - ta).total_seconds() / 60 if ta and tb else None
        return top, {"run": q, "px": top, "arcmin": top * scale / 60 if scale else None, "from": a, "to": b,
                     "rate": top / mins if mins else None, "steps": 0}
    for q in dict.fromkeys(run):
        idx = [i for i in got if run[i] == q]
        if len(idx) >= 3:
            top, d = farthest(idx, at, q)
            most = max(most, top)
            if d:
                drifts.append(d)
    for q in dict.fromkeys(side):                     # Fable D142-4: a field walking away in steps is a drift too (three
        idx = [i for i in got if side[i] == q]        # jumps or more; one or two are recenters, dithering comes back)
        steps = [j for j in jumps if j["kind"] == "recenter" and side[j["i"]] == q]
        if len(steps) < 3 or len(idx) < 3:
            continue
        top, d = farthest(idx, whole, q)
        if d and top > 2 * max(j["px"] for j in steps):
            runs = {run[i] for i in idx}
            drifts = [x for x in drifts if x["run"] not in runs] + [dict(d, steps=len(steps))]
            for j in steps:
                j["kind"] = "step"
    jumps.sort(key=lambda x: x["i"])
    return {"at": at, "run": run, "drifts": drifts, "jumps": jumps, "most": most, "judged": len(got), "scale": scale}


def _px_words(px: float, scale) -> str:
    if not scale:
        return f"{px:,.0f} px"
    arcsec = px * scale
    return f"{px:,.0f} px ({arcsec / 60:.1f}′)" if arcsec >= 30 else f"{px:,.0f} px ({arcsec:.0f}″)"


def pointing_wander(frames: list, moves: dict) -> tuple[float | None, float | None]:
    """(how far the headers' pointing moves over the run, how far the stars do), in arcminutes; None when not known."""
    pts = []
    for f in frames:
        try:
            ra, dec = fitsinfo.ra_dec(f["header"])
        except Exception:
            ra = dec = None
        if ra is not None and dec is not None:
            pts.append((ra, dec))
    if len(pts) < 3 or not moves.get("scale") or moves["judged"] < 3:
        return None, None
    if any(j["px"] is None for j in moves["jumps"]):  # a flip: how far the field moved there is not known
        return None, None
    far = max(_sep_deg(*pts[0], *p) for p in pts) * 60
    return far, (moves["most"] + sum(j["px"] for j in moves["jumps"])) * moves["scale"] / 60


def find_target(fr: dict, place) -> tuple[bool | None, float | None]:
    """(on the frame?, peak) for the target; (None, None) when it cannot be judged; (True, None) when it is on the
    chip but no source is found within 15″ of its place (too faint, or clouded)."""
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
    close = [(math.hypot(s["x"] - x, s["y"] - y), s) for s in fr["stars"]]
    close = [p for p in close if p[0] * sc <= TARGET_ARCSEC]
    if not close:
        return True, None
    s = min(close, key=lambda p: p[0])[1]
    edge = 8
    on = edge <= s["x"] < nx - edge and edge <= s["y"] < ny - edge
    return on, s["rpeak"]


def _short_side_is_flip(frames: list, why: list, short: list | None = None) -> bool:
    """The few frames too short a pointing to judge sit on the other side of a meridian flip from the night's main run:
    their field is turned about half a turn from the rest (WCS rotation, or the half turn the matching found).
    short: one group of them (frame indices; default every one)."""
    every = [i for i, w in enumerate(why) if w == "few in filter"]
    short = every if short is None else short
    rest = [i for i in range(len(frames)) if i not in set(every)]
    if not short or not rest:
        return False
    rot = [(j, frames[j].get("rotation")) for j in rest if frames[j].get("rotation") is not None]
    for i in short:
        r = frames[i].get("rotation")
        if r is not None and rot:
            ref = min(rot, key=lambda x: abs(x[0] - i))[1]      # the nearest frame of the main run (no wrap trouble)
            if abs(((r - ref + 180) % 360) - 180) > 90:
                return True
        elif bool(frames[i].get("pix_flip")) != bool(frames[rest[0]].get("pix_flip")):
            return True
    return False


def short_groups_note(frames: list, why: list) -> str:
    """The note on a one-filter night's few frames too short a pointing to judge (1.2.0, John 12 Dec 2026, nit 5).
    Fable D120-10/11: each short group is judged on its own (its field turned half a turn from the main run's, or
    not), never by a flip elsewhere in the night; US spelling."""
    groups = _runs([w == "few in filter" for w in why])
    kinds = [_short_side_is_flip(frames, why, list(range(a, b + 1))) for a, b in groups]
    nflip = sum(b - a + 1 for (a, b), k in zip(groups, kinds) if k)
    nown = sum(b - a + 1 for (a, b), k in zip(groups, kinds) if not k)
    gf, go = sum(kinds), len(kinds) - sum(kinds)
    parts = []
    if nflip:
        parts.append(f"{_nof(nflip, 'frame')} shot on one side of the meridian flip"
                     + (f" (in {gf} places)" if gf > 1 else ""))
    if nown:
        parts.append(f"{_nof(nown, 'frame')} shot at a pointing of {'its' if nown == 1 else 'their'} own (before or "
                     "after a recenter)"
                     + (f" (in {go} places)" if go > 1 else ""))
    return " and ".join(parts) + ", too few there to judge: not judged for clouds."


def _runs(flags: list) -> list:
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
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


def local_zone(t: datetime | None) -> str:
    """The computer's offset from UTC at time t, as the times in the results are written: 'UTC−5', 'UTC+5:30',
    'UTC' (1.2.0, John 11 Dec 2026, nit 3: every QC time is the computer's local time, and now says so)."""
    try:
        off = (t or datetime.now(timezone.utc)).astimezone().utcoffset()
    except (ValueError, OverflowError, OSError):
        off = None
    if off is None:
        return "UTC"
    mins = int(round(off.total_seconds() / 60))
    if mins == 0:
        return "UTC"
    sign = "+" if mins > 0 else "−"
    h, m = divmod(abs(mins), 60)
    return f"UTC{sign}{h}" + (f":{m:02d}" if m else "")


def local_zones(t0: datetime | None, t1: datetime | None) -> str:
    """The zone of a night from t0 to t1: 'UTC−4', or 'UTC−4 to UTC−5' on a night whose clock changed (1.2.0, Fable
    D120-13: a night across the end of daylight saving)."""
    a, b = local_zone(t0), local_zone(t1 if t1 is not None else t0)
    return a if a == b else f"{a} to {b}"


def _span_words(runs, times, n_min: int = 3, most: int = 3) -> str:
    big = sorted([r for r in runs if r[1] - r[0] + 1 >= n_min], key=lambda r: r[0] - r[1])[:most]
    big.sort()
    return ", ".join(f"{local_hm(times[a])}–{local_hm(times[b])}" for a, b in big if times[a] and times[b])


def _nof(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def missing_packages() -> str:
    """The packages the check needs that this Python lacks ('' when none): a Python set up for an earlier SHOBS-DATA
    (before the quality check came in 0.5.0) has no SciPy."""
    out = []
    for name in ("scipy", "astropy"):
        try:
            __import__(name)
        except ImportError:
            out.append({"scipy": "SciPy", "astropy": "Astropy"}[name])
    return " and ".join(out)


def check(paths: list, target: str, prefs: dict, step=None, cancel=None, ask=None, also: str = "") -> dict:
    """Check one night's light frames (paths). Returns the result (as written to the results file). Raises
    NotChecked when there is nothing to check or most frames can't be read (nothing should be saved then), and
    Stopped when called off."""
    lim = limits(prefs)
    if not paths:
        raise NotChecked("no light frames were found")
    missing = missing_packages()
    if missing:                                       # say so once, not "N of N frames could not be read" (3 Dec 2026:
        raise NotChecked(f"{missing} is not installed in SHOBS-DATA's Python, and the check needs it: run "   # an
                         "'Run self-test.bat' in the program's folder, which installs what is missing")  # old env)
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
    if len(skipped) > len(paths) / 2:
        raise NotChecked(f"{len(skipped)} of {len(paths)} frames could not be read")
    frames.sort(key=lambda f: (f["time"] is None, f["time"] or datetime.min.replace(tzinfo=timezone.utc)))
    n = len(frames)
    # the saturation level guessed from a frame's own top (no SATURATE / DATAMAX): one level for the night, so a
    # 16-bit night's darker frames are not taken for 14-bit ones
    guessed = [f for f in frames if f.get("sat_guessed")]
    if guessed:
        level = max(f["sat_level"] for f in guessed)
        for f in guessed:
            f["sat_level"] = level
            for st in f["stars"]:
                st["sat"] = st["rpeak"] >= level
    res = {"format": FORMAT, "format_version": FORMAT_VERSION, "written_by": settings.WRITTEN_BY,
           "checked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "target": target,
           "limits": lim, "n_files": len(paths), "skipped": skipped, "frames": [], "checks": [], "notes": []}
    if step:
        step("matching the stars across the night")
    loss, why, info = starlight_loss(frames)
    times = [f["time"] for f in frames]
    measured = sum(v is not None for v in loss)
    starless = all(f["n_stars"] < 3 for f in frames)
    # a frame with too few stars to measure is cloud only when it has few stars of its own: under 3, or under a
    # quarter of what the measured frames of its filter/gain/binning and exposure typically have (a frame of another
    # field, a sparse filter or a short test exposure is not cloud: it is not judged)
    typical: dict = {}
    for i, f in enumerate(frames):
        if loss[i] is not None:
            typical.setdefault((f.get("setup"), f.get("exptime")), []).append(f["n_stars"])
    few = []
    for i, f in enumerate(frames):
        t = typical.get((f.get("setup"), f.get("exptime")))
        low = f["n_stars"] < 3 or (t is not None and f["n_stars"] < 0.25 * float(np.median(t)))
        if loss[i] is None and why[i] in ("few stars", "other field") and not low:
            why[i] = "other field"
        few.append(loss[i] is None and low and why[i] in ("few stars", "other field") and (t is not None or
                                                                                          f["n_stars"] < 3))
    # the target
    centres = [f["centre"] for f in frames if f.get("centre")]
    near = centres[len(centres) // 2] if centres else None
    pos, pos_why = target_position(target, ask=ask, near=near)
    if pos is None and also and also.strip() and also.strip() != (target or "").strip():
        # 1.2.0 (John, 8 Dec 2026, nit 1): the frames' OBJECT is how the camera spelled it ('AALMi'); the library
        # folder it was filed in has the name SIMBAD knows ('AA LMi'): try that before giving up
        pos2, _why2 = target_position(also, ask=ask, near=near)
        if pos2 is not None:
            pos, pos_why = pos2, ""
            target = also.strip()
            res["target"] = target
    lin_adu, lin_words = (None, "")
    if lim["qc_linear"] == "typed" and lim["qc_linear_adu"]:
        lin_adu, lin_words = float(lim["qc_linear_adu"]), "typed in Settings"
    else:
        lin_adu, lin_words = flux_linear_limit(frames[0]["header"])
        if lin_adu is None and lim["qc_linear_adu"]:
            lin_adu, lin_words = float(lim["qc_linear_adu"]), f"typed in Settings ({lin_words})"
    tgt = [find_target(f, at_epoch(pos, f["time"]) if pos else None) for f in frames]
    # per frame flags: a frame with too few stars to measure, on a night where others were measured, lost more
    # light than can be measured: cloud-hit
    cloud = [(v is not None and v >= lim["qc_cloud_mag"]) or (v is None and few[i] and measured > 0)
             for i, v in enumerate(loss)]
    off = [t[0] is False for t in tgt]
    over = [lin_adu is not None and t[1] is not None and t[1] >= lin_adu for t in tgt]
    usable = [not (c or o or v) and f["n_stars"] >= 3 for c, o, v, f in zip(cloud, off, over, frames)]
    in_arcsec = all(f["scale"] for f in frames if f["hfr_px"] is not None)
    hfr = [(f["hfr_arcsec"] if in_arcsec else f["hfr_px"]) for f in frames]
    unit = "″" if in_arcsec else " px"
    res["hfr_unit"] = "arcsec" if in_arcsec else "px"   # 1.2.0 (nit 2): the Star size graph shows it
    # 1.4.2 (#14): the shape and size of stars under cloud are measured on noise: those frames are left out
    clear = [not c for c in cloud]
    hfr = [v if ok else None for v, ok in zip(hfr, clear)]
    elong = [f["elong"] if ok else None for f, ok in zip(frames, clear)]
    seen = [f for f, ok in zip(frames, clear) if ok] or frames
    donut = sum(f["donut"] for f in seen) > 0.5 * len(seen)
    flat = not donut and sum(f["donut"] or f.get("flat", False) for f in seen) > 0.5 * len(seen)
    ev = [v for v in elong if v is not None]
    if ev and np.median(ev) > lim["qc_elong"]:            # doubled or trailed stars, not a disk
        flat = False
    moves = field_moves(frames, min(DRIFT_SAID_PX, lim["qc_drift_px"]))   # 1.4.2 (#12)
    for i, f in enumerate(frames):
        try:
            size = os.path.getsize(f["path"])
        except OSError:
            size = None
        res["frames"].append({
            # 1.0.0 (M6 review S4/S5): size and (on writing) the frame's folder inside the night, so SHOBS-P and FLUX
            # match a frame by folder, name and size, never by name alone
            "file": f["file"], "size": size, "_path": f["path"], "time": f["time"].strftime("%Y-%m-%dT%H:%M:%SZ") if f["time"] else None,
            "exptime": f["exptime"], "starlight_lost_mag": None if loss[i] is None else round(loss[i], 3),
            "not_measured": why[i] or None,
            "sky_adu": None if f["sky"] is None else round(f["sky"], 1),
            "airmass": None if f.get("airmass") is None else round(f["airmass"], 3),
            "hfr": None if hfr[i] is None else round(hfr[i], 2),
            "elongation": None if elong[i] is None else round(elong[i], 2),
            "field_px": None if moves["at"][i] is None else [round(moves["at"][i][0], 1), round(moves["at"][i][1], 1)],
            "field_run": moves["run"][i], "stars": f["n_stars"],
            "target_on_frame": tgt[i][0], "target_peak_adu": None if tgt[i][1] is None else round(tgt[i][1]),
            "cloud": cloud[i], "usable": usable[i]})
    exps = sorted({f["exptime"] for f in frames if f["exptime"]})
    exp_words = (f"{exps[0]:g} s" if len(exps) == 1 else f"{exps[0]:g}–{exps[-1]:g} s") if exps else "exposure unknown"
    chk, notes = res["checks"], res["notes"]
    # clouds
    nc = sum(cloud)
    pct = 100.0 * nc / n
    runs = _runs(cloud)
    nfew = sum(1 for i in range(n) if loss[i] is None and few[i] and measured > 0)
    nwcs = sum(w == "no wcs" for w in why)
    nother = sum(1 for i in range(n) if loss[i] is None and why[i] == "other field")
    nexp = sum(w == "no exposure" for w in why)
    clouds_judged = measured > 0
    judged_share = (measured + nfew) / n
    if not clouds_judged:
        chk.append(["Clouds", "Not judged: no stars found on any frame" if starless else
                    "Not judged: too few stars matched from frame to frame"])
    elif nc:
        mv = [v for v in loss if v is not None]
        worst = max(range(n), key=lambda i: -1 if loss[i] is None else loss[i])
        sw = _span_words(runs, times)
        line = (f"{_nof(nc, 'frame')} cloud-hit ({lim['qc_cloud_mag']:g} mag or more lost"
                + (f"; {nfew} with too few stars to measure" if nfew else "") + ")"
                + (f"; mostly {sw}" if sw else ""))
        if mv:
            line += f"; worst measured {loss[worst]:.2f} mag at {local_hm(times[worst])}"
        chk.append(["Clouds", line])
    else:
        mx = max((v for v in loss if v is not None), default=0.0)
        chk.append(["Clouds", f"None: the most starlight lost on any frame is {mx:.2f} mag"])
    if nwcs and clouds_judged:
        notes.append(f"{_nof(nwcs, 'frame')} with no plate solution (WCS): not judged for clouds.")
    if nother and clouds_judged:
        notes.append(f"{_nof(nother, 'frame')} with stars but none of the night's (another field, or few stars in "
                     "its filter): not judged for clouds.")
    if nexp and clouds_judged:
        notes.append(f"{_nof(nexp, 'frame')} with no exposure time (EXPTIME): not judged for clouds.")
    nfilt = sum(w == "few in filter" for w in why)
    if nfilt and clouds_judged:
        # 1.2.0 (John, 12 Dec 2026, nit 5): on a one-filter night these are the few frames shot on one side of a
        # meridian flip (or before a recentre), not a filter: say so
        setups = {f.get("setup") for f in frames}
        if len(setups) <= 1:
            notes.append(short_groups_note(frames, why))
        else:
            notes.append(f"{_nof(nfilt, 'frame')} in a filter with too few frames at that pointing to judge: not "
                         "judged for clouds.")
    joined: dict = {}                              # one note per flip or recentre, whatever the filters
    for st in info["steps"]:
        key = (st["kind"], st["after"], st["counted"], st["pointing"])
        joined.setdefault(key, []).append(st)
    for (kind, after, counted, _t), sts in joined.items():
        st = sts[0]
        at = f" ({local_hm(st['time'])})" if st["time"] else ""
        mag = " and ".join(f"{x['mag']:.2f} mag" + (f" in {x['filter']}" if len(sts) > 1 and x["filter"] else "")
                           for x in sts)
        if kind == "flip":
            head = (f"The light stepped down {mag} at the meridian flip{at}" if after else
                    f"Before the meridian flip{at} the light was {mag} fainter than after it")
            notes.append(head + ": " + ("more than a flip's own step (0.75 mag), so counted as cloud." if counted
                                        else "taken as the telescope, not cloud (steps over 0.75 mag count as "
                                             "cloud)."))
        else:
            head = (f"The field was recentered{at} and the light stepped down {mag}" if after else
                    f"Before the field was recentered{at} the light was {mag} fainter than after it")
            notes.append(head + ": " + ("more than the edges of the frame lose, so counted as cloud." if counted
                                        else "cloud that came or went then can't be told from the move (only "
                                             "steps over 1 mag count as cloud)."))
    res["steps"] = [{"time": st["time"].strftime("%Y-%m-%dT%H:%M:%SZ") if st["time"] else None,
                     "mag": round(st["mag"], 3), "at": st["kind"], "fainter_side": "after" if st["after"] else
                     "before", "filter": st["filter"], "counted_as_cloud": st["counted"]} for st in info["steps"]]
    res["matched_by"] = info["mode"]
    # sky
    sky = [f["sky"] for f in frames if f["sky"] is not None]
    if not sky:
        chk.append(["Sky level", "Not judged: no background could be measured"])
        res["sky_judged"] = False
    elif not exps or exps[-1] < SKY_MIN_EXPTIME:
        chk.append(["Sky level", f"Not judged: {exp_words} frames are too short to show the sky ({np.median(sky):,.0f} ADU)"])
        res["sky_judged"] = False
    else:
        chk.append(["Sky level", f"{min(sky):,.0f}–{max(sky):,.0f} ADU"])
        res["sky_judged"] = True
    # target
    judged = [t[0] is not None for t in tgt]
    nj = sum(judged)
    if pos is None:
        chk.append(["Target on the frame", f"Not judged: {pos_why}"])
    elif not nj:
        # no plate solution (MicroObservatory never writes one): say how far the header's pointing is from the target,
        # as information only (a pointing is where the telescope was sent, not proof of where the frame landed)
        offs = []
        far, stars_moved = pointing_wander(frames, moves)     # 1.4.2 (#12)
        wanders = far is not None and far > WANDER_ARCMIN + 2 * stars_moved
        for fr in frames if not wanders else []:
            try:
                ra, dec = fitsinfo.ra_dec(fr["header"])
            except Exception:
                ra = dec = None
            if ra is not None and dec is not None:
                offs.append(_sep_deg(ra, dec, pos[0], pos[1]) * 60.0)
        extra = ""
        if wanders:
            extra = ", and the headers' pointing can't be relied on: see Notes"
            notes.append(f"The headers' pointing can't be relied on: it moves {far:.0f}′ over the run while the stars move "
                         f"{stars_moved:.1f}′. Whether the target is on the frames can't be told from it: look at one "
                         "before reducing.")
        if offs:
            # the table cell stays short enough for its column; the whole story goes in the Notes
            d = float(np.median(offs))
            extra = f"; the headers point {d:.1f}′ from {target}"
            half = _half_field_arcmin(frames[0]["header"])
            edge_note = False
            if half is not None:
                short, diag = half
                if d > diag:
                    extra += ", beyond the frame: see Notes"
                    res["target_may_be_off"] = True   # 1.4.2 (#12): the headline says it too
                    notes.append(f"The target may be off the frames: the headers' pointing is {d:.1f}′ from {target} "
                                 f"(where the telescope was sent, not proof of where the frames landed), farther than "
                                 f"the frame reaches ({diag:.0f}′ from its center to a corner). Look at a frame before "
                                 "reducing.")
                    edge_note = True
                elif d > short * 0.8:
                    extra += ", near the frame's edge: see Notes"
                    notes.append(f"The target may sit near or past the frames' edge: the headers' pointing is {d:.1f}′ "
                                 f"from {target} (where the telescope was sent, not proof of where the frames landed), "
                                 f"and the frame reaches {short:.0f}′ from its center to its nearer edges. Look at a "
                                 "frame before reducing.")
                    edge_note = True
            if not edge_note:
                # Fable 1.0.0 S3: the caveat goes with every pointing, not only the edge warnings, so a close pointing
                # never reads as proof the target is on the frames
                notes.append(f"With no plate solution (WCS) in the frames, the target's place on them can't be "
                             f"checked: the headers' pointing is {d:.1f}′ from {target}, which is where the telescope "
                             "was sent, not proof of where the frames landed.")
        chk.append(["Target on the frame", "Not judged: no sky position (WCS)" + extra])
    else:
        noff = sum(off)
        words = (f"All {nj} judged frames" if nj > 1 else "The 1 judged frame") if nj < n else \
            (f"All {n} frames" if n > 1 else "The 1 frame")
        chk.append(["Target on the frame", words if not noff else
                    f"Off the frame on {noff} of {nj} (from {local_hm(times[off.index(True)])})"])
        if noff:
            notes.append(f"⚠ The target is off the frame on {_nof(noff, 'frame')}.")
    peaks = [t[1] for t in tgt if t[1] is not None]
    if peaks:
        if lin_adu:
            no = sum(over)
            chk.append(["Target brightness", f"Peak {min(peaks):,.0f}–{max(peaks):,.0f} ADU: " +
                        (f"under the linear limit ({lin_adu:,.0f}, {lin_words}) on every frame" if not no else
                         f"at or over the linear limit ({lin_adu:,.0f}, {lin_words}) on {_nof(no, 'frame')}")])
            if no:
                notes.append(f"⚠ The target is at or over the linear limit on {_nof(no, 'frame')}.")
        else:
            chk.append(["Target brightness", f"Peak {min(peaks):,.0f}–{max(peaks):,.0f} ADU (no linear limit: "
                                             f"{lin_words}; type one in Settings)"])
    elif pos is not None and nj:
        chk.append(["Target brightness", "Not judged: the target was not found as a star (too faint, or clouded)"])
    # 1.4.2 (#12): the field's place on the chip
    drifts, scale, drifted = moves["drifts"], moves["scale"], False
    if moves["judged"] < 3:
        chk.append(["Field position", "Not judged: too few stars matched from frame to frame"])
    elif drifts:
        words = []
        for d in drifts:
            t0, t1 = local_hm(times[d["from"]]), local_hm(times[d["to"]])
            rate = f", about {d['rate']:.2g} px a minute" if d["rate"] and d["rate"] < 10 else \
                f", about {d['rate']:.0f} px a minute" if d["rate"] else ""
            words.append(f"{_px_words(d['px'], scale)} from {t0} to {t1}"
                         + (f", in {d['steps']} steps" if d["steps"] else rate))
        worst = max(drifts, key=lambda d: d["px"])
        drifted = worst["px"] > lim["qc_drift_px"]
        chk.append(["Field position", "Drifted " + "; ".join(words) + ("" if drifted else
                                                                      f": under the limit ({lim['qc_drift_px']} px)")])
        if drifted:
            notes.append(f"The field drifted {'; '.join(words)}: stars within {worst['px']:,.0f} px of the edge it moved toward "
                     f"may leave the frame. Check that the comp and check stars stay on it, or leave out the frames after "
                     f"{local_hm(times[worst['from']])}.")
    else:
        chk.append(["Field position", f"Held within {_px_words(max(moves['most'], 1.0), scale)}"])
    if 3 <= moves["judged"] < 0.8 * n:                 # Fable D142-9: never "held" for frames that were not measured
        chk[-1][1] += f" (judged on {moves['judged']} of {n} frames)"
    for j in moves["jumps"]:
        if j["kind"] == "moved":
            notes.append(f"The field moved to another place at {local_hm(times[j['i']])}, too far to say how far: check that "
                         "the target and its comp stars are still on the frames after it.")
    again = [j for j in moves["jumps"] if j["kind"] == "recenter"]
    if again and not drifts and moves["judged"] >= 3:
        chk[-1][1] += f", apart from {_nof(len(again), 'jump')}: see Notes"
    if len(again) >= 3:                               # Fable D142-4: dithering is one note, not one per jump
        notes.append(f"The field moved at once {len(again)} times, by up to {_px_words(max(j['px'] for j in again), scale)} "
                     f"({local_hm(times[again[0]['i']])}–{local_hm(times[again[-1]['i']])}: dithering, recenters or guiding "
                     "jumps): not counted as drift.")
    else:
        for j in again:
            notes.append(f"The field moved {_px_words(j['px'], scale)} at once at {local_hm(times[j['i']])} (a recenter, or a "
                         "guiding jump): not counted as drift.")
    if any(j["kind"] == "flip" for j in moves["jumps"]) and not drifts and chk[-1][0] == "Field position":
        chk[-1][1] += " on each side of the meridian flip"
    res["field"] = {"drifts": [{"px": round(d["px"], 1), "arcmin": None if d["arcmin"] is None else round(d["arcmin"], 2),
                                "from": local_hm(times[d["from"]]), "to": local_hm(times[d["to"]]), "from_index": d["from"],
                                "over": d["px"] > lim["qc_drift_px"],
                                "to_index": d["to"]} for d in drifts], "most_px": round(moves["most"], 1)}
    # star size and shape
    hv = [v for v in hfr if v is not None]
    if 0 < len(hv) < CLEAR_MIN and nc:                # 1.4.2 (#14)
        chk.append(["Star size", f"Not judged: only {_nof(len(hv), 'clear frame')} to measure it on"])
    elif not hv and nc:
        chk.append(["Star size", "Not judged: no clear frames to measure it on"])
    elif hv:
        med = float(np.median(hv))
        grown = [v is not None and v > med * (1 + lim["qc_grow_pct"] / 100.0) for v in hfr]
        ng = sum(grown)
        # 1.2.0 (John, 8 and 12 Dec 2026, nits 2 and 6): the table's range was the middle 90 % of frames while the
        # graph runs from the smallest to the largest, with no unit: say which range is which, so the two agree
        lo5, hi95, lo, hi = (np.percentile(hv, 5), np.percentile(hv, 95), min(hv), max(hv))
        words = f"HFR {lo5:.1f}–{hi95:.1f}{unit} on 90% of frames"
        if f"{lo:.1f}–{hi:.1f}" != f"{lo5:.1f}–{hi95:.1f}":
            words += f" (all {lo:.1f}–{hi:.1f}{unit})"
        words += ", steady" if not ng else f"; {_nof(ng, 'frame')} {lim['qc_grow_pct']}% or more above typical"
        if donut:
            words += ". Defocused stars (donuts), so shape is not judged"
        elif flat:                                    # John 26 Dec: LCO's Texas telescope, as defocused as Tenerife
            words += ". Defocused stars (disks with no dark middle)"
        chk.append(["Star size", words])
        if ng:
            g = _span_words(_runs(grown), times, n_min=2)
            notes.append(f"Stars grew on {_nof(ng, 'frame')}{' (' + g + ')' if g else ''}: focus drift, dew or "
                         "seeing.")
        if not donut and not any(v is not None for v in elong):     # Fable D142-6
            chk.append(["Star shape", f"Not judged: fewer than {SHAPE_STARS} stars on a frame to measure it on"])
        elif not donut:
            ev = [v for v in elong if v is not None]
            if ev:
                ne = sum(v > lim["qc_elong"] for v in ev)
                chk.append(["Star shape", f"Elongation {np.median(ev):.2f} typical" +
                            (f"; {_nof(ne, 'frame')} over {lim['qc_elong']:g}" if ne else ", round stars")])
                if ne:
                    notes.append(f"Stretched stars on {_nof(ne, 'frame')}: tracking or wind.")
    else:
        chk.append(["Star size", "Not judged: no unsaturated stars found"])
    # gaps: from the end of one frame to the start of the next
    gaps = []
    for i in range(1, n):
        a, b = times[i - 1], times[i]
        if a and b:
            idle = (b - a).total_seconds() - (frames[i - 1]["exptime"] or 0)
            if idle > lim["qc_gap_min"] * 60:
                r0, r1 = frames[i - 1]["rotation"], frames[i]["rotation"]
                flip = r0 is not None and r1 is not None and abs(((r1 - r0 + 180) % 360) - 180) > 90
                gaps.append((i, flip, idle / 60))
    if gaps:
        words = "; ".join(f"{local_hm(times[i - 1])}–{local_hm(times[i])} ({m:.0f} min)"
                          f"{', the meridian flip' if fl else ''}" for i, fl, m in gaps[:4])
        more = "; …" if len(gaps) > 4 else ""
        chk.append(["Gaps", f"{len(gaps)}: {words}{more}" if len(gaps) > 1 else f"One: {words}"])
    else:
        chk.append(["Gaps", f"None over {lim['qc_gap_min']} min"])
    res["gaps"] = [{"after_index": i - 1, "before_index": i, "after": frames[i - 1]["file"],
                    "before": frames[i]["file"], "minutes": round(m, 1), "meridian_flip": fl} for i, fl, m in gaps]
    dated = [t for t in times if t]
    zone = local_zones(min(dated), max(dated)) if dated else local_zone(None)
    res["local_time"] = zone                       # 1.2.0 (nit 3): every time in the results is this local time
    span = f", {local_hm(min(dated))}–{local_hm(max(dated))} local time ({zone})" if dated else ""
    chk.append(["Frames", f"{_nof(n, 'light')}, {exp_words}{span}" +
                (f"; {len(skipped)} could not be read" if skipped else "")])
    if dated and (dated[-1] - dated[0]).total_seconds() > 2 * 86400:
        notes.append("The frames span more than two days: is more than one night in this folder?")
    if skipped:
        notes.append(f"{_nof(len(skipped), 'file')} could not be read: "
                     + ", ".join(skipped[:5]) + ("…" if len(skipped) > 5 else ""))
    # the verdict
    nu = sum(usable)
    noff, nover = sum(off), sum(over)
    if starless:
        verdict = BAD
    elif pct > lim["qc_bother_pct"] or nu < lim["qc_min_usable"]:
        verdict = BAD
    elif (not clouds_judged or judged_share < 0.8 or pct > lim["qc_marginal_pct"]
          or 100.0 * noff / n > lim["qc_marginal_pct"] or 100.0 * nover / n > lim["qc_marginal_pct"]
          or drifted or res.get("target_may_be_off")):  # 1.4.2 (#12)
        verdict = MARGINAL
    else:
        verdict = OK
    res.update(verdict=verdict, n_frames=n, n_cloud=nc, n_usable=nu, cloud_pct=round(pct, 1),
               n_off=noff, n_over=nover, clouds_judged=clouds_judged, starless=starless,
               n_cloud_judged=measured + nfew,
               linear_limit_adu=lin_adu, linear_limit_from=lin_words, donut=donut,
               defocused=donut or flat)
    res["summary"] = summary(res, runs, times)
    return res


def summary(res: dict, runs, times) -> str:
    n, nc, nu = res["n_frames"], res["n_cloud"], res["n_usable"]
    lim = res["limits"]
    span = _span_words(runs, times)
    lost = f"{lim['qc_cloud_mag']:g} mag or more of starlight"
    if res["starless"]:
        return "No stars on any frame: overcast, or the frames are not of the sky. Not worth reducing."
    if res["verdict"] == BAD:
        if res["cloud_pct"] > lim["qc_bother_pct"]:
            return (f"Cloud most of the run: {nc} of {n} frames lost {lost}" + (f" (mostly {span})" if span else "")
                    + (f"; only {nu} usable (the minimum is {lim['qc_min_usable']})" if nu < lim["qc_min_usable"]
                       else "") + ". Not worth reducing.")
        if n < lim["qc_min_usable"] and nu == n:
            return (f"A short run: {_nof(n, 'frame')}, fewer than the {lim['qc_min_usable']} usable frames set as the "
                    "minimum (Settings). Not worth reducing.")
        why = []
        if nc:
            why.append(f"{nc} cloud-hit")
        if res["n_off"]:
            why.append(f"{res['n_off']} with the target off the frame")
        if res["n_over"]:
            why.append(f"{res['n_over']} with the target over the linear limit")
        return (f"Only {nu} of {n} frames are usable (the minimum is {lim['qc_min_usable']})"
                + (": " + ", ".join(why) if why else "") + ". Not worth reducing.")
    if res["verdict"] == MARGINAL:
        drifts = [d for d in (res.get("field") or {}).get("drifts") or [] if d["over"]]
        may_be_off = bool(res.get("target_may_be_off"))
        said = []                                     # 1.4.2 (#12): said whatever else is wrong with the night (Fable
        if drifts:                                    # D142-3), so the headline never contradicts a note
            d = max(drifts, key=lambda x: x["px"])
            said.append(f"the field drifted {d['px']:,.0f} px" + (f" ({d['arcmin']:.1f}′)" if d["arcmin"] and
                                                                  d["arcmin"] >= 0.5 else "") + f" from {d['from']}")
        if may_be_off:
            said.append("the target may be off the frames")
        also_ = " and ".join(said)
        look = "Look at one frame before reducing." if may_be_off else \
            "Check that the comp and check stars stay on the frame."
        if not res["clouds_judged"]:
            return "Clouds could not be judged (too few stars matched from frame to frame)" + \
                (f", and {also_}" if said else "") + ". Look at the frames before reducing."
        if res.get("n_cloud_judged", n) < 0.8 * n and not (nc and res["cloud_pct"] > lim["qc_marginal_pct"]):
            return (f"Clouds judged on only {res['n_cloud_judged']} of {n} frames (see the notes)"
                    + (f", and {also_}" if said else "") + ". Look at the frames before reducing.")
        if nc and res["cloud_pct"] > lim["qc_marginal_pct"]:
            if said:
                return (f"Cloud came and went: {nc} of {n} frames lost {lost}" + (f" (mostly {span})" if span else "")
                        + f", and {also_}. {look}")
            return (f"Cloud came and went: {nc} of {n} frames lost {lost}" + (f" (mostly {span})" if span else "") +
                    ". Worth reducing; expect larger error bars than on a clear night.")
        cared = 100.0 * max(res["n_off"], res["n_over"]) / n > lim["qc_marginal_pct"]
        if said and not cared:
            head = f"Mostly clear ({nc} of {n} frames lost {lost})" if nc else "Clear all run"
            return f"{head}, but {also_}. {look}"
        parts = []
        if res["n_off"]:
            parts.append(f"the target is off the frame on {res['n_off']}")
        if res["n_over"]:
            parts.append(f"at or over the linear limit on {res['n_over']}")
        if said:
            return f"Of {n} frames, " + " and ".join(parts) + f"; {also_}. {look}"
        return f"Of {n} frames, " + " and ".join(parts) + ". Worth reducing with care."
    if nc:
        return f"Mostly clear: {nc} of {n} frames lost {lost}."
    return "Clear all run. Worth reducing."


# ---- the results file -----------------------------------------------------------------------------------------------
def outside_store(folder: str) -> str:
    h = hashlib.sha1(os.path.normcase(os.path.abspath(folder)).encode("utf-8")).hexdigest()[:16]
    return os.path.join(settings.data_dir(), "data_quality", f"{h}.json")


def result_path(folder: str, in_library: bool) -> str:
    return os.path.join(folder, RESULT_NAME) if in_library else outside_store(folder)


def _clean(o):
    """NaN and infinity become null (strict JSON readers refuse them)."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def write(folder: str, res: dict, in_library: bool = True) -> str:
    p = result_path(folder, in_library)
    out = _clean(dict(res))
    out["folder"] = folder
    frames = []
    for f in out.get("frames") or []:
        f = dict(f)
        frame_path = f.pop("_path", None)
        if frame_path:   # the frame's folder relative to the result's folder, with / (1.0.0, M6 review S5)
            try:
                rel = os.path.relpath(os.path.dirname(os.path.abspath(frame_path)), os.path.abspath(folder))
            except ValueError:   # another drive (Windows)
                rel = None
            if rel is not None and rel != os.pardir and not rel.startswith(os.pardir + os.sep):
                f["dir"] = "" if rel == "." else rel.replace(os.sep, "/")
        frames.append(f)
    out["frames"] = frames
    settings.write_json(p, out)
    return p


KEEP_PROBLEMS = ("its results file was written by a newer SHOBS-DATA", "its results file is not one SHOBS-DATA wrote")


def read(folder: str, in_library: bool = True) -> dict | None:
    """The saved result, None when there is none; a damaged, foreign or newer file reads as {'problem': …}."""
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
        return {"problem": KEEP_PROBLEMS[1]}
    v = got.get("format_version")
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        return {"problem": KEEP_PROBLEMS[1]}
    if v > FORMAT_VERSION:
        return {"problem": KEEP_PROBLEMS[0]}
    if not isinstance(got.get("verdict"), str) or got.get("verdict") not in VERDICT_WORDS:   # M6 review S8
        return {"problem": "its results file has no verdict"}
    if not _shaped(got):
        return {"problem": "its results file can't be read"}
    return got


def _shaped(got: dict) -> bool:
    """The parts the window shows have the shapes it expects (a hand-edited file may not)."""
    try:
        if not isinstance(got.get("frames", []), list) or not all(isinstance(f, dict) for f in got.get("frames", [])):
            return False
        if not isinstance(got.get("checks", []), list) or not all(
                isinstance(c, (list, tuple)) and len(c) == 2 and all(isinstance(x, str) for x in c)
                for c in got.get("checks", [])):
            return False
        if not isinstance(got.get("notes", []), list) or not all(isinstance(x, str) for x in got.get("notes", [])):
            return False
        if not isinstance(got.get("limits", {}), dict) or not isinstance(got.get("gaps", []), list) or not all(
                isinstance(g, dict) for g in got.get("gaps", [])):
            return False
        for k in ("summary", "checked", "written_by"):
            if k in got and not isinstance(got[k], str):
                return False
        return True
    except Exception:
        return False
