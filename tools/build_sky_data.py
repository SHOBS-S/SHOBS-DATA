"""Build the Sky map's star and chart files from their sources (1.3.0). Run once by the developer, never by the app.

Sources (both with clear licenses; credited on the Credits and sources page):
  * AT-HYG v4.0 (Augmented Tycho-HYG, David Nash / astronexus, CC BY-SA 4.0): data/athyg_40.csv.gz from
    https://codeberg.org/astronexus/athyg. Tycho-2 + Hipparcos positions (J2000), V or VT magnitudes.
  * d3-celestial constellation lines and names (Olaf Frohn, BSD-3-Clause; IAU figures):
    data/constellations.lines.json and data/constellations.json from https://github.com/ofrohn/d3-celestial.

Writes into skydata/:
  sky_stars.bin.gz    every star to mag 8.0 (the bundled bright set)
  sky_lines.json      constellation stick figures and name positions (RA, Dec in degrees)
  sky_milkyway.bin.gz the Milky Way's glow: a 0.5 deg grid of faint-star density, made here from AT-HYG (our own map)
and, outside the repository (the once-per-PC download, published as a release asset):
  sky_deep.bin        stars fainter than 8.0 to mag 11.5, in 2 x 2 deg cells with an index (skymap.DEEP_*)

Usage: python tools/build_sky_data.py athyg_40.csv.gz d3-celestial-data-folder out-folder-for-deep
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import skymap  # noqa: E402  (the formats live there, so writer and reader cannot drift apart)

BRIGHT_LIMIT = 8.0
DEEP_LIMIT = 11.5


def read_athyg(path: str):
    ra, dec, mag = [], [], []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        i_ra, i_dec, i_mag, i_proper = head.index("ra"), head.index("dec"), head.index("mag"), head.index("proper")
        for row in rd:
            if row[i_proper] == "Sol":
                continue
            try:
                m = float(row[i_mag])
                r = float(row[i_ra]) * 15.0
                d = float(row[i_dec])
            except ValueError:
                continue
            if m > DEEP_LIMIT + 1.0:
                continue
            ra.append(r % 360.0)
            dec.append(d)
            mag.append(m)
    return np.array(ra), np.array(dec), np.array(mag)


def milky_way(ra, dec, mag) -> np.ndarray:
    """Faint-star density (9 < m <= 11.5) per unit solid angle on the 0.5 deg grid, smoothed, log-scaled to 0..255.
    Tycho is near-complete to these magnitudes all over the sky, so its density traces the Milky Way's band."""
    from scipy.ndimage import gaussian_filter
    sel = (mag > 9.0) & (mag <= DEEP_LIMIT)
    w, h = skymap.MW_W, skymap.MW_H
    ix = np.clip((ra[sel] / 360.0 * w).astype(int), 0, w - 1)
    iy = np.clip(((90.0 - dec[sel]) / 180.0 * h).astype(int), 0, h - 1)
    counts = np.zeros((h, w))
    np.add.at(counts, (iy, ix), 1.0)
    # per unit area: a row's cells shrink by cos(dec)
    decs = 90.0 - (np.arange(h) + 0.5) * 180.0 / h
    area = np.cos(np.radians(decs))[:, None].clip(0.02)
    dens = counts / area
    # smooth on the sphere, roughly: along RA wrap the grid, widen the kernel near the poles
    big = np.concatenate([dens[:, -60:], dens, dens[:, :60]], axis=1)
    big = gaussian_filter(big, sigma=(4.0, 4.0))
    dens = big[:, 60:-60]
    for r in range(h):                                   # extra RA smoothing where cells are narrow
        c = max(np.cos(np.radians(decs[r])), 0.05)
        if c < 0.6:
            k = int(round(4.0 / c))
            row = np.concatenate([dens[r, -k:], dens[r], dens[r, :k]])
            ker = np.ones(2 * k + 1) / (2 * k + 1)
            dens[r] = np.convolve(row, ker, mode="same")[k:-k]
    lo, hi = np.percentile(dens, 50), np.percentile(dens, 99.7)
    v = np.log(np.clip(dens, lo, hi) / lo) / np.log(hi / lo)
    return np.clip(v * 255.0, 0, 255).astype(np.uint8)


def lines_json(d3: str) -> dict:
    with open(os.path.join(d3, "constellations.lines.json"), encoding="utf-8") as fh:
        lines = json.load(fh)
    with open(os.path.join(d3, "constellations.json"), encoding="utf-8") as fh:
        names = json.load(fh)
    out_lines = []
    for f in lines["features"]:
        for seg in f["geometry"]["coordinates"]:
            out_lines.append([[round(p[0] % 360.0, 3), round(p[1], 3)] for p in seg])
    out_names = []
    for f in names["features"]:
        p = f["geometry"]["coordinates"]
        out_names.append([f["properties"]["name"], round(p[0] % 360.0, 2), round(p[1], 2)])
    return {"source": "d3-celestial (Olaf Frohn, BSD-3-Clause), IAU constellation figures", "lines": out_lines,
            "names": out_names}


def main(athyg: str, d3: str, deep_out: str) -> None:
    ra, dec, mag = read_athyg(athyg)
    print(f"read {len(ra)} stars to mag {DEEP_LIMIT + 1.0}")
    out = os.path.join(os.path.dirname(HERE), "skydata")
    os.makedirs(out, exist_ok=True)
    b = mag <= BRIGHT_LIMIT
    order = np.argsort(mag[b])                           # brightest first: a drawing can stop early
    data = skymap.pack_stars(ra[b][order], dec[b][order], mag[b][order])
    with gzip.GzipFile(os.path.join(out, skymap.BRIGHT_FILE), "wb", mtime=0) as fh:
        fh.write(data)
    print(f"bright: {b.sum()} stars")
    with open(os.path.join(out, skymap.LINES_FILE), "w", encoding="utf-8") as fh:
        json.dump(lines_json(d3), fh, separators=(",", ":"))
    mw = milky_way(ra, dec, mag)
    with gzip.GzipFile(os.path.join(out, skymap.MW_FILE), "wb", mtime=0) as fh:
        fh.write(mw.tobytes())
    d = (mag > BRIGHT_LIMIT) & (mag <= DEEP_LIMIT)
    deep = skymap.pack_deep(ra[d], dec[d], mag[d])
    os.makedirs(deep_out, exist_ok=True)
    p = os.path.join(deep_out, skymap.DEEP_FILE)
    with open(p, "wb") as fh:
        fh.write(deep)
    print(f"deep: {d.sum()} stars, {len(deep) / 1e6:.1f} MB, sha256 {hashlib.sha256(deep).hexdigest()}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
