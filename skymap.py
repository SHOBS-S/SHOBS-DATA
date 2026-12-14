"""SHOBS-DATA 1.3.0: the Sky map's sums, apart from the window (John, 14 Dec 2026).

  * footprint(h): where one light frame looked, from its own header. With a plate solution (WCS) the centre and
    corners come from the solution itself (TAN, with SIP when present), never from CRVAL alone (CRVAL is a reference
    point, 2-11' from the centre on ASIAIR frames). Without one, the centre is the mount's RA/DEC (or
    MicroObservatory's target), brought to J2000 when it was written for the date (ASIAIR writes the mount's
    position of date and no EQUINOX), and the size is NAXIS x pixel size / focal length (XPIXSZ already includes the
    binning), or the program's own arcsec-per-pixel key when it writes one (MicroObservatory's IM_SCALE).
  * the projection: a Hammer oval, east to the left as on the sky, centred where you look (whole sky: RA 0h on the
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
DEEP_SHA256 = ""                       # set by the build (tools/build_sky_data.py prints it)
DEEP_BYTES = 0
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


def download_deep(data_dir: str, step=None, cancel=None, opener=None) -> str:
    """Fetch the faint-star file once into the shared SHOBS data folder, check its size and SHA-256, then put it in
    place whole (a temp file beside it, then replace). Returns its path. Raises OSError / ValueError."""
    import tempfile
    import urllib.request
    folder = deep_dir(data_dir)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, DEEP_FILE)
    if not DEEP_SHA256 or not DEEP_BYTES:
        raise ValueError("this version knows no faint-star file to fetch")
    req = urllib.request.Request(DEEP_URL, headers={"User-Agent": "SHOBS-DATA"})
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=folder)
    digest = hashlib.sha256()
    got = 0
    try:
        with os.fdopen(fd, "wb") as out, (opener or urllib.request.urlopen)(req, timeout=30) as resp:
            while True:
                if cancel is not None and cancel.is_set():
                    raise InterruptedError("called off")
                block = resp.read(1 << 20)
                if not block:
                    break
                out.write(block)
                digest.update(block)
                got += len(block)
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


def to_j2000(ra: float, dec: float, when: datetime) -> tuple:
    """A mean position of date (the mount's, as ASIAIR writes it) brought back to J2000."""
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
    if order is None:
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
            return float(v)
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
    """Where one frame looked: {ra, dec (the centre, J2000), corners [[ra, dec] x4 in pixel order], w, h (degrees
    across, along the frame's x and y), pa (degrees east of north of the frame's +y), by: 'solve' | 'mount'}.
    None when the header gives no position."""
    nx, ny = _num(h, "NAXIS1"), _num(h, "NAXIS2")
    if not nx or not ny or nx < 2 or ny < 2:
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
    if not mobs and when is not None and (eq is None or eq < 0 or abs(eq - 2000.0) > 0.5):
        try:
            if eq is not None and eq > 1800.0:                  # an equinox stated as a year other than 2000
                from datetime import timezone
                when = datetime(int(eq), 1, 1, tzinfo=timezone.utc)
            ra, dec = to_j2000(ra, dec, when)
        except (OverflowError, ValueError, OSError):
            pass
    scale = _scale_deg(h)
    if scale is None:
        scale = 0.0
    wd, ht = nx * scale, ny * scale
    rot = _num(h, "ROTATOR", "ROTATANG", "ROTANG", "POSANGLE")
    # ASIAIR writes its solved image angle as ROTATOR: the frame's +y then points to position angle 180 - ROTATOR
    # (checked on 87 of John's solved frames); a frame with no angle is drawn square to RA and Dec
    pa = (180.0 - rot) % 360.0 if rot is not None else 0.0
    corners = corners_from(ra, dec, wd, ht, pa) if scale else []
    return {"ra": round(float(ra), 6), "dec": round(float(dec), 6), "corners": corners, "w": round(wd, 5),
            "h": round(ht, 5), "pa": round(pa, 2), "by": "mount"}


def _pa(ra1, dec1, ra2, dec2) -> float:
    """Position angle (deg east of north) of point 2 seen from point 1."""
    r1, d1, r2, d2 = (math.radians(float(v)) for v in (ra1, dec1, ra2, dec2))
    y = math.sin(r2 - r1) * math.cos(d2)
    x = math.cos(d1) * math.sin(d2) - math.sin(d1) * math.cos(d2) * math.cos(r2 - r1)
    return math.degrees(math.atan2(y, x)) % 360.0


def corners_from(ra: float, dec: float, w: float, h: float, pa: float) -> list:
    """The four corners of a w x h degree frame centred on (ra, dec) whose +y points to position angle pa, in the
    order a plate solution gives them (pixel (0,0), (nx,0), (nx,ny), (0,ny)); north up, east left on the sky
    means +x points to pa + 90 deg... for a normal (not mirrored) image +x points to pa - 90."""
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
    """A Hammer oval centred on (ra0, dec0), scale = pixels per projection unit (the whole oval is 4*sqrt(2) units
    wide), (cx, cy) the pixel at the centre. East is to the left."""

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
        self.m = ry @ rz                                          # sky vector -> view frame (centre on +x)

    @property
    def zoom(self) -> float:
        return self.scale / self.whole_scale()

    @property
    def px_per_deg(self) -> float:
        return self.scale * math.pi / 180.0

    def radius(self) -> float:
        """About how far (deg) from the centre the view reaches (to its corners)."""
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


# ---- grouping nights into what the map draws ----------------------------------------------------------------------
def groups(items: list, near_deg: float = 1.0) -> list:
    """items: (key, ra, dec, payload). One group per target per place: nights of one target whose centres are within
    near_deg of the group's first night share it. Returns [{key, ra, dec, items}] (ra, dec: the mean centre)."""
    out = []
    by_key: dict = {}
    for it in items:
        key, ra, dec = it[0], it[1], it[2]
        for g in by_key.get(key, []):
            if float(separation(ra, dec, g["ra0"], g["dec0"])) <= near_deg:
                g["items"].append(it)
                break
        else:
            g = {"key": key, "ra0": ra, "dec0": dec, "items": [it]}
            by_key.setdefault(key, []).append(g)
            out.append(g)
    for g in out:
        v = unit([i[1] for i in g["items"]], [i[2] for i in g["items"]]).sum(axis=0)
        g["ra"], g["dec"] = (float(x) for x in radec(v))
    return out
