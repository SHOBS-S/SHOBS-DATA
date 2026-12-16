"""1.4.0 (#7): the night of 15-16 Dec 2026 as the ASIAIR left it (small frames): HD219134 lights saved as flats
(Flat mode: IMAGETYP Flat, no OBJECT, no site, no plate solve, the mount's position of date), the night's real flats
at dawn (two exposures, two focus settings, parked at the pole) and the S033 lights of the same night."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import numpy as np
from astropy.io import fits

HD_RA, HD_DEC = 348.3207, 57.1684             # HD 219134, J2000 (SIMBAD)


def picture(kind: str, seed: int = 0, shape=(48, 64)) -> np.ndarray:
    """'sky': dark sky (median ~503, noise ~4) with a few stars; 'flat': bright, even light (~18,000 ADU)."""
    rng = np.random.default_rng(seed)
    if kind == "sky":
        d = 503 + rng.normal(0, 4.4, size=shape)
        for y, x, peak in ((10, 12, 9000), (30, 40, 4000), (20, 55, 1500), (40, 8, 2500)):
            d[y - 1:y + 2, x - 1:x + 2] += peak / 3
            d[y, x] += peak
    elif kind == "dark":
        d = 503 + rng.normal(0, 4.4, size=shape)
    else:
        yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
        vig = 1 - 0.08 * (((yy - shape[0] / 2) / shape[0]) ** 2 + ((xx - shape[1] / 2) / shape[1]) ** 2)
        d = 18060 * vig + rng.normal(0, 130, size=shape)
    return np.clip(d, 0, 65535).astype(np.uint16)


def asiair(path: str, imagetyp: str, when: datetime, pic: np.ndarray, exptime: float, ra=None, dec=None,
           focus=6332, rotator=30.2, obj: str = "", site: bool = False, extra: dict | None = None) -> str:
    """One frame as the ASIAIR writes it (unsigned 16-bit: BZERO 32768). Flat mode writes no OBJECT and no site."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    h = fits.Header()
    h["IMAGETYP"] = imagetyp
    h["EXPOSURE"] = exptime
    h["EXPTIME"] = exptime
    h["GAIN"] = 100
    h["SET-TEMP"] = -10
    h["OFFSET"] = 50
    h["XBINNING"] = 1
    if ra is not None:
        h["RA"] = ra
        h["DEC"] = dec
    h["DATE-OBS"] = when.strftime("%Y-%m-%dT%H:%M:%S.%f")
    h["FILTER"] = "CV"
    h["FOCUSPOS"] = focus
    h["ROTATOR"] = rotator
    if obj:
        h["OBJECT"] = obj
    if site:
        h["SITELONG"] = -81.94
        h["SITELAT"] = 35.3
    for k, v in (extra or {}).items():
        h[k] = v
    hdu = fits.PrimaryHDU(pic.astype(np.int32) - 32768, h)
    hdu.header["BZERO"] = 32768
    hdu.header["BSCALE"] = 1
    hdu.data = (pic.astype(np.int32) - 32768).astype(np.int16)
    hdu.writeto(path, overwrite=True)
    return path


def night_15dec(root: str, n_hd: int = 30, hd_minutes: float = 96.0, with_s033: bool = True,
                checksum: bool = False) -> dict:
    """The camera stick after 15-16 Dec 2026 (times UTC; EST = UTC-5)."""
    start = datetime(2026, 12, 16, 1, 27, 21)
    hd = []
    for i in range(n_hd):
        f = i / max(1, n_hd - 1)
        t = start + timedelta(minutes=hd_minutes * f)
        name = f"Flat_750.0ms_Bin1_CV_{(t - timedelta(hours=5)).strftime('%Y%m%d-%H%M%S')}_30.2deg_{i + 1:04d}.fit"
        hd.append(asiair(os.path.join(root, "Autorun", "Flat", name), "Flat", t, picture("sky", i), 0.75,
                         ra=348.5166 + 0.71 * f, dec=57.2494 - 0.34 * f,
                         extra={"CHECKSUM": "abc"} if checksum and i == 0 else None))
    real = []
    for exp, focus, t0, tag in ((0.0583, 6332, datetime(2026, 12, 16, 12, 41, 7), "58.3ms"),
                                (0.0667, 6207, datetime(2026, 12, 16, 12, 38, 24), "66.7ms")):
        for i in range(5):
            t = t0 + timedelta(seconds=3 * i)
            name = f"Flat_{tag}_Bin1_CV_{(t - timedelta(hours=5)).strftime('%Y%m%d-%H%M%S')}_31.5deg_{i + 1:04d}.fit"
            real.append(asiair(os.path.join(root, "Autorun", "Flat", name), "Flat", t, picture("flat", 50 + i), exp,
                               ra=103.4, dec=89.0, focus=focus, rotator=31.5))
    s033 = []
    if with_s033:
        for i in range(5):
            t = datetime(2026, 12, 16, 3, 16) + timedelta(minutes=30 * i)
            s033.append(asiair(os.path.join(root, "Plan", "Light", "S033", f"Light_S033_180.0s_{i + 1:04d}.fit"),
                               "Light", t, picture("sky", 100 + i), 180.0, ra=42.5, dec=51.0, focus=6207,
                               obj="S033", site=True))
    return {"hd": hd, "real": real, "s033": s033}


def library(root: str) -> None:
    """Variables\\HD219134 with an older night (a solved light: CRVAL, J2000), and Variables\\S033."""
    from datetime import datetime as dt
    p = os.path.join(root, "Variables", "HD219134", "14Dec26", "Lights", "Light_HD219134_0.75s_0001.fit")
    asiair(p, "Light", dt(2026, 12, 15, 1, 0), picture("sky", 7), 0.75, obj="HD219134", site=True,
           extra={"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRVAL1": HD_RA, "CRVAL2": HD_DEC})
    p = os.path.join(root, "Variables", "S033", "14Dec26", "Lights", "Light_S033_180.0s_0001.fit")
    asiair(p, "Light", dt(2026, 12, 15, 3, 0), picture("sky", 8), 180.0, ra=42.5, dec=51.0, obj="S033", site=True)
    for w in ("Exoplanet", "Discovery"):
        os.makedirs(os.path.join(root, w), exist_ok=True)
