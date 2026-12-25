"""SHOBS-DATA settings, log and names.

Everything lives in the SHOBS data folder (~/.shobs, shared with SHOBS-P, SHOBS-SCHED and SHOBS-FLUX):
  data_settings.json     the library folder, the night-folder name style, the last source folder
  data.log               what DATA did, and any error with its traceback
  data_ingest_log.jsonl  one line per ingest (Ingest history… on the Ingest page)
  data_work_cache.json   the Work guess per target name (Exoplanet / Variables / Discovery), from the lookups
Tests point the whole folder elsewhere with the SHOBS_DATA_HOME environment variable.

The library setting ("library") is meant to be read by SHOBS-P and SHOBS-FLUX later (M6), so their folder pickers open
in the right place; a convenience only: every app still works stand-alone."""
from __future__ import annotations

import json
import math
import os
import tempfile
import time

APP_NAME = "SHOBS-DATA"
APP_TITLE = "Shiloh Hill Observatory – Data Ingest and Library (SHOBS-DATA)"
APP_VERSION = "1.4.2"          # 1.4.2: LCO frames (#15), field drift (#12), which camera (#13), shapes under cloud (#14); 1.4.1: 1.4.1: #8 (no re-read at deleting the originals; the copy's check is the only one; the copy line counts copies of originals) and #10 (Quality check says Reading the library… / no nights / the read failed); 1.4.0: lights the camera saved as flats filed as lights (#7), flat sets split by exposure, Name fixes… is Fixes…; 1.3.0: the Sky map (page 4: every night's footprint from its headers on a whole-sky chart); 1.2.0: nit build (QC names, local time, star size range, cut ASIAIR names) + #5 (background delete, side-by-side re-checks, timings), kit 1.0.5; 1.1.0: four-app Fable review fixes, kit 1.0.4, Quality check Group by; 1.0.1: Zenodo DOI in the citation; 1.0.0: first release (M6: SHOBS-P and FLUX read the library and the quality check); M5: quality check; M4: ledger; M3: catalogue; M2: fix (pointing, flats by focus, dark check);
                               # M1: verified ingest
WRITTEN_BY = f"{APP_NAME} {APP_VERSION}"
REPO = "SHOBS-S/SHOBS-DATA"

NIGHT_STYLES = ("start", "both", "iso")      # 29Nov26 / 29-30Nov26 / 2026-11-29
FLAT_FOCUS_DEFAULT = 250    # ≈ 1 mm of focus travel on John's EAF (13,000 steps / 50 mm). Conservative: dust on his
                            # camera window rides with the sensor, so focus barely changes its donuts (manual ch 7)
DEFAULTS = {"library": "", "night_style": "start", "last_source": "", "flat_focus_steps": FLAT_FOCUS_DEFAULT,
            "check_updates": True}   # 1.0.0: the new-version check (Credits and sources page)


def data_dir() -> str:
    d = os.environ.get("SHOBS_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".shobs")
    os.makedirs(d, exist_ok=True)
    return d


def write_json(path: str, obj) -> None:
    """Write JSON whole or not at all (a temp file beside it, then replace)."""
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def settings_path() -> str:
    return os.path.join(data_dir(), "data_settings.json")


def log_path() -> str:
    return os.path.join(data_dir(), "data.log")


def ingest_log_path() -> str:
    return os.path.join(data_dir(), "data_ingest_log.jsonl")


def work_cache_path() -> str:
    return os.path.join(data_dir(), "data_work_cache.json")


def load() -> dict:
    out = dict(DEFAULTS)
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        if isinstance(got, dict):
            out.update(got)
    except (OSError, ValueError):
        pass
    if out.get("night_style") not in NIGHT_STYLES:
        out["night_style"] = "start"
    out["flat_focus_steps"] = flat_focus_steps(out.get("flat_focus_steps"))
    out["site_utc_offset"] = utc_offset(out.get("site_utc_offset"))
    # 1.1.0 (Fable review DATA-12): the quality check's minimum usable frames went from 20 to 3. A 20 saved by an
    # earlier version is that old default, not a choice: it goes, once (a 20 typed after 1.1.0 is kept).
    if not out.get("qc_min_seen_110"):
        if out.get("qc_min_usable") in (20, 20.0, "20"):
            out.pop("qc_min_usable", None)
        out["qc_min_seen_110"] = True
    return out


def flat_focus_steps(v) -> int:
    """The flat focus window as a whole number of steps, 1-1,000,000 (anything else: the default)."""
    try:
        n = int(float(v))
    except (TypeError, ValueError, OverflowError):    # incl. "Infinity" / 1e999 in a hand-edited file
        return FLAT_FOCUS_DEFAULT
    return n if 1 <= n <= 1_000_000 else FLAT_FOCUS_DEFAULT


def utc_offset(v):
    """1.1.0 (DATA-10a): the site's UTC offset in hours, -12 to +14 in quarter hours; None (by longitude) for anything
    else, an empty box included."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        x = float(str(v).strip().replace("+", "", 1).replace("−", "-"))
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(x) or not -12 <= x <= 14 or abs(x * 4 - round(x * 4)) > 1e-9:
        return None
    return x


def save(s: dict) -> bool:
    try:
        write_json(settings_path(), s)
        return True
    except OSError:
        return False


def log(text: str) -> None:
    """One dated line (or block) in data.log; never raises."""
    try:
        with open(log_path(), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text.rstrip() + "\n")
    except OSError:
        pass
