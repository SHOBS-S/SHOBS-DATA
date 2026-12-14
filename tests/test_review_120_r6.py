"""SHOBS-DATA 1.2.0, Fable review round 6 (D120R6-1 to D120R6-5)."""
import os
import shutil
import threading
from datetime import timedelta

import ingest
from tests import synth
from tests.test_review_120 import (CUT, FULL, STAR, _lib_light, _lights, _scanned, _t0, app, no_vsx)  # noqa: F401


def _flats(src, n=3):
    for i in range(n):
        synth.frame(os.path.join(src, "Flat", f"flat_{i}.fit"), "flat", _t0() + timedelta(hours=3, minutes=i), "",
                    exptime=1, seed=50 + i)


def _carry_night(src, where):
    _lights(src, "WASP-12", (100.0, 20.0), 5, _t0(), seed=100)
    _lights(src, "WASP-12", where, 3, _t0() + timedelta(minutes=10), seed=200, sub="c")
    return _lights(src, CUT, where, 4, _t0() + timedelta(minutes=20))


def test_r6_1_carried_lights_after_a_merge_with_a_leftover(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="9Dec26")
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="9Dec26")
    four = _carry_night(src, STAR)
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    for c, w in ingest.scan(src, lib, ask_vsx=no_vsx).cut_leftovers:
        ingest.merge_folder(c, w)
    res = ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set())
    assert res.copied == 0 and not res.failed
    assert not os.path.exists(os.path.join(lib, "Discovery", CUT, "11Dec26"))


def test_r6_1_carried_lights_after_a_merge_half_a_degree_off(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="10Dec26")
    four = _carry_night(src, (STAR[0], STAR[1] + 0.5))
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    for c, w in ingest.scan(src, lib, ask_vsx=no_vsx).cut_leftovers:
        ingest.merge_folder(c, w)
    res = ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx), replace=set())
    assert res.copied == 0 and not res.failed
    assert not os.path.exists(os.path.join(lib, "Discovery", CUT))


def test_r6_1_carried_lights_one_row_with_the_kept_run(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _carry_night(src, STAR)
    _flats(src)
    first = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four))
    ingest.run(first, replace=set())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    star = [g for g in plan.groups if g.kind == "target" and g.label in (FULL, CUT)]
    assert len(star) == 1 and len(star[0].frames) == 7 and plan.files == first.files
    res = ingest.run(plan, replace=set())
    assert res.copied == 0 and not res.failed


def test_r6_2_a_night_in_both_folders_as_shot(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="10Dec26")
    four = _lights(src, CUT, STAR, 4, _t0())
    for d in (os.path.join(lib, "Discovery", CUT, "11Dec26", "Lights"),
              os.path.join(lib, "Variables", FULL, "11Dec26", "Lights")):
        os.makedirs(d)
        for p in four:
            shutil.copy(p, d)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.kept_as_shot == 4
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.already == 4


def test_r6_3_untick_the_rest_flats_once(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    four = _lights(src, CUT, STAR, 4, _t0())
    _flats(src)
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)), replace=set())
    two = _lights(src, CUT, STAR, 2, _t0() + timedelta(minutes=30), seed=900)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(two))
    assert plan.files == plan.unique_files == 9
    assert not ingest.run(plan, replace=set()).failed


def test_r6_4_words_for_the_library_row(app, tmp_path):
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
        texts = [w.cget("text") for w in walk(d.win) if w.winfo_class() == "TLabel"]
        assert f"{FULL}\n(already in the library, OBJECT as shot)" in texts
    finally:
        d.win.destroy()
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    ingest.run(plan, replace=set())
    entry = ingest.read_ingest_log()[-1]
    assert any(x["library"] for x in entry["name_fixes"])
    with open(os.path.join(lib, "Variables", FULL, "11Dec26", "ingest_log.txt"), encoding="utf-8") as fh:
        log = fh.read().split("\n\n")[-2]
    assert log.count(f"(OBJECT '{CUT}' kept as shot)") == 4
    app.show_history()
    words = app.log_page.detail.get("1.0", "end")
    assert "already in the whole name's folder with the name as shot" in words
    app.close_history()


def test_r6_4_blocked_and_clash_only_the_blocked_note(tmp_path):
    lib, src = str(tmp_path / "W"), str(tmp_path / "ssd")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="9Dec26")
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="10Dec26")
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="9Dec26")
    with open(os.path.join(lib, "Variables", FULL, "10Dec26"), "w") as fh:
        fh.write("stray")
    _lights(src, "Other", (10.0, 10.0), 3, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan.cut_stuck and len(plan.cut_blocked) == 1
    assert not any("holds only files that are already" in n for n in plan.notes)


def test_r6_4_a_file_named_lights_is_shown_by_its_place(tmp_path):
    lib, src = str(tmp_path / "W"), str(tmp_path / "ssd")
    _lib_light(lib, "Variables", FULL, FULL, STAR, night="9Dec26")
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="10Dec26")
    os.makedirs(os.path.join(lib, "Variables", FULL, "10Dec26"))
    with open(os.path.join(lib, "Variables", FULL, "10Dec26", "Lights"), "w") as fh:
        fh.write("stray")
    _lights(src, "Other", (10.0, 10.0), 3, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert any("a file stands where a folder would go (10Dec26/Lights)" in n for n in plan.notes)


def test_r6_5_unticked_look_says_how_far_and_stops(tmp_path, monkeypatch):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    many = _lights(src, CUT, STAR, 30, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(many)), replace=set())
    steps = []
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(many), step=steps.append)
    assert any(s == "Looking for earlier copies under the old name: 30 of 30" for s in steps)
    assert plan.kept_as_shot == 30
    cancel = threading.Event()
    real = ingest._same_frame

    def sf(a, b, sample=1 << 20):
        cancel.set()                                   # Cancel pressed during the look
        return real(a, b, sample)
    monkeypatch.setattr(ingest, "_same_frame", sf)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(many), cancel=cancel)
    assert plan.notes[-1] == "Scan called off." and not plan.groups
