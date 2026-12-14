"""SHOBS-DATA 1.2.0, Fable review rounds 9 and 10 (D120R9-1 to D120R9-5, D120R10-1)."""
import os
import shutil
from datetime import timedelta

import ingest
from tests import synth
from tests.test_review_120 import STAR, _lib_light, _lights, _scanned, _t0, app, no_vsx  # noqa: F401

V = "V0457 Lac"


def _run(plan):
    return ingest.run(plan, replace=set())


def _plain(src, sub, obj, n, start, seed):
    """Lights named Light_0000.fit … (two capture folders numbering from 0000)."""
    return [synth.frame(os.path.join(src, sub, f"Light_{i:04d}.fit"), "light", start + timedelta(minutes=i),
                        obj, STAR[0], STAR[1], exptime=180, seed=seed + i) for i in range(n)]


# -- D120R9-1: a frame already in the folder as "name (2).fit" keeps that name when the plain name is free

def test_r9_1_unticked_twin_then_gone_from_the_card(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _plain(src, "runA", V, 5, _t0(), 100)
    _plain(src, "runB", "", 4, _t0() + timedelta(minutes=30), 300)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    [g for g in plan.groups if g.kind == "target" and g.label != V][0].on = False
    plan.apply_ticks()
    assert _run(plan).copied == 5
    shutil.rmtree(os.path.join(src, "runB"))
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    lights = os.path.join(lib, "Variables", V, "11Dec26", "Lights")
    assert not res.failed and res.copied == 0 and res.already == 5
    assert len(os.listdir(lights)) == 5                     # never the same exposure under two names


def test_r9_1_one_row_two_flat_sets_first_one_gone(tmp_path):
    """The older form (1.1.0): within one row, two flat sets with the same file names."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    for i in range(5):
        synth.frame(os.path.join(src, "a", f"{V}_{100 + i}.fit"), "light", _t0() + timedelta(minutes=i), V,
                    STAR[0], STAR[1], exptime=180, seed=100 + i, extra={"FOCUSPOS": 1000})
    for d, foc, sd, mins in (("FX", 1000, 50, 0), ("FY", 1060, 80, 10)):
        for i in range(3):
            synth.frame(os.path.join(src, d, f"flat_{i}.fit"), "flat",
                        _t0() + timedelta(hours=3, minutes=i + mins), "", exptime=1, seed=sd + i,
                        extra={"FOCUSPOS": foc})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = [x for x in plan.groups if x.kind == "target"][0]
    sets = ingest.flat_sets(g.flats)
    assert len(sets) == 2
    first = [s for s in sets if any(os.path.dirname(f.path).endswith("FX") for f in s.frames)][0]
    g.flats_off = {first.key}
    plan.apply_ticks()
    _run(plan)
    shutil.rmtree(os.path.join(src, "FX"))
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    assert not res.failed and res.copied == 0
    assert len(os.listdir(os.path.join(lib, "Variables", V, "11Dec26", "Flats"))) == 3


# -- D120R9-2 and R9-3: the note for kept-on carried lights

def _carried(tmp_path, n):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lights(src, "WASP-12", (100.0, 20.0), 5, _t0(), seed=100)
    car = _lights(src, "WASP-12", STAR, n, _t0() + timedelta(minutes=10), seed=200, sub="c")
    _lights(src, V, STAR, 4, _t0() + timedelta(minutes=20))
    _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    return ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(car))


def test_r9_2_one_light_reads_it_was(tmp_path):
    plan = _carried(tmp_path, 1)
    assert any("1 light filed by its pointing is already in the library with the target it was shot at" in n
               for n in plan.notes)
    assert not any("it were" in n for n in plan.notes)


def test_r9_3_a_kept_on_row_is_not_offered_to_undo(tmp_path):
    plan = _carried(tmp_path, 3)
    assert any("3 lights filed by their pointing are already in the library" in n for n in plan.notes)
    assert not any("pointing at another are filed by where they point (Name fixes… to see or undo)" in n
                   for n in plan.notes)


# -- D120R9-4: Work changed and changed back: the row goes back to the library folder the scan found

def test_r9_4_work_there_and_back(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lights(src, V, STAR, 5, _t0(), seed=100)
    _lights(src, "", STAR, 4, _t0() + timedelta(minutes=30), seed=300, sub="noname")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = [x for x in plan.groups if x.kind == "target" and x.label != V][0]
    home = g.folder
    assert g.existing is not None and g.existing.name == V
    plan.set_work(g, "Discovery")
    assert g.existing is None and g.folder != home
    plan.set_work(g, "Variables")
    assert g.existing is not None and g.existing.name == V and g.folder == home
    assert g.work_why == "already in the library"


# -- D120R9-5: the "Flats shared…" note and "; shared" follow the row's own ticked set

def test_r9_5_shared_note_follows_the_rows_own_ticks(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lights(src, V, STAR, 5, _t0(), seed=100)
    _lights(src, "Other Star", (STAR[0] + 3, STAR[1]), 4, _t0() + timedelta(hours=1), seed=700, sub="o")
    for i in range(3):
        synth.frame(os.path.join(src, "Flat", f"flat_{i}.fit"), "flat", _t0() + timedelta(hours=3, minutes=i), "",
                    exptime=1, seed=50 + i, rotator=30.0)
    ip = _scanned(app, src, lib)
    app.update()
    shared = [n for n in ip.notes.get().splitlines() if "Flats shared" in n]
    assert len(shared) == 2
    sid = [i for i, (g, st) in ip.rows.items() if st is not None and g.label == V][0]
    ip.toggle([sid])
    app.update()
    assert not [n for n in ip.notes.get().splitlines() if "Flats shared" in n]
    assert "shared" not in ip.tree.set(sid, "checks")


# -- D120R10-1: three sets of one name in one folder, the middle one gone: the third keeps its "(3)"

def test_r10_1_three_same_named_flat_sets_middle_gone(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    for i in range(5):
        synth.frame(os.path.join(src, "a", f"{V}_{100 + i}.fit"), "light", _t0() + timedelta(minutes=i), V,
                    STAR[0], STAR[1], exptime=180, seed=100 + i, extra={"FOCUSPOS": 1000})
    for d, foc, sd, mins in (("FX", 1000, 50, 0), ("FY", 1030, 80, 10), ("FZ", 1060, 110, 20)):
        for i in range(3):
            synth.frame(os.path.join(src, d, f"flat_{i}.fit"), "flat",
                        _t0() + timedelta(hours=3, minutes=i + mins), "", exptime=1, seed=sd + i,
                        extra={"FOCUSPOS": foc})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = [x for x in plan.groups if x.kind == "target"][0]
    sets = ingest.flat_sets(g.flats)
    assert len(sets) == 3
    mid = [s for s in sets if any(os.path.dirname(f.path).endswith("FY") for f in s.frames)][0]
    g.flats_off = {mid.key}
    plan.apply_ticks()
    _run(plan)
    shutil.rmtree(os.path.join(src, "FY"))
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    assert not res.failed and res.copied == 0
    assert len(os.listdir(os.path.join(lib, "Variables", V, "11Dec26", "Flats"))) == 6
