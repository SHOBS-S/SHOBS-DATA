"""SHOBS-DATA 1.2.0, Fable review round 4 (D120R4-1 to D120R4-6)."""
import os
from datetime import timedelta

import ingest
from tests.test_review_120 import (CUT, FULL, STAR, _lib_light, _lights, _scanned, _t0, app, no_vsx)  # noqa: F401


def _mk(p, data=b"x"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(data)


def test_r4_1_a_fixed_night_scanned_again_is_found_not_failed(tmp_path):
    """The whole name's folder sorts an earlier night (10Dec26) whose light says the cut name; tonight is ingested
    the ordinary way (fix on), the originals kept, and the source scanned again: the fix stays on, nothing fails."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, CUT, STAR, night="10Dec26")
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace=set())
    assert res.files_ok == 4 and plan.fixes and all(x.on for x in plan.fixes)
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan2.kept_as_shot == 0 and all(x.on and not x.library for x in plan2.fixes)
    assert not any("already in the whole name's folder with the name as shot" in n for n in plan2.notes)
    res2 = ingest.run(plan2, replace=set())
    assert not res2.failed and res2.already == 4


def test_r4_1_after_a_merge(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="9Dec26")
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="10Dec26")
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    for c, w in plan.cut_leftovers:
        ingest.merge_folder(c, w)
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set())
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not ingest.run(plan2, replace=set()).failed


def test_r4_2_new_lights_of_a_kept_run_still_get_their_fix(tmp_path):
    """Four lights ingested with the fix unticked, two more shot later the same night: the four are left as shot
    (grayed in Name fixes), the two new ones are fixed; the note counts four; headers are read once."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _lights(src, CUT, STAR, 4, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    two = _lights(src, CUT, STAR, 2, _t0() + timedelta(minutes=30), seed=900)
    steps = []
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, step=steps.append)
    lib_fx = [x for x in plan.fixes if x.library]
    on_fx = [x for x in plan.fixes if x.on]
    assert sorted(p for x in lib_fx for p in x.paths) == sorted(four) and not any(x.on for x in lib_fx)
    assert sorted(p for x in on_fx for p in x.paths) == sorted(two)
    assert plan.kept_as_shot == 4
    assert any(n.startswith("4 lights with a name the camera cut short are already in") and "Name fixes…" in n
               for n in plan.notes)
    assert sum(1 for s in steps if s.startswith("Looking for frames")) <= 1
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.copied == 2 and res.already == 4
    lights = os.path.join(lib, "Variables", FULL)
    assert {g.folder for g in plan.groups if g.kind == "target"} <= {os.path.join(lights, n) for n in os.listdir(lights)}


def test_r4_2_the_grayed_row_cannot_be_ticked(app, tmp_path):
    import data_app
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _lights(src, CUT, STAR, 4, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    ip = _scanned(app, src, lib)
    assert ip.plan.fixes and all(x.library for x in ip.plan.fixes)
    got = []
    d = data_app.NameFixDialog(app, ip.plan, got.append)
    try:
        (v, fx), = d.vars
        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        boxes = [w for w in walk(d.win) if w.winfo_class() == "TCheckbutton"]
        assert fx.library and len(boxes) == 1 and boxes[0].instate(["disabled"])
        v.set(True)                                    # even if the variable were set, OK keeps nothing for it
        d.ok()
        assert got == [set()]
    finally:
        try:
            d.win.destroy()
        except Exception:
            pass
    before = ip.plan
    ip.fixes_chosen(set())                             # nothing the user chose changed: no rescan
    assert ip.plan is before


def test_r4_3_the_sweep_does_not_stop_the_copy(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    p = _lib_light(lib, "Discovery", CUT, CUT, STAR, night="9Dec26")
    _lights(src, CUT, STAR, 4, _t0())
    ingest.scan(src, lib, ask_vsx=no_vsx)
    os.remove(p)                                       # emptied by hand, as the note asks
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not os.path.exists(os.path.join(lib, "Discovery", CUT))
    assert ingest.library_changed(plan) == ""
    res = ingest.run(plan, replace=set())
    assert res.files_ok == 4 and not res.failed


def test_r4_3_a_folder_a_row_goes_into_is_not_swept(tmp_path):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    os.makedirs(os.path.join(a, "N1", "Lights"))
    os.makedirs(b)
    assert ingest.stuck_leftovers([(a, b)], busy=[os.path.join(a, "N2")]) == ([], [], [])
    assert os.path.isdir(a)
    assert ingest.stuck_leftovers([(a, b)]) == ([], [], []) and not os.path.exists(a)


def test_r4_4_the_drive_gone_mid_merge_ends(tmp_path, monkeypatch):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    _mk(os.path.join(a, "N1", "Lights", "x.fit"))
    os.makedirs(b)
    calls = {"n": 0}

    def isdir(_p):
        calls["n"] += 1
        assert calls["n"] < 10000, "merge_folder spins"
        return False
    monkeypatch.setattr(ingest.os.path, "isdir", isdir)
    moved, left = ingest.merge_folder(a, b)
    monkeypatch.undo()
    assert moved == 0 and len(left) == 1 and os.path.isfile(os.path.join(a, "N1", "Lights", "x.fit"))


def test_r4_5_a_folder_holding_only_its_log_is_offered_and_cleared(tmp_path):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    for d in (a, b):
        _mk(os.path.join(d, "N1", "Lights", "x.fit"))
        _mk(os.path.join(d, "N1", "ingest_log.txt"), os.path.basename(d).encode())
    os.remove(os.path.join(a, "N1", "Lights", "x.fit"))
    assert ingest.merge_plan(a, b) == (1, 0, 0)
    assert ingest.stuck_leftovers([(a, b)])[0] == [(a, b)]
    moved, left = ingest.merge_folder(a, b)
    assert moved == 1 and not left and not os.path.exists(a)
    with open(os.path.join(b, "N1", "ingest_log.txt"), "rb") as fh:
        assert fh.read() == b"whole\ncut"


def test_r4_5_a_log_beside_a_clash_is_not_offered(tmp_path):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    for d in (a, b):
        _mk(os.path.join(d, "N1", "Lights", "x.fit"))
        _mk(os.path.join(d, "N1", "ingest_log.txt"))
    assert ingest.merge_plan(a, b) == (0, 1, 0)
    assert ingest.stuck_leftovers([(a, b)])[1] == [(a, b)]


def test_r4_5_a_night_name_taken_by_a_file_is_a_clash(tmp_path):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    _mk(os.path.join(a, "N1", "Lights", "x.fit"))
    _mk(os.path.join(b, "N1"))                         # a file where the night folder would go
    assert ingest.merge_plan(a, b) == (0, 0, 1)
    blocked = []
    go, stuck, _drives = ingest.stuck_leftovers([(a, b)], blocked=blocked)
    assert not go and not stuck and blocked == [(a, b, [os.path.join(b, "N1")])]   # its own note (Fable D120R5-3)
    assert os.path.isdir(a)                            # not swept: it holds the only copy
    moved, left = ingest.merge_folder(a, b)
    assert moved == 0 and left == [(os.path.join(a, "N1", "Lights", "x.fit"), ingest.MERGE_BLOCKED)]
    assert os.path.isfile(os.path.join(b, "N1"))


def test_r4_5_a_log_whose_other_side_is_a_folder_is_a_clash(tmp_path):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    _mk(os.path.join(a, "N1", "ingest_log.txt"))
    os.makedirs(os.path.join(b, "N1", "ingest_log.txt"))
    assert ingest.merge_plan(a, b) == (0, 1, 0)
