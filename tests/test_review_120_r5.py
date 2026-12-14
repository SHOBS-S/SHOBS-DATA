"""SHOBS-DATA 1.2.0, Fable review round 5 (D120R5-1 to D120R5-5)."""
import os
import shutil
from datetime import timedelta

import pytest

import ingest
from tests import synth
from tests.test_review_120 import (CUT, FULL, STAR, _lib_light, _lights, _scanned, _t0, app, no_vsx)  # noqa: F401


@pytest.mark.parametrize("night", ["8Dec26", "10Dec26"])
def test_r5_1_unticked_night_scanned_again_whatever_sorts_first(tmp_path, night):
    """D120R3-4's case with the library's earlier night sorting after (8Dec26) or before (10Dec26) tonight's."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night=night)
    four = _lights(src, CUT, STAR, 4, _t0())
    assert ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set()).copied == 4
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.kept_as_shot == 4 and all(x.library and not x.on for x in plan.fixes)
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.already == 4 and res.copied == 0


@pytest.mark.parametrize("where", [STAR, (STAR[0], STAR[1] + 0.5), (None, None)])
def test_r5_1_a_merged_night_scanned_again(tmp_path, where):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="10Dec26")
    four = _lights(src, CUT, where, 4, _t0())
    night = os.path.join(lib, "Discovery", CUT, "11Dec26", "Lights")
    os.makedirs(night)
    for p in four:
        shutil.copy(p, night)
    for c, w in ingest.scan(src, lib, ask_vsx=no_vsx).cut_leftovers:
        ingest.merge_folder(c, w)
    res = ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set())
    assert not res.failed and res.copied == 0
    assert not os.path.exists(os.path.join(lib, "Discovery", CUT))


def test_r5_2_lights_carried_onto_a_kept_run(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    _lights(src, "WASP-12", (100.0, 20.0), 5, _t0(), seed=100)
    _lights(src, "WASP-12", STAR, 3, _t0() + timedelta(minutes=10), seed=200, sub="c")
    four = _lights(src, CUT, STAR, 4, _t0() + timedelta(minutes=20))
    assert ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set()).copied == 12
    res = ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set())
    assert not res.failed and res.already == 12


def test_r5_3_a_file_where_a_night_folder_goes_has_its_own_note(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="9Dec26")
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="10Dec26")
    with open(os.path.join(lib, "Variables", FULL, "10Dec26"), "w") as fh:
        fh.write("stray")
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan.cut_stuck and not plan.cut_leftovers
    assert any("cannot be merged whole" in n and "(10Dec26)" in n and "Move or rename that file" in n
               for n in plan.notes)
    assert not any("holds only files that are already" in n for n in plan.notes)
    assert os.path.isdir(os.path.join(lib, "Discovery", CUT, "10Dec26"))


def test_r5_4_the_library_row_reads_grayed(app, tmp_path):
    import data_app
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _lights(src, CUT, STAR, 4, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    _lights(src, CUT, STAR, 2, _t0() + timedelta(minutes=30), seed=900)
    ip = _scanned(app, src, lib)
    d = data_app.NameFixDialog(app, ip.plan, lambda _k: None)
    try:
        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        labels = [w for w in walk(d.win) if w.winfo_class() == "TLabel"]
        gray = [w for w in labels if w.cget("style") == "Hint.TLabel" and "already in the library" in
                w.cget("text")]
        live = [w for w in labels if w.cget("style") == "Card.TLabel" and w.cget("text") == FULL]
        assert gray and live
    finally:
        d.win.destroy()


def test_r5_5_flats_counted_once_and_vsx_asked_once(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _lights(src, CUT, STAR, 4, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    _lights(src, CUT, STAR, 2, _t0() + timedelta(minutes=30), seed=900)
    _lights(src, "Zed New Star", (150.0, 20.0), 3, _t0(), seed=800)
    for i in range(3):
        synth.frame(os.path.join(src, "Flat", f"flat_{i}.fit"), "flat", _t0() + timedelta(hours=3, minutes=i), "",
                    exptime=1, seed=50 + i)
    asked = []
    plan = ingest.scan(src, lib, ask_vsx=lambda n: asked.append(n))
    assert asked == ["Zed New Star"]
    star = [g for g in plan.groups if g.kind == "target" and g.label in (FULL, CUT)]
    assert len(star) == 1 and len(star[0].frames) == 6 and len(star[0].flats) == 3   # one row, flats once
    assert not ingest.run(plan, replace=set()).failed


def test_r5_5_unticking_the_live_part_keeps_the_library_row(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _lights(src, CUT, STAR, 4, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    two = _lights(src, CUT, STAR, 2, _t0() + timedelta(minutes=30), seed=900)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(two))
    got = sorted((len(x.paths), x.on, x.library) for x in plan.fixes)
    assert got == [(2, False, False), (4, False, True)] and plan.kept_as_shot == 4
    assert not ingest.run(plan, replace=set()).failed
