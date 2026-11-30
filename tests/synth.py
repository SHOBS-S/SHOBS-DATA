"""Synthetic ASIAIR-style frames and libraries for the tests and the self-test (small 64×48 frames)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import numpy as np
from astropy.io import fits

SITE_LONG = -81.94


def frame(path: str, kind: str, when: datetime, obj: str = "", ra=None, dec=None, exptime=120.0, gain=100,
          temp=-10, rotator=30.0, shape=(48, 64), seed=0, extra: dict | None = None) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rng = np.random.default_rng(seed)
    data = (1000 + rng.integers(0, 50, size=shape)).astype(np.int16)
    h = fits.Header()
    h["IMAGETYP"] = {"light": "Light", "flat": "Flat", "dark": "Dark", "bias": "Bias", "darkflat": "Dark Flat"}[kind]
    h["EXPTIME"] = exptime
    h["GAIN"] = gain
    h["SET-TEMP"] = temp
    h["XBINNING"] = 1
    h["DATE-OBS"] = when.strftime("%Y-%m-%dT%H:%M:%S.%f")
    h["SITELONG"] = SITE_LONG
    h["SITELAT"] = 35.3
    h["ROTATOR"] = rotator
    h["FILTER"] = "CV"
    if obj:
        h["OBJECT"] = obj
    if ra is not None:
        h["RA"] = ra
        h["DEC"] = dec
    for k, v in (extra or {}).items():
        if k == "HISTORY":
            h.add_history(v)
        else:
            h[k] = v
    fits.PrimaryHDU(data, h).writeto(path, overwrite=True)
    return path


def ssd(root: str, start=datetime(2026, 11, 30, 1, 0, 0)) -> dict:
    """An ASIAIR SSD after the night of 29 Nov 2026 (local): HD 219134 b and TOI-2046 b lights, flats at the camera
    angle, 120 s darks and bias, and a Preview frame. Returns counts."""
    n = 0
    for i in range(6):
        t = start + timedelta(seconds=40 * i)
        frame(os.path.join(root, "Autorun", "Light", "HD 219134 b", f"Light_HD 219134 b_0.75s_{i:04d}.fit"),
              "light", t, "HD 219134 b", 348.47, 57.23, exptime=0.75, seed=i)
        n += 1
    for i in range(4):
        t = start - timedelta(hours=3) + timedelta(seconds=60 * i)
        frame(os.path.join(root, "Autorun", "Light", "TOI-2046 b", f"Light_TOI-2046 b_60s_{i:04d}.fit"),
              "light", t, "TOI-2046 b", 21.07, 74.12, exptime=60, seed=10 + i)
    for i in range(3):
        frame(os.path.join(root, "Autorun", "Flat", f"Flat_1.0ms_{i:04d}.fit"), "flat",
              start + timedelta(hours=4, seconds=5 * i), exptime=0.001, seed=20 + i)
    for i in range(3):
        frame(os.path.join(root, "Autorun", "Dark", f"Dark_120.0s_{i:04d}.fit"), "dark",
              start + timedelta(hours=5, minutes=3 * i), exptime=120, seed=30 + i)
    for i in range(2):
        frame(os.path.join(root, "Autorun", "Bias", f"Bias_0.1ms_{i:04d}.fit"), "bias",
              start + timedelta(hours=6, seconds=3 * i), exptime=0.0001, seed=40 + i)
    frame(os.path.join(root, "Preview", "Preview_0001.fit"), "light", start, "HD 219134 b", 348.47, 57.23)
    with open(os.path.join(root, "Autorun", "Light", "HD 219134 b", "thumb.jpg"), "wb") as fh:
        fh.write(b"\xff\xd8not a fits")
    return {"lights_hd": 6, "lights_toi": 4, "flats": 3, "darks": 3, "bias": 2}


def library(root: str) -> None:
    """A library like John's W:\\ : Variables\\HD219134 with an older night, Exoplanet\\TOI-2046b, Darks\\120 Sec with an
    older set and SHOBS-P masters, Bias with an older set."""
    old = datetime(2026, 10, 6, 15, 0, 0)
    frame(os.path.join(root, "Variables", "HD219134", "15Nov26", "Lights", "Light_old_0001.fit"), "light", old,
          "HD 219134 b", 348.47, 57.23, exptime=0.75)
    frame(os.path.join(root, "Exoplanet", "TOI-2046b", "14-15Oct26", "Lights", "Light_old_0001.fit"), "light", old,
          "TOI-2046b", 21.07, 74.12, exptime=60)
    for i in range(2):
        frame(os.path.join(root, "Darks", "120 Sec", f"Dark_old_{i:04d}.fit"), "dark", old, exptime=120, seed=90 + i)
    os.makedirs(os.path.join(root, "Darks", "120 Sec", "SHOBS-P masters"), exist_ok=True)
    with open(os.path.join(root, "Darks", "120 Sec", "SHOBS-P masters", "master_dark.fits"), "wb") as fh:
        fh.write(b"old master")
    frame(os.path.join(root, "Bias", "Bias_old_0001.fit"), "bias", old, exptime=0.0001)
    os.makedirs(os.path.join(root, "Discovery"), exist_ok=True)
