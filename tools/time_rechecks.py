"""Time the two re-checks SHOBS-DATA makes before deleting originals (SHOBS-DATA issue #5, "measure first").

Reads every FITS file in up to two folders the way delete_originals does (SHA-256 of the whole file, 8 MB chunks) and
reports MB/s:  1) folder A alone,  2) folder B alone,  3) A and B at the same time (two threads).
Nothing is written, moved or deleted: files are only read.

  python time_rechecks.py "W:\\Variables\\HD219134\\12Dec26\\Lights" "D:\\Autorun\\Light\\HD219134"

Run 1 and 2 may be served from Windows' file cache if the files were read recently; the report says how long each
took, and a second run of the same folder shows the cached speed. Use folders of a few GB for a fair number.
"""
from __future__ import annotations

import hashlib
import os
import sys
import threading
import time

CHUNK = 8 * 1024 * 1024
FITS = (".fit", ".fits", ".fts", ".fit.gz", ".fits.gz", ".fts.gz")     # 1.2.0 (Fable D120-18): .FITS.gz too


def files_in(folder: str, most: int = 400) -> list[str]:
    out = []
    for root, _dirs, names in os.walk(folder):
        out += [os.path.join(root, n) for n in sorted(names) if n.lower().endswith(FITS)]
    return out[:most]


def read_all(paths: list[str]) -> tuple[int, float]:
    t0 = time.perf_counter()
    total = 0
    for p in paths:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            while True:
                b = fh.read(CHUNK)
                if not b:
                    break
                h.update(b)
                total += len(b)
    return total, time.perf_counter() - t0


def words(label: str, n: int, nbytes: int, secs: float) -> str:
    mb = nbytes / 1e6
    return (f"{label:28s} {n:4d} {'file ' if n == 1 else 'files'}  {mb:9,.0f} MB  {secs:7.1f} s  "
            f"{mb / max(secs, 1e-9):7.1f} MB/s")


def main(argv: list[str]) -> int:
    if not 2 <= len(argv) <= 3:
        print(__doc__)
        return 2
    a = files_in(argv[1])
    b = files_in(argv[2]) if len(argv) == 3 else []
    if not a:
        print(f"No FITS files in {argv[1]}")
        return 1
    # each folder is split in two halves, so no file is read twice (a second read would come from the cache).
    # Fable D120-18 / D120R2-9: a folder of one file cannot be split: it is read once, alone
    print(f"Reading only (nothing is changed). A = {argv[1]}"
          + (f"\n                                B = {argv[2]}" if b else ""))
    if len(a) < 2 or (b and len(b) < 2):
        print("A folder with 1 file cannot be split in two: each folder is read once, alone (give folders of a few "
              "GB for the side-by-side timing).")
        for label, fl in (("A alone", a), ("B alone", b)):
            if fl:
                n, s = read_all(fl)
                print(words(label, len(fl), n, s))
        return 0
    half = len(a) // 2
    a1, a2 = a[:half], a[half:]
    b1, b2 = b[:len(b) // 2], b[len(b) // 2:]
    n, s = read_all(a1)
    print(words("A alone (first half)", len(a1), n, s))
    if b:
        n, s = read_all(b1)
        print(words("B alone (first half)", len(b1), n, s))
        got = {}
        t0 = time.perf_counter()
        ta = threading.Thread(target=lambda: got.__setitem__("a", read_all(a2)))
        tb = threading.Thread(target=lambda: got.__setitem__("b", read_all(b2)))
        ta.start()
        tb.start()
        ta.join()
        tb.join()
        wall = time.perf_counter() - t0
        print(words("A at the same time as B", len(a2), got["a"][0], got["a"][1]))
        print(words("B at the same time as A", len(b2), got["b"][0], got["b"][1]))
        both = got["a"][0] + got["b"][0]
        print(words("A and B together (wall)", len(a2) + len(b2), both, wall))
    n, s = read_all(a1)
    print(words("A again (likely cached)", len(a1), n, s))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
