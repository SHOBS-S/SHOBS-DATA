"""SHOBS-DATA 1.2.0 nit build (John, 11 and 12 Dec 2026): the seven nits from the 11 Dec 15:19 and 12 Dec 12:11
handoff entries."""
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

import fitsinfo
import ingest
import qc
from tests import synth

no_vsx = lambda _name: False
T0 = datetime(2026, 12, 12, 2, 0, 0)
S033 = (42.0508, 50.8819)                      # 2MASS J02481220+5052548
FULL = "2MASS J02481220+5052548"
CUT = "2MASS J02481220+5052"


def _lights(src, name, where, n, start, seed=500, exptime=180, sub=None):
    return [synth.frame(os.path.join(src, sub or name, f"{name}_{seed + i}.fit"), "light",
                        start + timedelta(minutes=i), name, where[0], where[1], exptime=exptime, seed=seed + i)
            for i in range(n)]


def _group(plan, label):
    return next(g for g in plan.groups if g.kind == "target" and g.label == label)


# ---- nit 4: a name the camera cut short ------------------------------------------------------------------------------
def _lib_with_s033(lib, where=S033):
    synth.frame(os.path.join(lib, "Variables", FULL, "8Dec26", "Lights", "a.fit"), "light",
                datetime(2026, 12, 9, 2), FULL, where[0], where[1], exptime=180)


def test_cut_name_goes_to_the_promoted_variable_with_object_fixed(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    # the library's place is ~0.5° off (its first light is from an old field framing): too far for the 0.3° match
    _lib_with_s033(lib, where=(S033[0] + 0.7, S033[1]))
    tonight = _lights(src, CUT, S033, 5, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len(plan.fixes) == 1
    fx = plan.fixes[0]
    assert fx.kind == "cut" and fx.shot_as == CUT and fx.filed_as == FULL and fx.new_obj == FULL and fx.on
    g = _group(plan, FULL)
    assert {f.path for f in g.frames} == set(tonight)
    assert g.existing is not None and g.existing.work == "Variables"
    assert not any(x.kind == "target" and x.label == CUT for x in plan.groups)
    assert any("cut the name short" in c[1] for c in g.all_checks())
    res = ingest.run(plan, replace=set())
    assert not res.failed
    copy = os.path.join(g.folder, "Lights", os.path.basename(tonight[0]))
    h = fitsinfo.read_header(copy)
    assert h["OBJECT"] == FULL and h["ORIGOBJ"] == CUT
    assert fitsinfo.read_header(tonight[0])["OBJECT"] == CUT          # the original is never changed
    log = open(os.path.join(g.folder, "ingest_log.txt"), encoding="utf-8").read()
    assert "the camera cut the name short" in log


def test_cut_name_untick_keeps_it_as_shot(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_with_s033(lib, where=(S033[0] + 0.7, S033[1]))
    tonight = _lights(src, CUT, S033, 4, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(tonight))
    assert len(plan.fixes) == 1 and not plan.fixes[0].on
    assert {f.path for f in _group(plan, CUT).frames} == set(tonight)


def test_cut_name_far_away_is_not_moved(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_with_s033(lib)
    _lights(src, CUT, (S033[0] + 20, S033[1]), 4, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    assert _group(plan, CUT)


def test_cut_name_with_two_possible_names_is_left_alone(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_with_s033(lib)
    synth.frame(os.path.join(lib, "Discovery", "2MASS J02481220+5052999", "1Dec26", "Lights", "b.fit"), "light",
                datetime(2026, 12, 2, 2), "2MASS J02481220+5052999", S033[0], S033[1], exptime=180)
    _lights(src, CUT, S033, 4, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not any(fx.kind == "cut" for fx in plan.fixes)


def test_short_names_are_never_taken_for_cut_names(tmp_path):
    """'HD 2' is the start of 'HD 219134' but far too short to be a cut name."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    _lights(src, "HD 2", (348.47, 57.23), 4, T0, exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not any(fx.kind == "cut" for fx in plan.fixes)


def test_cut_name_joins_the_whole_name_shot_the_same_night(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    whole = _lights(src, FULL, S033, 3, T0, seed=10)
    cut = _lights(src, CUT, S033, 3, T0 + timedelta(hours=1), seed=20)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in _group(plan, FULL).frames} == set(whole + cut)


def test_the_whole_name_itself_is_not_a_cut(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_with_s033(lib)
    _lights(src, FULL, S033, 3, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


# ---- nit 1: QC with a name SIMBAD does not know, filed under one it does ------------------------------------------
def _night(tmp_path, n=12, obj="AALMi", **kw):
    from tests.test_m5 import night                  # the M5 night maker (stars, a plate solution, the target)
    _folder, paths = night(tmp_path, n=n, **kw)
    return paths


def test_qc_falls_back_to_the_folder_name(tmp_path):
    paths = _night(tmp_path)
    asked = []

    def simbad(name):
        asked.append(name)
        if name == "AA LMi":
            return (*qc.coords_from_name(FULL), 0.0, 0.0)
        return qc.NOT_KNOWN
    r = qc.check(paths, "AALMi", {}, ask=simbad, also="AA LMi")
    tgt = dict(r["checks"])["Target on the frame"]
    assert not tgt.startswith("Not judged") and r["target"] == "AA LMi", tgt
    assert asked == ["AALMi", "AA LMi"]


def test_qc_without_a_folder_name_still_says_why(tmp_path):
    paths = _night(tmp_path)
    r = qc.check(paths, "AALMi", {}, ask=lambda _n: qc.NOT_KNOWN)
    assert "SIMBAD does not know AALMi" in dict(r["checks"])["Target on the frame"]


# ---- nit 3: local time labeled -----------------------------------------------------------------------------------
def test_local_zone_words():
    assert qc.local_zone(None).startswith("UTC")
    assert "−" in qc.local_zone(datetime(2026, 12, 12, 2, tzinfo=timezone.utc)) or \
        qc.local_zone(datetime(2026, 12, 12, 2, tzinfo=timezone.utc)).startswith("UTC")


def test_frames_row_and_result_say_local_time(tmp_path):
    paths = _night(tmp_path)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=lambda _n: qc.NO_ANSWER)
    assert "local time (UTC" in dict(r["checks"])["Frames"]
    assert r["local_time"].startswith("UTC")


# ---- nits 2 and 6: the star size range ----------------------------------------------------------------------------
def test_star_size_says_which_range(tmp_path):
    paths = _night(tmp_path)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=lambda _n: qc.NO_ANSWER)
    words = dict(r["checks"])["Star size"]
    assert "on 90 % of frames" in words
    assert r["hfr_unit"] in ("arcsec", "px")


def test_hfr_unit_from_old_results():
    import data_app
    assert data_app.hfr_unit({"hfr_unit": "arcsec"}) == "″"
    assert data_app.hfr_unit({"checks": [["Star size", "HFR 2.2–2.9″, steady"]]}) == "″"
    assert data_app.hfr_unit({"checks": [["Star size", "HFR 2.2–2.9 px, steady"]]}) == "px"
    assert data_app.hfr_unit({}) == ""


def test_hfr_fwhm_words():
    import data_app
    assert "FWHM" in data_app.HFR_FWHM_WORDS and "2 × HFR" in data_app.HFR_FWHM_WORDS


# ---- nit 5: the few frames on one side of a flip ------------------------------------------------------------------
def test_short_side_of_a_flip_is_said_as_such():
    frames = [{"rotation": 0.0, "pix_flip": False} for _ in range(3)] + \
             [{"rotation": 180.0, "pix_flip": False} for _ in range(20)]
    why = ["few in filter"] * 3 + [""] * 20
    assert qc._short_side_is_flip(frames, why)
    frames2 = [{"rotation": 0.0, "pix_flip": False} for _ in range(23)]
    assert not qc._short_side_is_flip(frames2, why)


def test_flip_note_on_a_one_filter_night(tmp_path):
    paths = _night(tmp_path, n=30, flip_at=3)
    r = qc.check(paths, FULL, {}, ask=lambda _n: qc.NO_ANSWER)
    notes = " ".join(r["notes"])
    assert "3 frames shot on one side of the meridian flip" in notes and "in a filter" not in notes, notes
