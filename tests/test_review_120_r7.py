"""SHOBS-DATA 1.2.0, Fable review round 7 (D120R7-1 to D120R7-6)."""
import os
from datetime import timedelta

from astropy.io import fits

import ingest
from tests import synth
from tests.test_review_120 import (CUT, FULL, STAR, _lib_light, _lights, _scanned, _t0, app, no_vsx)  # noqa: F401

V = "V0457 Lac"


def _flats(src, n=3, when=None, name="flat"):
    for i in range(n):
        synth.frame(os.path.join(src, "Flat", f"{name}_{i}.fit"), "flat",
                    (when or _t0() + timedelta(hours=3)) + timedelta(minutes=i), "", exptime=1, seed=50 + i,
                    rotator=30.0)


def _two_rows_one_folder(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lights(src, V, STAR, 5, _t0(), seed=100)
    _lights(src, "", STAR, 4, _t0() + timedelta(minutes=30), seed=300, sub="noname")
    return src, lib


def test_r7_1_two_rows_of_one_folder_both_have_the_flats(tmp_path):
    src, lib = _two_rows_one_folder(tmp_path)
    _flats(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    rows = [g for g in plan.groups if g.kind == "target"]
    assert len(rows) == 2 and len({g.folder for g in rows}) == 1
    assert all(len(g.flats) == 3 for g in rows)
    assert not any("No flats" in c[1] for g in rows for c in g.all_checks())
    assert not any(g.note.startswith("Flats shared") for g in rows)
    assert plan.files == plan.unique_files == 12


def test_r7_2_a_row_moved_to_another_work_keeps_its_flats(tmp_path):
    src, lib = _two_rows_one_folder(tmp_path)
    _flats(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    other = [g for g in plan.groups if g.kind == "target" and g.label != V][0]
    plan.set_work(other, "Discovery")
    assert plan.files == 15
    res = ingest.run(plan, replace=set())
    assert not res.failed
    assert len(os.listdir(os.path.join(other.folder, "Flats"))) == 3


def test_r7_3_next_day_flats_without_focus_stay_apart(tmp_path):
    src, lib = _two_rows_one_folder(tmp_path)
    _flats(src)
    _flats(src, when=_t0() + timedelta(days=1, hours=14), name="nextday")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    rows = [g for g in plan.groups if g.kind == "target"]
    assert all(len(g.flats) == 3 for g in rows)
    assert any(g.kind == "flats" for g in plan.groups)


def _carry(src, cs_cut=False):
    _lights(src, "WASP-12", (100.0, 20.0), 5, _t0(), seed=100)
    car = _lights(src, "WASP-12", STAR, 3, _t0() + timedelta(minutes=10), seed=200, sub="c")
    four = _lights(src, CUT, STAR, 4, _t0() + timedelta(minutes=20))
    if cs_cut:
        for p in four:
            with fits.open(p, mode="update", checksum=True) as h:
                h[0].header["OBSERVER"] = "x"
    return car, four


def test_r7_4_carried_lights_of_a_checksum_run(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    _carry(src, cs_cut=True)
    assert ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set()).copied == 12
    res = ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set())
    assert not res.failed and res.already == 12


def test_r7_5_carried_lights_say_the_object_written(app, tmp_path):
    import data_app
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    car, four = _carry(src)
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    ip = _scanned(app, src, lib)
    d = data_app.NameFixDialog(app, ip.plan, lambda _k: None)
    try:
        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        texts = [w.cget("text") for w in walk(d.win) if w.winfo_class() == "TLabel"]
        assert f"{FULL}\n(OBJECT {CUT}, as in the library)" in texts
    finally:
        d.win.destroy()


def test_r7_6_fix_on_then_unticked(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    car, four = _carry(src)
    assert ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set()).copied == 12
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four))
    lib_fx = [x for x in plan.fixes if x.lib_fixed]
    assert lib_fx and all(x.on and x.library for x in lib_fx) and plan.kept_fixed == 4
    assert any("under the whole name (an earlier ingest with the fix on), so the fix stays on" in n for n in plan.notes)
    assert not any(n.startswith("4 lights with a name the camera cut short are filed under the whole name")
                   for n in plan.notes)
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.already == 12
