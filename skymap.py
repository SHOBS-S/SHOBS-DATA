"""SHOBS-DATA 1.3.0: the Sky map's sums, apart from the window (John, 14 Dec 2026).

  * footprint(h): where one light frame looked, from its own header. With a plate solution (WCS) the center and
    corners come from the solution itself (TAN, with SIP when present), never from CRVAL alone (CRVAL is a reference
    point, 2-11' from the center on ASIAIR frames). Without one, the center is the mount's RA/DEC (or
    MicroObservatory's target), brought to J2000 when it was written for the date (ASIAIR writes the mount's
    position of date and no EQUINOX), and the size is NAXIS x pixel size / focal length (XPIXSZ already includes the
    binning), or the program's own arcsec-per-pixel key when it writes one (MicroObservatory's IM_SCALE).
  * the projection: a Hammer oval, east to the left as on the sky, centered where you look (whole sky: RA 0h on the
    middle line).
  * the bundled bright stars, constellation figures and Milky Way glow (skydata/), and the faint-star file that is
    downloaded once per PC into the shared SHOBS data folder (~/.shobs/sky/), for every SHOBS app to use.

Nothing here draws or touches Tk; data_app.SkyPage does."""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import re
from datetime import datetime

import numpy as np

APP_DIR = os.path.dirname(os.path.abspath(__file__))
SKY_DIR = os.path.join(APP_DIR, "skydata")
BRIGHT_FILE = "sky_stars.bin.gz"
LINES_FILE = "sky_lines.json"
MW_FILE = "sky_milkyway.bin.gz"
MW_W, MW_H = 720, 360                  # the Milky Way grid: 0.5 deg cells, RA 0..360 across, Dec +90..-90 down
DEEP_FILE = "sky_deep.bin"
DEEP_STEP = 2.0                        # the faint-star file's cells: 2 deg of Dec by about 2 deg of RA
# the faint-star file: published once as a release asset of SHOBS-DATA; its size and SHA-256 are checked after the
# download, so a damaged or different file is never used
DEEP_URL = "https://github.com/SHOBS-S/SHOBS-DATA/releases/download/sky-data-1/sky_deep.bin"
DEEP_SHA256 = "b8320f6dc59322cd65aefb2c30bdde6c2540d1dd22174b80304cae27559f9353"   # tools/build_sky_data.py prints it
DEEP_BYTES = 13545900                  # 1,350,463 stars, magnitude 8.0 to 11.5
MAGIC = b"SHOBSSKY"
STAR = np.dtype([("ra", "<u4"), ("dec", "<i4"), ("mag", "<i2")])
_RA_K = 4294967296.0 / 360.0
_DEC_K = 2147483647.0 / 90.0


# ---- star files ---------------------------------------------------------------------------------------------------
def _records(ra, dec, mag) -> np.ndarray:
    rec = np.empty(len(ra), STAR)
    rec["ra"] = np.round((np.asarray(ra, float) % 360.0) * _RA_K).astype(np.uint64) % 4294967296
    rec["dec"] = np.round(np.clip(np.asarray(dec, float), -90.0, 90.0) * _DEC_K).astype(np.int64)
    rec["mag"] = np.round(np.clip(np.asarray(mag, float), -30.0, 300.0) * 100.0).astype(np.int16)
    return rec


def _unpack(rec: np.ndarray):
    return rec["ra"] / _RA_K, rec["dec"] / _DEC_K, rec["mag"] / 100.0


def pack_stars(ra, dec, mag) -> bytes:
    rec = _records(ra, dec, mag)
    return MAGIC + b"S1" + np.uint32(len(rec)).tobytes() + rec.tobytes()


def unpack_stars(data: bytes):
    if data[:10] != MAGIC + b"S1":
        raise ValueError("not a SHOBS star file")
    n = int(np.frombuffer(data[10:14], "<u4")[0])
    rec = np.frombuffer(data[14:14 + n * STAR.itemsize], STAR)
    if len(rec) != n:
        raise ValueError("the star file is cut short")
    return _unpack(rec)


def _zones() -> list:
    """(first cell, number of RA cells) for each 2 deg Dec zone, south to north."""
    out, first = [], 0
    nz = int(round(180.0 / DEEP_STEP))
    for z in range(nz):
        mid = -90.0 + (z + 0.5) * DEEP_STEP
        n = max(1, int(round(360.0 * math.cos(math.radians(mid)) / DEEP_STEP)))
        out.append((first, n))
        first += n
    return out


ZONES = _zones()
N_CELLS = ZONES[-1][0] + ZONES[-1][1]


def cell_of(ra, dec) -> np.ndarray:
    ra = np.asarray(ra, float) % 360.0
    z = np.clip(((np.asarray(dec, float) + 90.0) / DEEP_STEP).astype(int), 0, len(ZONES) - 1)
    first = np.array([a for a, _ in ZONES])[z]
    n = np.array([b for _, b in ZONES])[z]
    return first + np.minimum((ra / 360.0 * n).astype(int), n - 1)


def pack_deep(ra, dec, mag) -> bytes:
    cells = cell_of(ra, dec)
    order = np.lexsort((np.asarray(mag), cells))
    rec = _records(np.asarray(ra)[order], np.asarray(dec)[order], np.asarray(mag)[order])
    counts = np.bincount(cells[order], minlength=N_CELLS)
    offsets = np.concatenate([[0], np.cumsum(counts)]).astype("<u4")
    return MAGIC + b"D1" + np.uint32(N_CELLS).tobytes() + np.uint32(len(rec)).tobytes() + offsets.tobytes() + \
        rec.tobytes()


class DeepStars:
    """The faint-star file, read a few cells at a time (it stays on disk)."""

    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as fh:
            head = fh.read(18)
            if head[:10] != MAGIC + b"D1":
                raise ValueError("not a SHOBS faint-star file")
            ncell, self.n = (int(x) for x in np.frombuffer(head[10:18], "<u4"))
            if ncell != N_CELLS:
                raise ValueError("the faint-star file has another layout")
            self.offsets = np.frombuffer(fh.read(4 * (N_CELLS + 1)), "<u4").astype(np.int64)
        self.base = 18 + 4 * (N_CELLS + 1)
        if os.path.getsize(path) != self.base + self.n * STAR.itemsize or self.offsets[-1] != self.n:
            raise ValueError("the faint-star file is cut short")
        self.mm = np.memmap(path, dtype=STAR, mode="r", offset=self.base, shape=(self.n,))

    def cells_near(self, ra0: float, dec0: float, radius: float) -> list:
        lo, hi = max(-90.0, dec0 - radius), min(90.0, dec0 + radius)
        out = []
        for z, (first, n) in enumerate(ZONES):
            zlo = -90.0 + z * DEEP_STEP
            if zlo + DEEP_STEP < lo or zlo > hi:
                continue
            c = max(math.cos(math.radians(min(abs(zlo), abs(zlo + DEEP_STEP)))), 1e-6)
            half = 180.0 if (lo <= -89.0 or hi >= 89.0) else min(180.0, radius / c + 360.0 / n)
            if half >= 180.0:
                out.extend(range(first, first + n))
                continue
            for k in range(n):
                mid = (k + 0.5) * 360.0 / n
                if abs((mid - ra0 + 180.0) % 360.0 - 180.0) <= half:
                    out.append(first + k)
        return out

    def near(self, ra0: float, dec0: float, radius: float, limit: int = 400000):
        parts = []
        total = 0
        for c in self.cells_near(ra0, dec0, radius):
            a, b = int(self.offsets[c]), int(self.offsets[c + 1])
            if b > a:
                parts.append(np.asarray(self.mm[a:b]))
                total += b - a
                if total >= limit:
                    break
        if not parts:
            return np.zeros(0), np.zeros(0), np.zeros(0)
        return _unpack(np.concatenate(parts))


def load_bright():
    with gzip.open(os.path.join(SKY_DIR, BRIGHT_FILE), "rb") as fh:
        return unpack_stars(fh.read())


def load_lines() -> dict:
    with open(os.path.join(SKY_DIR, LINES_FILE), encoding="utf-8") as fh:
        return json.load(fh)


def load_milky_way() -> np.ndarray:
    with gzip.open(os.path.join(SKY_DIR, MW_FILE), "rb") as fh:
        return np.frombuffer(fh.read(), np.uint8).reshape(MW_H, MW_W)


def deep_dir(data_dir: str) -> str:
    return os.path.join(data_dir, "sky")


def deep_path(data_dir: str) -> str:
    return os.path.join(deep_dir(data_dir), DEEP_FILE)


def deep_ok(path: str) -> bool:
    try:
        return os.path.getsize(path) == DEEP_BYTES and DEEP_BYTES > 0
    except OSError:
        return False


def part_path(folder: str) -> str:
    """This program's part-file (its process number in the name: two SHOBS programs fetching at once never share
    one)."""
    return os.path.join(folder, f"{DEEP_FILE}.{os.getpid()}.part")


def sweep_parts(folder: str, older_than: float = 3600.0) -> None:
    """Remove part-files left by a download cut off long ago (a program closed mid-download)."""
    import time
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for n in names:
        if n.startswith(DEEP_FILE) and n.endswith(".part"):
            p = os.path.join(folder, n)
            try:
                if time.time() - os.path.getmtime(p) > older_than:
                    os.remove(p)
            except OSError:
                pass


def download_deep(data_dir: str, step=None, cancel=None, opener=None) -> str:
    """Fetch the faint-star file once into the shared SHOBS data folder, check its size and SHA-256, then put it in
    place whole. It is written to a part-file beside it (part_path), then renamed; one left by a download cut off
    hard is removed after an hour (sweep_parts, at every download and whenever the Sky map opens the file). Returns its path. Raises
    OSError / ValueError, or InterruptedError when called off."""
    import urllib.request
    folder = deep_dir(data_dir)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, DEEP_FILE)
    sweep_parts(folder)
    tmp = part_path(folder)
    if not DEEP_SHA256 or not DEEP_BYTES:
        raise ValueError("this version knows no faint-star file to fetch")
    req = urllib.request.Request(DEEP_URL, headers={"User-Agent": "SHOBS-DATA"})
    digest = hashlib.sha256()
    got = 0
    try:
        with open(tmp, "wb") as out, (opener or urllib.request.urlopen)(req, timeout=30) as resp:
            while True:
                if cancel is not None and cancel.is_set():
                    raise InterruptedError("called off")
                block = resp.read(1 << 20)
                if not block:
                    break
                got += len(block)
                if got > DEEP_BYTES:
                    raise ValueError("the faint-star file that came is bigger than expected")
                out.write(block)
                digest.update(block)
                if step:
                    step(got)
        if got != DEEP_BYTES or digest.hexdigest() != DEEP_SHA256:
            raise ValueError("the faint-star file that came is not the expected one")
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return dest


# ---- vectors and precession -----------------------------------------------------------------------------------
def unit(ra, dec) -> np.ndarray:
    r, d = np.radians(ra), np.radians(dec)
    cd = np.cos(d)
    return np.stack([cd * np.cos(r), cd * np.sin(r), np.sin(d)], axis=-1)


def radec(v) -> tuple:
    v = np.asarray(v, float)
    ra = np.degrees(np.arctan2(v[..., 1], v[..., 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(v[..., 2] / np.linalg.norm(v, axis=-1), -1.0, 1.0)))
    return ra, dec


def separation(ra1, dec1, ra2, dec2):
    a, b = unit(ra1, dec1), unit(ra2, dec2)
    return np.degrees(np.arccos(np.clip(np.sum(a * b, axis=-1), -1.0, 1.0)))


def _precession_matrix(t: float) -> np.ndarray:
    """J2000 to mean equator and equinox of Julian centuries t after J2000 (IAU 1976, Lieske 1977)."""
    as_ = math.pi / 180.0 / 3600.0
    zeta = (2306.2181 * t + 0.30188 * t * t + 0.017998 * t ** 3) * as_
    z = (2306.2181 * t + 1.09468 * t * t + 0.018203 * t ** 3) * as_
    theta = (2004.3109 * t - 0.42665 * t * t - 0.041833 * t ** 3) * as_

    def rz(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

    def ry(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])

    return rz(z) @ ry(theta) @ rz(zeta)


def to_j2000(ra: float, dec: float, when: datetime | None = None, year: float | None = None) -> tuple:
    """A mean position of date (the mount's, as ASIAIR writes it), or of a Julian epoch year, brought back to J2000."""
    if year is not None:
        t = (year - 2000.0) / 100.0
    else:
        jd = 2440587.5 + when.timestamp() / 86400.0
        t = (jd - 2451545.0) / 36525.0
    v = unit(ra, dec)
    back = _precession_matrix(t).T @ v
    r, d = radec(back)
    return float(r), float(d)


# ---- the footprint of one frame -------------------------------------------------------------------------------------
def _num(h: dict, *keys):
    for k in keys:
        v = h.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            f = float(v)
        elif isinstance(v, str):
            try:
                f = float(v.strip())
            except ValueError:
                continue
        else:
            continue
        if f == f and abs(f) != float("inf"):
            return f
    return None


def _cd(h: dict):
    """The CD matrix (deg/pixel) from CD, PC x CDELT, or CDELT with CROTA2."""
    cd = [_num(h, k) for k in ("CD1_1", "CD1_2", "CD2_1", "CD2_2")]
    if all(v is not None for v in cd):
        return np.array([[cd[0], cd[1]], [cd[2], cd[3]]])
    c1, c2 = _num(h, "CDELT1"), _num(h, "CDELT2")
    if c1 is None or c2 is None:
        return None
    pc = [_num(h, k) for k in ("PC1_1", "PC1_2", "PC2_1", "PC2_2")]
    if all(v is not None for v in pc):
        return np.array([[c1 * pc[0], c1 * pc[1]], [c2 * pc[2], c2 * pc[3]]])
    rot = math.radians(_num(h, "CROTA2", "CROTA1") or 0.0)
    c, s = math.cos(rot), math.sin(rot)
    return np.array([[c1 * c, -c2 * s], [c1 * s, c2 * c]])


def _sip(h: dict, letter: str):
    order = _num(h, f"{letter}_ORDER")
    if order is None or not 1 <= order <= 9:          # a damaged order (3000, 1e6) would stall the read: no SIP
        return []
    terms = []
    for p in range(int(order) + 1):
        for q in range(int(order) + 1 - p):
            v = _num(h, f"{letter}_{p}_{q}")
            if v:
                terms.append((p, q, v))
    return terms


class Wcs:
    """The plate solution of a TAN (gnomonic) frame, with SIP distortion when the header has it."""

    def __init__(self, h: dict):
        t1, t2 = str(h.get("CTYPE1") or "").upper(), str(h.get("CTYPE2") or "").upper()
        if not (t1.startswith("RA---TAN") and t2.startswith("DEC--TAN")):
            raise ValueError("not a TAN plate solution")
        self.crval = (_num(h, "CRVAL1"), _num(h, "CRVAL2"))
        self.crpix = (_num(h, "CRPIX1"), _num(h, "CRPIX2"))
        self.cd = _cd(h)
        if None in self.crval or None in self.crpix or self.cd is None:
            raise ValueError("the plate solution is not complete")
        if abs(np.linalg.det(self.cd)) < 1e-14 or abs(np.linalg.det(self.cd)) > 1.0:
            raise ValueError("the plate solution's scale is not usable")
        sip = "SIP" in t1
        self.a = _sip(h, "A") if sip else []
        self.b = _sip(h, "B") if sip else []
        ra0, dec0 = np.radians(self.crval[0]), np.radians(self.crval[1])
        # LONPOLE: 180 by default for TAN, but 0 when the reference point is the pole itself; another value turns the
        # tangent plane about the reference point
        lonpole = _num(h, "LONPOLE")
        if lonpole is None:
            lonpole = 0.0 if self.crval[1] >= 90.0 else 180.0
        self._turn = math.radians(180.0 - lonpole)
        # native to celestial: the rotation that takes the tangent point to (ra0, dec0), north up (LONPOLE 180)
        self._r = np.array([[-math.sin(ra0), -math.sin(dec0) * math.cos(ra0), math.cos(dec0) * math.cos(ra0)],
                            [math.cos(ra0), -math.sin(dec0) * math.sin(ra0), math.cos(dec0) * math.sin(ra0)],
                            [0.0, math.cos(dec0), math.sin(dec0)]])

    def sky(self, x, y) -> tuple:
        """(RA, Dec) of FITS pixel (x, y), 1-based as CRPIX is."""
        u = np.asarray(x, float) - self.crpix[0]
        v = np.asarray(y, float) - self.crpix[1]
        du = sum(c * u ** p * v ** q for p, q, c in self.a) if self.a else 0.0
        dv = sum(c * u ** p * v ** q for p, q, c in self.b) if self.b else 0.0
        u, v = u + du, v + dv
        xi = self.cd[0, 0] * u + self.cd[0, 1] * v
        eta = self.cd[1, 0] * u + self.cd[1, 1] * v
        # gnomonic: the point on the tangent plane, then back onto the sphere (xi east, eta north)
        xr, er = np.radians(xi), np.radians(eta)
        if self._turn:
            c, sn = math.cos(self._turn), math.sin(self._turn)
            xr, er = c * xr - sn * er, sn * xr + c * er
        vec = np.stack([xr, er, np.ones_like(xr)], axis=-1)
        vec = vec / np.linalg.norm(vec, axis=-1, keepdims=True)
        out = vec @ self._r.T
        return radec(out)


def _scale_deg(h: dict) -> float | None:
    """Degrees per pixel without a plate solution: the program's own arcsec-per-pixel key, else pixel size over
    focal length (XPIXSZ already includes the binning: ASIAIR writes 11.28 um at bin 3)."""
    s = _num(h, "SECPIX", "PIXSCALE", "SCALE", "IM_SCALE")
    if s is not None and 0.01 < s < 600.0:
        return s / 3600.0
    pix, fl = _num(h, "XPIXSZ", "PIXSIZE1"), _num(h, "FOCALLEN")
    if pix is not None and fl is not None and pix > 0 and fl > 0:
        d = math.degrees(pix * 1e-3 / fl)
        if 1e-6 < d < 1.0:
            return d
    return None


_EPOCH_YEAR = re.compile(r"(\d{4}(?:\.\d*)?)")


def _equinox(h: dict):
    """The header's stated equinox as a year (2000.0 for 'J2000'), or None when it says none."""
    for k in ("EQUINOX", "EPOCH"):
        v = h.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v) if v == v and abs(v) != float("inf") else None
        if isinstance(v, str):
            m = _EPOCH_YEAR.search(v)
            if m:
                return float(m[1])
            if v.strip().upper() in ("JNOW", "NOW", "APPARENT", "TOPOCENTRIC"):
                return -1.0
    return None


def _mount_radec(h: dict):
    ra, dec = _num(h, "RA", "OBJCTRA_DEG"), _num(h, "DEC")
    if ra is not None and dec is not None:
        return ra % 360.0, dec
    import fitsinfo
    ra, dec = fitsinfo.ra_dec({k: v for k, v in h.items() if k not in ("CRVAL1", "CRVAL2", "CTYPE1", "CTYPE2")})
    return ra, dec


def footprint(h: dict, when: datetime | None = None, mobs: bool = False) -> dict | None:
    """Where one frame looked: {ra, dec (the center, J2000), corners [[ra, dec] x4 in pixel order], w, h (degrees
    across, along the frame's x and y), pa (degrees east of north of the frame's +y), by: 'solve' | 'mount'}.
    None when the header gives no position."""
    nx, ny = _num(h, "NAXIS1"), _num(h, "NAXIS2")
    if not nx or not ny or not (2 <= nx <= 200000 and 2 <= ny <= 200000):
        return None
    try:
        w = Wcs(h)
    except (ValueError, TypeError, ZeroDivisionError, np.linalg.LinAlgError):
        w = None
    if w is not None:
        try:
            xs = np.array([0.5, nx + 0.5, nx + 0.5, 0.5, (nx + 1) / 2, (nx + 1) / 2])
            ys = np.array([0.5, 0.5, ny + 0.5, ny + 0.5, (ny + 1) / 2, (ny + 1) / 2 + 1.0])
            ra, dec = w.sky(xs, ys)
            if np.all(np.isfinite(ra)) and np.all(np.isfinite(dec)):
                width = float(separation(ra[0], dec[0], ra[1], dec[1]))
                height = float(separation(ra[1], dec[1], ra[2], dec[2]))
                pa = _pa(ra[4], dec[4], ra[5], dec[5])
                if 0 < width < 30 and 0 < height < 30:
                    return {"ra": round(float(ra[4]), 6), "dec": round(float(dec[4]), 6),
                            "corners": [[round(float(a), 6), round(float(b), 6)] for a, b in zip(ra[:4], dec[:4])],
                            "w": round(width, 5), "h": round(height, 5), "pa": round(pa, 2), "by": "solve"}
        except (ValueError, FloatingPointError, OverflowError):
            pass
    ra, dec = _mount_radec(h)
    if ra is None or dec is None or not (-90.0 <= dec <= 90.0):
        return None
    eq = _equinox(h)
    if not mobs and (eq is None or eq < 0 or abs(eq - 2000.0) > 0.01):
        try:
            if eq is not None and 1800.0 < eq < 2200.0:         # an equinox stated as a year other than 2000
                ra, dec = to_j2000(ra, dec, year=eq)
            elif when is not None:                              # none stated (ASIAIR) or 'JNOW': of the date
                ra, dec = to_j2000(ra, dec, when)
        except (OverflowError, ValueError, OSError):
            pass
    scale = _scale_deg(h)
    wd, ht = (nx * scale, ny * scale) if scale else (0.0, 0.0)
    if not (0.0 < wd <= 30.0 and 0.0 < ht <= 30.0):
        scale, wd, ht = 0.0, 0.0, 0.0                           # no believable size: placed, but no field drawn
    rot = _num(h, "ROTATOR") if is_asiair(h) else None
    # the ASIAIR writes its solved image angle as ROTATOR: the frame's +y then points to position angle 180 - ROTATOR
    # (checked on 87 of John's solved frames). Other programs' rotator angles are not known to mean the same (N.I.N.A.
    # writes the rotator's own angle), so their frames, like any with no angle, are drawn square to RA and Dec.
    pa = (180.0 - rot) % 360.0 if rot is not None else 0.0
    corners = corners_from(ra, dec, wd, ht, pa) if scale else []
    return {"ra": round(float(ra), 6), "dec": round(float(dec), 6), "corners": corners, "w": round(wd, 5),
            "h": round(ht, 5), "pa": round(pa, 2), "by": "mount"}


def is_asiair(h: dict) -> bool:
    """A frame written by the ASIAIR (CREATOR 'ZWO 2600AIR', 'ZWO ASIAIR Mini'…)."""
    return str(h.get("CREATOR") or "").strip().upper().startswith("ZWO")


def _pa(ra1, dec1, ra2, dec2) -> float:
    """Position angle (deg east of north) of point 2 seen from point 1."""
    r1, d1, r2, d2 = (math.radians(float(v)) for v in (ra1, dec1, ra2, dec2))
    y = math.sin(r2 - r1) * math.cos(d2)
    x = math.cos(d1) * math.sin(d2) - math.sin(d1) * math.cos(d2) * math.cos(r2 - r1)
    return math.degrees(math.atan2(y, x)) % 360.0


def corners_from(ra: float, dec: float, w: float, h: float, pa: float) -> list:
    """The four corners of a w x h degree frame centered on (ra, dec) whose +y points to position angle pa, in the
    order a plate solution gives them (pixel (0,0), (nx,0), (nx,ny), (0,ny)). As in a normal (not mirrored) image,
    +x points to position angle pa - 90 (west of +y); a mirrored frame has the same rectangle."""
    r0, d0 = math.radians(ra), math.radians(dec)
    rot = np.array([[-math.sin(r0), -math.sin(d0) * math.cos(r0), math.cos(d0) * math.cos(r0)],
                    [math.cos(r0), -math.sin(d0) * math.sin(r0), math.cos(d0) * math.sin(r0)],
                    [0.0, math.cos(d0), math.sin(d0)]])
    p = math.radians(pa)
    yv = np.array([math.sin(p), math.cos(p)])                   # +y on the tangent plane (xi east, eta north)
    xv = np.array([-math.cos(p), math.sin(p)])                  # +x: 90 deg clockwise of +y seen on the sky (west)
    out = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        t = math.tan(math.radians(w / 2)) * sx * xv + math.tan(math.radians(h / 2)) * sy * yv
        v = np.array([t[0], t[1], 1.0])
        v = rot @ (v / np.linalg.norm(v))
        r, d = radec(v)
        out.append([round(float(r), 6), round(float(d), 6)])
    return out


# ---- the projection ---------------------------------------------------------------------------------------------
SQ2 = math.sqrt(2.0)


class View:
    """A Hammer oval centered on (ra0, dec0), scale = pixels per projection unit (the whole oval is 4*sqrt(2) units
    wide), (cx, cy) the pixel at the center. East is to the left."""

    def __init__(self, width: int, height: int, ra0: float = 0.0, dec0: float = 0.0, scale: float | None = None):
        self.width, self.height = int(width), int(height)
        self.cx, self.cy = self.width / 2.0, self.height / 2.0
        self.ra0, self.dec0 = ra0 % 360.0, max(-90.0, min(90.0, dec0))
        self.scale = scale if scale else self.whole_scale()
        self._set()

    def whole_scale(self) -> float:
        return min((self.width - 8) / (4 * SQ2), (self.height - 8) / (2 * SQ2))

    def _set(self):
        r, d = math.radians(self.ra0), math.radians(self.dec0)
        rz = np.array([[math.cos(r), math.sin(r), 0], [-math.sin(r), math.cos(r), 0], [0, 0, 1]])
        ry = np.array([[math.cos(d), 0, math.sin(d)], [0, 1, 0], [-math.sin(d), 0, math.cos(d)]])
        self.m = ry @ rz                                          # sky vector -> view frame (center on +x)

    @property
    def zoom(self) -> float:
        return self.scale / self.whole_scale()

    @property
    def px_per_deg(self) -> float:
        return self.scale * math.pi / 180.0

    def radius(self) -> float:
        """About how far (deg) from the center the view reaches (to its corners)."""
        if self.zoom <= 1.5:
            return 180.0
        return min(180.0, math.hypot(self.width, self.height) / 2.0 / self.px_per_deg * 1.15)

    def forward(self, ra, dec):
        """(x, y) pixels and a mask of the points on the visible side (the whole sphere is visible in Hammer, but the
        back seam is split, so points near it are flagged for line drawing)."""
        v = unit(ra, dec) @ self.m.T
        lon = np.arctan2(v[..., 1], v[..., 0])
        lat = np.arcsin(np.clip(v[..., 2], -1.0, 1.0))
        den = np.sqrt(1.0 + np.cos(lat) * np.cos(lon / 2.0))
        hx = 2.0 * SQ2 * np.cos(lat) * np.sin(lon / 2.0) / den
        hy = SQ2 * np.sin(lat) / den
        return self.cx - hx * self.scale, self.cy - hy * self.scale, lon

    def inverse(self, x, y):
        """(ra, dec, inside) of pixels."""
        hx = (self.cx - np.asarray(x, float)) / self.scale
        hy = (self.cy - np.asarray(y, float)) / self.scale
        inside = (hx / (2 * SQ2)) ** 2 + (hy / SQ2) ** 2 <= 1.0
        z = np.sqrt(np.clip(1.0 - (hx / 4.0) ** 2 - (hy / 2.0) ** 2, 0.0, None))
        lon = 2.0 * np.arctan2(z * hx, 2.0 * (2.0 * z * z - 1.0))
        lat = np.arcsin(np.clip(z * hy, -1.0, 1.0))
        cl = np.cos(lat)
        v = np.stack([cl * np.cos(lon), cl * np.sin(lon), np.sin(lat)], axis=-1) @ self.m
        ra, dec = radec(v)
        return ra, dec, inside

    def moved(self, ra0: float, dec0: float, scale: float | None = None) -> "View":
        return View(self.width, self.height, ra0, dec0, scale if scale is not None else self.scale)


# ---- the picture under the lines: sky, Milky Way and stars ----------------------------------------------------------
SKY_RGB = (20, 34, 46)            # inside the oval
OUT_RGB = (14, 26, 36)            # around it
MW_RGB = (74, 92, 112)            # the Milky Way at its brightest
STAR_RGB = (232, 238, 243)


def star_limit(view: View) -> float:
    """Faintest magnitude drawn at this zoom: about 6 for the whole sky, 8 by 8x, then the faint file's 11.5."""
    z = view.zoom
    return float(min(11.5, 6.0 + 2.6 * math.log10(max(z, 1.0)) + (1.5 if z > 12 else 0.0)))


def render(view: View, mw: np.ndarray | None, stars, step: int = 1, dot: float = 1.0) -> np.ndarray:
    """The RGB picture (height x width x 3, uint8) of the oval, the Milky Way glow (when mw is given) and the stars
    ((ra, dec, mag) arrays, already cut to what is near the view). step 2 or 3 draws at a half or a third of the size
    (a very big window, or while dragging), doubled or tripled after. dot: the screen's scaling (1.5 at 150 %, never
    below 1), so a star is as big to the eye on a 4K screen as at 100 %."""
    dot = max(1.0, float(dot))
    w, h = max(1, -(-view.width // step)), max(1, -(-view.height // step))     # (rounded up: no bare strip)
    ys, xs = np.mgrid[0:h, 0:w]
    ra, dec, inside = view.inverse((xs + 0.5) * step, (ys + 0.5) * step)
    img = np.empty((h, w, 3), np.float32)
    img[:] = OUT_RGB
    sky = np.array(SKY_RGB, np.float32)
    img[inside] = sky
    if mw is not None:
        fx = ra / 360.0 * MW_W - 0.5
        fy = np.clip((90.0 - dec) / 180.0 * MW_H - 0.5, 0.0, MW_H - 1.001)
        x0 = np.floor(fx).astype(int)
        y0 = fy.astype(int)
        tx, ty = (fx - x0).astype(np.float32), (fy - y0).astype(np.float32)
        x0, x1 = x0 % MW_W, (x0 + 1) % MW_W
        g = mw.astype(np.float32)
        top = g[y0, x0] * (1 - tx) + g[y0, x1] * tx
        bot = g[y0 + 1, x0] * (1 - tx) + g[y0 + 1, x1] * tx
        a = ((top * (1 - ty) + bot * ty) / 255.0) * inside
        a = (a ** 1.3)[..., None] * 0.55
        img = img * (1 - a) + np.array(MW_RGB, np.float32) * a
    if stars is not None and len(stars[0]):
        sra, sdec, smag = stars
        lim = star_limit(view)
        keep = smag <= lim
        sra, sdec, smag = sra[keep], sdec[keep], smag[keep]
        x, y, _ = view.forward(sra, sdec)
        x, y = x / step, y / step
        ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        x, y, smag = x[ok], y[ok], smag[ok]
        # brightness by magnitude; the brightest get a small disc
        b = np.clip(0.4 + (lim - smag) / 6.0, 0.4, 1.0).astype(np.float32)
        rad = np.clip((0.35 + (lim - smag) * 0.32 + (0.3 if lim > 8.0 else 0.0)) * dot / step, 0.0, 3.5 * dot)
        xi, yi = x.astype(int), y.astype(int)
        star = np.array(STAR_RGB, np.float32)
        flat = img.reshape(-1, 3)
        idx = yi * w + xi
        base = flat[idx]
        flat[idx] = np.maximum(base, star * b[:, None])
        # the bigger ones as soft discs, stamped a star at a time with array slices (Fable: at 150 % every star is
        # a disc, so the old pixel-by-pixel loop cost about twice as long with a few thousand stars)
        for k in np.nonzero(rad >= 0.8)[0]:
            r = float(rad[k])
            ri = int(math.ceil(r))
            x0, y0 = int(xi[k]), int(yi[k])
            ya, yb = max(0, y0 - ri), min(h, y0 + ri + 1)
            xa, xb = max(0, x0 - ri), min(w, x0 + ri + 1)
            if ya >= yb or xa >= xb:
                continue
            dy, dx = np.mgrid[ya - y0:yb - y0, xa - x0:xb - x0]
            f = np.clip(r + 0.5 - np.hypot(dx, dy), 0.0, 1.0).astype(np.float32)
            patch = img[ya:yb, xa:xb]
            np.maximum(patch, star[None, None, :] * (b[k] * f)[..., None], out=patch)
    return np.clip(img, 0, 255).astype(np.uint8)


def ppm(img: np.ndarray) -> bytes:
    """The picture as PPM bytes (Tk's PhotoImage reads them; no Pillow needed)."""
    h, w = img.shape[:2]
    return f"P6 {w} {h} 255 ".encode("ascii") + np.ascontiguousarray(img).tobytes()


def stars_near(view: View, bright, deep: "DeepStars | None"):
    """The stars to draw for this view: the bright set cut to the view, and the faint file's cells when zoomed in."""
    ra, dec, mag = bright
    r = view.radius()
    if r < 180.0:
        near = separation(ra, dec, view.ra0, view.dec0) <= r + 1.0
        ra, dec, mag = ra[near], dec[near], mag[near]
    if deep is not None and star_limit(view) > 8.0 and r <= 20.0:
        dra, ddec, dmag = deep.near(view.ra0, view.dec0, r + 1.0)
        ra, dec, mag = np.concatenate([ra, dra]), np.concatenate([dec, ddec]), np.concatenate([mag, dmag])
    return ra, dec, mag


def graticule(view: View) -> list:
    """RA/Dec grid lines as lists of (ra, dec) points: every 2h and 30 deg for the whole sky, finer when zoomed in."""
    pd = view.px_per_deg
    steps_ra = [30.0, 15.0, 7.5, 3.75, 1.25, 0.25, 0.125, 1 / 24]
    steps_dec = [30.0, 15.0, 10.0, 5.0, 2.0, 1.0, 0.5, 1 / 6, 1 / 12]
    sd = next((s for s in reversed(steps_dec) if s * pd >= 90), 30.0)
    cos = max(math.cos(math.radians(view.dec0)), 0.1)
    sr = next((s for s in reversed(steps_ra) if s * pd * cos >= 90), 30.0)
    r = view.radius()
    lines = []
    lo, hi = (-90.0, 90.0) if r >= 180 else (max(-90.0, view.dec0 - r), min(90.0, view.dec0 + r))
    n = 180 if r >= 90 else 90
    d = math.ceil(lo / sd) * sd
    while d <= hi + 1e-9:
        if abs(d) < 89.99:
            if r >= 180 or abs(d) + r >= 90:
                ras = np.linspace(0, 360, 2 * n + 1)
            else:
                half = min(180.0, r / max(math.cos(math.radians(d)), 0.05))
                ras = np.linspace(view.ra0 - half, view.ra0 + half, n + 1)
            lines.append(("dec", d, list(zip(ras % 360.0, [d] * len(ras)))))
        d += sd
    a = 0.0
    while a < 360.0 - 1e-9:
        if r >= 180 or abs((a - view.ra0 + 180) % 360 - 180) <= min(180.0, r / max(cos, 0.05) + sr):
            decs = np.linspace(max(lo, -89.0), min(hi, 89.0), n + 1)
            lines.append(("ra", a, list(zip([a] * len(decs), decs))))
        a += sr
    return lines


def ra_words(ra: float, seconds: bool = False) -> str:
    """'23h', '23h30m', or with seconds '8h06m30s' (for grid lines closer than a minute of RA)."""
    total = int(math.floor((ra % 360.0) / 15.0 * 3600.0 + 0.5)) % 86400
    hh, rest = divmod(total, 3600)
    mm, ss = divmod(rest, 60)
    if seconds and ss:
        return f"{hh}h{mm:02d}m{ss:02d}s"
    if not seconds:
        mm = int(math.floor((ra % 360.0) / 15.0 * 60.0 + 0.5)) % 1440
        hh, mm = divmod(mm, 60)
    return f"{hh}h" if mm == 0 else f"{hh}h{mm:02d}m"


def dec_words(dec: float) -> str:
    d = abs(dec)
    dd = int(d)
    mm = int(math.floor((d - dd) * 60 + 0.5))
    if mm == 60:
        dd, mm = dd + 1, 0
    s = "-" if dec < -1e-9 else "+"
    return f"{s}{dd}°" if mm == 0 else f"{s}{dd}°{mm:02d}′"


# ---- grouping nights into what the map draws ----------------------------------------------------------------------
def groups(items: list, near_deg: float = 1.0) -> list:
    """items: (keys, ra, dec, payload), keys a set of target keys (one field can be filed under two names). One group
    per target per place: a field joins the first group within near_deg of it that shares one of its keys (the group
    then answers to all of them). Returns [{keys, ra, dec, items}] (ra, dec: the mean center)."""
    out = []
    for it in items:
        keys, ra, dec = set(it[0]), it[1], it[2]
        for g in out:
            if g["keys"] & keys and float(separation(ra, dec, g["ra0"], g["dec0"])) <= near_deg:
                g["items"].append(it)
                g["keys"] |= keys
                break
        else:
            out.append({"keys": set(keys), "ra0": ra, "dec0": dec, "items": [it]})
    for g in out:
        v = unit([i[1] for i in g["items"]], [i[2] for i in g["items"]]).sum(axis=0)
        g["ra"], g["dec"] = (float(x) for x in radec(v))
    return out
