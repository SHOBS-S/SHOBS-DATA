"""Copies the master shobs_data_link.py (this repository, SHOBS-DATA) into SHOBS-P, SHOBS-FLUX and SHOBS-SCHED
checkouts, byte for byte, or only compares (--check). The same job tools/sync_shared.py does in SHOBS-FLUX for
shobs_profile.py and shobs_update.py (their master is FLUX); this file's master is SHOBS-DATA (John, 5 Dec 2026).

    python tools/sync_data_link.py PATH_TO_SHOBS-P PATH_TO_SHOBS-FLUX PATH_TO_SHOBS-SCHED     copy
    python tools/sync_data_link.py --check PATH ...                                           compare (exit 1 if not)

Change shobs_data_link.py here only, raise SHOBS_DATA_LINK_VERSION, run this, and commit the copy in each app with
its own next build. Each app's tests check the version (and the bytes) they were built against."""
from __future__ import annotations

import os
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = ("shobs_data_link.py",)


def same(a: str, b: str) -> bool:
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    dests = [a for a in argv if a != "--check"]
    if not dests:
        print(__doc__)
        return 2
    bad = 0
    for d in dests:
        if not os.path.isdir(d):
            print(f"  no folder {d}")
            bad += 1
            continue
        for name in SHARED:
            master, target = os.path.join(HERE, name), os.path.join(d, name)
            if same(master, target):
                print(f"  same      {target}")
            elif check_only:
                print(f"  DIFFERENT {target}")
                bad += 1
            else:
                shutil.copyfile(master, target)
                print(f"  copied    {target}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
