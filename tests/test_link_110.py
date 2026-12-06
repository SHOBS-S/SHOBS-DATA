"""shobs_data_link 1.1.0 (John 5 Dec 2026): night_lights() finds a target's night lights folder for SHOBS-SCHED's
mark window (and later SHOBS-P / FLUX). Its name and night-folder parsing must match SHOBS-DATA's own."""
import os
from datetime import date

import pytest

import ingest
import shobs_data_link as link


def test_version():
    assert link.SHOBS_DATA_LINK_VERSION == "1.1.0"


@pytest.mark.parametrize("name", ["29Nov26", "29-30Nov26", "17-18Oct 26", "30Nov-1Dec26", "30Dec26-1Jan27",
                                  "2026-11-29", "15Nov26 MOBS (Joanna)", "Series", "Output", "31Feb26", ""])
def test_night_parse_matches_data(name):
    assert link.night_from_folder(name) == ingest.night_from_folder(name)


@pytest.mark.parametrize("name", ["HD 219134 b", "HD219134", "TOI-2046 b", "2MASS J02481220+5052548", "BL Cam"])
def test_norm_matches_data(name):
    assert link.norm_name(name) == ingest.norm_name(name)


def test_constants_match_data():
    assert link.WORK_DIRS == tuple(ingest.WORK_DIRS)
    assert link.MON == tuple(ingest.MON)
    for style in ("start", "both", "iso"):        # every folder style DATA writes is read back to the same night
        d = date(2026, 11, 30)
        assert link.night_from_folder(ingest.night_name(d, style)) == d


def _night(lib, work, target, night, sub="Lights", fits=("a.fit",)):
    d = os.path.join(lib, work, target, night, sub) if sub else os.path.join(lib, work, target, night)
    os.makedirs(d, exist_ok=True)
    for f in fits:
        open(os.path.join(d, f), "wb").close()
    return d


def test_night_lights(tmp_path):
    lib = str(tmp_path / "lib")
    own = _night(lib, "Exoplanet", "HD 219134", "4Dec26")
    _night(lib, "Exoplanet", "HD 219134", "4Dec26 MOBS")
    _night(lib, "Exoplanet", "HD 219134", "3Dec26")
    os.makedirs(os.path.join(lib, "Exoplanet", "HD 219134", "4Dec26", "Output"))
    assert link.night_lights(["HD 219134 b"], date(2026, 12, 4), lib) == own
    assert link.night_lights("HD219134", "2026-12-04", lib) == own
    assert link.night_lights(["HD 219134"], date(2026, 12, 5), lib) == ""
    assert link.night_lights(["WASP-12 b"], date(2026, 12, 4), lib) == ""
    v = _night(lib, "Variables", "2MASS J02481220+5052548", "2-3Dec26")
    assert link.night_lights(["S033", "2MASS J02481220+5052548"], date(2026, 12, 2), lib) == v
    loose = _night(lib, "Discovery", "GSC 03308-00462", "2026-11-08", sub="")
    assert link.night_lights(["GSC 03308-00462"], date(2026, 11, 8), lib) == loose


def test_night_lights_no_library(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "nohome"))
    link.forget_library()
    try:
        assert link.night_lights(["HD 219134"], date(2026, 12, 4)) == ""
    finally:
        link.forget_library()
    assert link.night_lights(["x"], "not a date", str(tmp_path)) == ""
    assert link.night_lights([], date(2026, 12, 4), str(tmp_path)) == ""
