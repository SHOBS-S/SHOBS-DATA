"""SHOBS-DATA 1.2.0, Fable review round 8 (D120R8-1 to D120R8-5)."""
import os
import time
from datetime import timedelta

from astropy.io import fits

import data_app
import ingest
from tests import synth
from tests.test_review_120 import (CUT, FULL, STAR, _lib_light, _lights, _pump, _scanned, _t0, app,  # noqa: F401
                                   no_vsx)

V = "V0457 Lac"


def _flats(src, n=3, name="flat", sub="Flat", minutes=0, **kw):
    for i in range(n):
        synth.frame(os.path.join(src, sub, f"{name}_{i}.fit"), "flat",
                    _t0() + timedelta(hours=3, minutes=minutes + i), "", exptime=1, seed=50 + i + minutes, **kw)


def _carry(src):
    """Five WASP-12 lights, three more named WASP-12 shot at the 2MASS star (carried), four with the cut name."""
    _lights(src, "WASP-12", (100.0, 20.0), 5, _t0(), seed=100)
    car = _lights(src, "WASP-12", STAR, 3, _t0() + timedelta(minutes=10), seed=200, sub="c")
    four = _lights(src, CUT, STAR, 4, _t0() + timedelta(minutes=20))
    return car, four


def _whole(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    return src, lib


def _run(plan):
    return ingest.run(plan, replace=set())


def _two_more(src):
    return _lights(src, CUT, STAR, 2, _t0() + timedelta(minutes=40), seed=900, sub="n")


# -- D120R8-1: unticked ingest, two more lights, unticked again: the carried lights are found, not ✖

def test_r8_1_unticked_night_then_more_lights_unticked_again(tmp_path):
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    assert not _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four))).failed
    two = _two_more(src)
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four) | set(two)))
    assert not res.failed and res.copied == 2 and res.already == 12


def test_r8_1_merged_style_night_then_more_lights(tmp_path):
    """The same after the first ingest is kept as shot (what a merge of a 1.1.0 night leaves)."""
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)))
    _two_more(src)
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    assert not res.failed and res.copied == 2


def test_r8_1_through_the_window(app, tmp_path):
    src, lib = _whole(tmp_path)
    _carry(src)
    ip = _scanned(app, src, lib)
    d = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)
    for v, fx in d.vars:
        if fx.kind == "cut":
            v.set(False)
    d.ok()
    assert app.jobs.wait(30)
    app.update()
    _go(app, ip)
    _two_more(src)
    ip.scan()
    assert app.jobs.wait(30)
    app.update()
    d = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)
    for v, fx in d.vars:
        if fx.kind == "cut" and not fx.library:
            v.set(False)
    d.ok()
    assert app.jobs.wait(30)
    app.update()
    _go(app, ip)
    assert "✖" not in app.status_var.get()
    assert ip.result.copied == 2 and not ip.result.failed


# -- D120R8-2: fix-on night, new lights of the run unticked: the carried lights follow their copies

def test_r8_2_fix_on_night_new_lights_unticked(tmp_path):
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    two = _two_more(src)
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(two)))
    assert not res.failed and res.copied == 2 and res.already == 12


def test_r8_2_fix_on_night_all_six_unticked(tmp_path):
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    two = _two_more(src)
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(two) | set(four)))
    assert not res.failed and res.copied == 2 and res.already == 12


# -- D120R8-3: two rows of one night folder share the flats: one copy, one count, true words

def _two_rows(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lights(src, V, STAR, 5, _t0(), seed=100)
    _lights(src, "", STAR, 4, _t0() + timedelta(minutes=30), seed=300, sub="noname")
    _flats(src, rotator=30.0)
    return src, lib


def test_r8_3_first_ingest_counts_each_shared_flat_once(tmp_path):
    src, lib = _two_rows(tmp_path)
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    assert res.copied == 12 and res.already == 0 and res.files_ok == 12
    assert len(res.verified_sources) == 12                    # both rows' proof still holds for the delete
    e = ingest.read_ingest_log()[-1]
    assert (e["copied"], e["already"]) == (12, 0)


def _go(app, ip):
    app.answers = ["keep"] * 5
    for _ in range(200):
        app.update()
        time.sleep(0.02)
        if not ip.go_why():
            break
    ip.go()
    assert app.jobs.wait(60)
    _pump(app, lambda: ip.result is not None, 30)
    for _ in range(20):
        app.update()


def test_r8_3_unticked_set_copied_by_the_other_row_says_so(app, tmp_path):
    src, lib = _two_rows(tmp_path)
    ip = _scanned(app, src, lib)
    app.update()
    sid = [i for i, (g, st) in ip.rows.items() if st is not None][0]
    ip.toggle([sid])
    app.update()
    states = [ip.tree.set(i, "state") for i, (g, st) in ip.rows.items() if st is not None]
    assert "Copied with the other row" in states and "Left on the source" not in states
    _go(app, ip)
    states = [ip.tree.set(i, "state") for i, (g, st) in ip.rows.items() if st is not None]
    assert "Left on the source" not in states
    assert len(os.listdir(os.path.join(lib, "Variables", V, "11Dec26", "Flats"))) == 3


def test_r8_3_both_unticked_left_on_the_source(app, tmp_path):
    src, lib = _two_rows(tmp_path)
    ip = _scanned(app, src, lib)
    app.update()
    ip.toggle([i for i, (g, st) in ip.rows.items() if st is not None])
    app.update()
    states = [ip.tree.set(i, "state") for i, (g, st) in ip.rows.items() if st is not None]
    assert states and all(s == "Left on the source" for s in states)


def test_r8_3_work_change_updates_the_line_and_the_note(app, tmp_path):
    src, lib = _two_rows(tmp_path)
    ip = _scanned(app, src, lib)
    app.update()
    assert "copies" not in ip.scanned.get()
    g = [x for x in ip.plan.groups if x.kind == "target" and x.label != V][0]
    ip.plan.set_work(g, "Discovery")
    ip.work_choice[(g.label, g.night)] = "Discovery"
    ip.fill()
    ip.show_notes()
    ip.show_count_line()
    app.update()
    assert "(15 copies: flats that suit two targets go to both)" in ip.scanned.get()
    rows = [x for x in ip.plan.groups if x.kind == "target"]
    assert all(x.note == ingest.SHARED_NOTE for x in rows)
    g.folder = [x for x in rows if x is not g][0].folder       # the two in one folder again: the note goes
    ip.plan.share_notes()
    assert not any(x.note == ingest.SHARED_NOTE for x in rows)


# -- D120R8-4: two rows of one folder, a different file of the same name in each: both kept

def _lf(src, name, n, start, seed, sub, focus):
    return [synth.frame(os.path.join(src, sub, f"{name}_{seed + i}.fit"), "light", start + timedelta(minutes=i),
                        name, STAR[0], STAR[1], exptime=180, seed=seed + i, extra={"FOCUSPOS": focus})
            for i in range(n)]


def test_r8_4_names_kept_per_folder_not_per_row(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lf(src, V, 5, _t0(), 100, "a", 1000)
    _lf(src, "", 4, _t0() + timedelta(minutes=30), 300, "noname", 5000)
    for d, foc, sd, mins in (("FX", 1000, 50, 0), ("FY", 5000, 80, 10)):
        for i in range(3):
            synth.frame(os.path.join(src, d, f"flat_{i}.fit"), "flat",
                        _t0() + timedelta(hours=3, minutes=i + mins), "", exptime=1, seed=sd + i,
                        extra={"FOCUSPOS": foc})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert any('"name (2).fit"' in n for n in plan.notes)
    res = _run(plan)
    assert not res.failed and res.copied == 15
    flats = os.listdir(os.path.join(lib, "Variables", V, "11Dec26", "Flats"))
    assert len(flats) == 6 and "flat_0 (2).fit" in flats


def test_r8_4_one_frame_reached_by_two_rows_keeps_one_name(tmp_path):
    src, lib = _two_rows(tmp_path)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    rows = [g for g in plan.groups if g.kind == "target"]
    for f in rows[0].flats:
        assert rows[0].names[f.path] == rows[1].names[f.path] and "(2)" not in rows[0].names[f.path]


# -- D120R8-5: a carried run ingested with its fix on, scanned again with that fix unticked

def _carried_v(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", V, V, STAR)
    _lights(src, "WASP-12", (100.0, 20.0), 5, _t0(), seed=100)
    car = _lights(src, "WASP-12", STAR, 3, _t0() + timedelta(minutes=10), seed=200, sub="c")
    _lights(src, V, STAR, 4, _t0() + timedelta(minutes=20), seed=500, sub="v")
    return src, lib, car


def test_r8_5_carried_fix_unticked_later_keeps_it_on(tmp_path):
    src, lib, car = _carried_v(tmp_path)
    assert not _run(ingest.scan(src, lib, ask_vsx=no_vsx)).failed
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(car))
    fx = [x for x in plan.fixes if x.kind != "cut"]
    assert len(fx) == 1 and fx[0].on and fx[0].library and fx[0].lib_fixed
    assert any("filed by their pointing are already in the library with the target they were shot at" in n
               for n in plan.notes)
    res = _run(plan)
    assert not res.failed and res.copied == 0 and res.already == 12
    in_wasp = os.listdir(os.path.join(lib, "Exoplanet", "WASP-12", "11Dec26", "Lights"))
    assert not any(n.startswith("WASP-12_20") for n in in_wasp)   # never a second filing under the old name


def test_r8_5_cut_run_fix_on_then_everything_unticked(tmp_path):
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four) | set(car)))
    assert not res.failed and res.copied == 0


def test_r8_5_unticked_night_then_carried_unticked(tmp_path):
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(four)))
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(car)))
    assert not res.failed and res.copied == 0
    for r, _d, fs in os.walk(os.path.join(lib, "Exoplanet")):
        assert not any(n.startswith("WASP-12_20") for n in fs)


def test_r8_5_carried_dialog_words(app, tmp_path):
    src, lib, car = _carried_v(tmp_path)
    _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    ip = _scanned(app, src, lib)
    ip.fixes_chosen(set(car))
    assert app.jobs.wait(30)
    app.update()
    d = data_app.NameFixDialog(app, ip.plan, lambda k: None)

    def walk(w):
        yield w
        for c in w.winfo_children():
            yield from walk(c)
    texts = [w.cget("text") for w in walk(d.win) if w.winfo_class() == "TLabel"]
    assert any("(already in the library with this target)" in t for t in texts)
    d.win.destroy()


def test_r8_checksum_carried_fix_on_then_unticked(tmp_path):
    src, lib = _whole(tmp_path)
    car, four = _carry(src)
    for p in car:
        with fits.open(p, mode="update", checksum=True) as h:
            h[0].header["OBSERVER"] = "x"
    _run(ingest.scan(src, lib, ask_vsx=no_vsx))
    res = _run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(car)))
    assert not res.failed and res.copied == 0
