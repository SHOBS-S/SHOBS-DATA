"""SHOBS-DATA 1.2.0, Fable review round 1 (D120-1 to D120-18): the delete in the background (Cancel, its outcome kept),
the graph footer, exact target names first, the ASIAIR's cut names (John, 13 Dec 2026: only a name cut at exactly 20
characters that is the literal start of a longer name; a leftover cut-name folder is offered for merging), and the
smaller points."""
from __future__ import annotations

import os
import threading
import time
import tkinter as tk

import pytest

import catalogue
import data_app
import ingest
import settings
from tests import synth

no_vsx = lambda _name: False
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


@pytest.fixture
def world(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    return src, lib


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    a = data_app.App(testing=True)
    a.ask_vsx = lambda name: None
    a.answers = []
    a.update()
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


def _ingested(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.failed and res.verified_sources
    return plan, res


def _pump(app, until, timeout=60):
    t0 = time.time()
    while not until() and time.time() - t0 < timeout:
        app.update()
        time.sleep(0.02)
    return until()


def _start_held_delete(app, world, monkeypatch, gate):
    """Copy, answer Delete, and hold the delete until gate is set; returns the Ingest page."""
    src, lib = world
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    sp.save_button.invoke()
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    real = ingest.delete_originals

    def held(paths, dests=None, step=None, cancel=None, **k):
        gate.wait(20)
        return real(paths, dests, step, cancel, **k)
    monkeypatch.setattr(ingest, "delete_originals", held)
    app.answers = ["delete"]
    ip.go_button.invoke()
    assert _pump(app, lambda: app.jobs.deleting) and not app.jobs.busy
    return ip


# ---- D120-1: Cancel stops the delete whatever else runs ---------------------------------------------------------------
@needs_display
def test_d120_1_cancel_during_a_library_read_stops_the_delete(app, world, monkeypatch):
    gate = threading.Event()
    ip = _start_held_delete(app, world, monkeypatch, gate)
    real_read = catalogue.read

    def slow_read(lib, step=None, cancel=None):
        t0 = time.time()
        while not cancel.is_set() and time.time() - t0 < 3:
            time.sleep(0.01)
        return real_read(lib, step, cancel)
    monkeypatch.setattr(catalogue, "read", slow_read)
    app.show_page(data_app.PAGES.index("Catalog"))       # the copy made the Catalog stale: it reads the library
    app.update()
    assert app.jobs.busy and app.jobs.label == "Reading the library"
    app.show_page(data_app.PAGES.index("Ingest"))
    app.refresh_gates()
    assert not ip.cancel_button.instate(["disabled"])
    ip.cancel_button.invoke()
    assert app.jobs.bg_cancel.is_set() and not app.jobs.cancel.is_set()   # the read goes on; the delete stops
    gate.set()
    assert app.jobs.wait(60)
    assert os.path.isfile(os.path.join(world[0], "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    assert app.status_var.get().startswith("Stopped: 0 originals deleted")


@needs_display
def test_d120_1_cancel_is_greyed_for_another_pages_job(app, world):
    src, lib = world
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    sp.save_button.invoke()
    ip = app.ingest_page
    hold = threading.Event()
    app.jobs.run(lambda step, cancel: hold.wait(10), lambda *_a: None, "Reading the library")
    app.refresh_gates()
    assert ip.cancel_button.instate(["disabled"])
    ip.cancel()                                          # and even if called, it calls off nothing of another page's
    assert not app.jobs.cancel.is_set()
    hold.set()
    assert app.jobs.wait(20)


# ---- D120-2: the delete's outcome is kept --------------------------------------------------------------------------
@needs_display
def test_d120_2_a_kept_original_survives_a_page_change_and_is_written_down(app, world, monkeypatch):
    gate = threading.Event()
    ip = _start_held_delete(app, world, monkeypatch, gate)
    victim = list(ip.result.verified_sources)[0]
    real_remove = os.remove
    why = "Access is denied"                             # 1.4.1 (#8): no re-read ✖ now; a failed delete gives the ⚠

    def locked(path):
        if path == victim:
            raise PermissionError(why)
        real_remove(path)
    monkeypatch.setattr(ingest.os, "remove", locked)
    # Fable 141-M1: the delete (now quick) lands first and the library read the Catalog starts lands after it; the
    # read's Catalog count must not wipe the ⚠ (it did, in about half the runs, before fill(after_read=True))
    landed = threading.Event()
    say_outcome = ip.deleted

    def outcome_then_go(*a, **k):                        # on the main thread: the ⚠ is on the strip when it is set
        try:
            return say_outcome(*a, **k)
        finally:
            landed.set()
    monkeypatch.setattr(ip, "deleted", outcome_then_go)
    real_read = catalogue.read

    def read_after_the_delete(lib, step=None, cancel=None):
        assert landed.wait(30), "the delete's outcome never landed"
        return real_read(lib, step, cancel)
    monkeypatch.setattr(catalogue, "read", read_after_the_delete)
    app.show_page(data_app.PAGES.index("Catalog"))
    gate.set()
    assert app.jobs.wait(60)
    line = app.status_var.get()
    assert line.startswith("⚠ ") and "✖" not in line
    app.show_page(data_app.PAGES.index("Quality check"))
    app.jobs.wait(30)
    assert app.status_var.get().startswith("⚠ ")          # not wiped as a plain line
    notes = ip.notes.get()
    assert data_app.DELETE_NOTE in notes and "Kept originals…" in notes and ip.delete_kept[0][0] == victim
    assert ip.kept_button.winfo_manager()                 # the list window's button is shown
    log = open(settings.log_path(), encoding="utf-8").read()
    assert f"kept: {victim}" in log and why in log
    entry = ingest.read_ingest_log()[-1]
    assert entry["kept_originals"] == [[victim, why]]
    app.show_history()
    text = app.log_page.detail.get("1.0", tk.END)
    assert "⚠ Original kept:" in text and victim in text
    app.close_history()
    ip.show_notes()                                       # a later redraw of the notes keeps the outcome
    assert data_app.DELETE_NOTE in ip.notes.get()


def test_d120_2_the_worst_mark_leads_the_line():
    assert data_app.delete_words(17, [("a", data_app.GUARD)]).startswith("Deleted 17 originals")
    assert data_app.delete_words(3, [("p", "Access is denied")]).startswith("⚠ Deleted 3 originals")
    assert data_app.delete_words(2, []) == "✔ Deleted 2 originals from the source."


# ---- D120-14: a source unplugged mid-delete never ends with a ✔ -------------------------------------------------------
def test_d120_14_gone_from_the_source_is_counted(world):
    _plan, res = _ingested(world)
    paths = list(res.verified_sources)
    os.remove(paths[0])                                  # as if the card was pulled before this file
    n, kept = ingest.delete_originals(paths, res.dests, sizes=res.sizes)
    assert n == len(paths) - 1 and kept == [(paths[0], ingest.GONE)]
    s = data_app.delete_words(n, kept)
    assert s.startswith("⚠ ") and "✔" not in s and "no longer on the source" in s


# ---- D120-15: both jobs on the busy bar; the Ingest page stays in reach -----------------------------------------------
@needs_display
def test_d120_15_both_jobs_show_and_ingest_is_reachable(app, world, monkeypatch):
    gate = threading.Event()
    _start_held_delete(app, world, monkeypatch, gate)
    app.show_page(data_app.PAGES.index("Quality check"))
    hold = threading.Event()
    app.jobs.run(lambda step, cancel: hold.wait(10), lambda *_a: None, "Checking")
    app.update()
    assert "Deleting the originals" in app.busy_bar.text and "Checking" in app.busy_bar.text
    app.refresh_gates()
    assert not app.step_buttons[data_app.PAGES.index("Ingest")].instate(["disabled"])
    assert app.step_buttons[data_app.PAGES.index("Catalog")].instate(["disabled"])
    app.show_page(data_app.PAGES.index("Ingest"))
    app.refresh_gates()                                  # and back to the page whose check is running
    assert not app.step_buttons[data_app.PAGES.index("Quality check")].instate(["disabled"])
    hold.set()
    gate.set()
    assert app.jobs.wait(60)


# ---- D120-16: the delete's edge cases ------------------------------------------------------------------------------
@needs_display
def test_d120_16_an_old_history_reread_reason_still_shows_its_mark(app, world):
    """1.4.1 (#8): no delete gives the old re-read reasons now, but Ingest history entries from 1.1.0–1.4.0 that hold
    one still show it with its ✖."""
    assert not hasattr(ingest, "REREAD_COPY") and not hasattr(ingest, "REREAD_ORIG")
    _ingested(world)
    entry = ingest.read_ingest_log()[-1]
    old = "/ssd/Light_0001.fit"
    # the two reasons exactly as 1.1.0–1.4.0 wrote them (Fable 141-N5: literal, so a typo in OLD_REREAD fails)
    r1 = "its copy in the library read back differently from the disk just now: kept (check the library drive)"
    r2 = ("it read differently the second time (a flaky card reader or cable?): kept, as its copy may hold the "
          "bad read")
    assert data_app.OLD_REREAD == (r1, r2)
    old2 = "/ssd/Light_0002.fit"
    ingest.note_deleted(2, entry["when"], entry["source"], kept=[(old, r1), (old2, r2)])
    app.show_history()
    text = app.log_page.detail.get("1.0", tk.END)
    assert f"✖ Original kept: {old}" in text and f"✖ Original kept: {old2}" in text
    app.close_history()


def test_d120_16_an_unexpected_error_still_reports_what_was_deleted(world, monkeypatch):
    _plan, res = _ingested(world)
    paths = list(res.verified_sources)
    real = os.remove
    calls = []

    def boom(path):
        calls.append(path)
        if len(calls) == 3:
            raise RuntimeError("something nobody expected")
        real(path)
    monkeypatch.setattr(ingest.os, "remove", boom)
    with pytest.raises(RuntimeError) as got:
        ingest.delete_originals(paths, res.dests, sizes=res.sizes)
    assert got.value.deleted == 2
    log = open(settings.log_path(), encoding="utf-8").read()
    assert "delete originals: 2 deleted" in log and "stopped by an error after 2 deleted" in log
    assert not hasattr(data_app.Jobs, "bg_label")


# ---- D120-4 / D120-13: the graph footer --------------------------------------------------------------------------
def _qc_frames(t0, n=60):
    from datetime import timedelta
    return [{"time": (t0 + timedelta(minutes=3 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"), "starlight_lost_mag": 0.1,
             "sky_adu": 900 + i, "hfr": 2.2 + 0.01 * i, "target_peak_adu": 30000, "cloud": i in (3, 4),
             "not_measured": "few stars" if i == 4 else ""} for i in range(n)]


@needs_display
@pytest.mark.parametrize("geo", ["1024x700", "1280x800", "1440x900", "1920x1100"])
def test_d120_4_footer_fits_and_nothing_overlaps(app, geo):
    from datetime import datetime, timezone
    app.geometry(geo)
    app.update()
    app.show_page(data_app.PAGES.index("Quality check"))
    app.jobs.wait(20)                                    # the page's own read ends first (it would reset the result)
    qp = app.quality_page
    qp.result = {"frames": _qc_frames(datetime(2026, 12, 12, 2, tzinfo=timezone.utc)), "limits": {}, "gaps": [],
                 "hfr_unit": "arcsec", "local_time": "UTC+5:30", "checks": []}
    qp.draw()
    app.update()
    qp.draw()
    app.update()
    c = qp.canvas
    w, h = c.winfo_width(), int(c.cget("height"))
    boxes = [(c.itemcget(i, "text"), c.bbox(i)) for i in c.find_all() if c.type(i) == "text"]
    assert all(b[2] <= w and b[3] <= h for _t, b in boxes), [x for x in boxes if x[1][2] > w or x[1][3] > h]
    foot = [x for x in boxes if x[0].startswith(("cloud-hit", "no frames", "too few", "Times:", "Star size is"))]
    assert len(foot) == 5
    for i, (ta, a) in enumerate(foot):
        for tb, b in foot[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (ta, tb)
    assert any(t == data_app.HFR_FWHM_WORDS for t, _b in boxes)


def test_d120_13_a_night_across_a_clock_change_names_both_zones(monkeypatch):
    import qc
    from datetime import datetime, timezone
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        a = datetime(2026, 11, 1, 4, 30, tzinfo=timezone.utc)      # 00:30 EDT
        b = datetime(2026, 11, 1, 9, 30, tzinfo=timezone.utc)      # 04:30 EST
        assert qc.local_zones(a, b) == "UTC−4 to UTC−5"
        assert qc.local_zones(a, a) == "UTC−4"
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()


# ---- D120-5: the exact name first ------------------------------------------------------------------------------------
def test_d120_5_each_candidate_keeps_its_own_folder(tmp_path):
    from datetime import datetime, timedelta
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    for nm in ("TOI-1234.01", "TOI-1234.02"):
        synth.frame(os.path.join(lib, "Exoplanet", nm, "8Dec26", "Lights", "a.fit"), "light", datetime(2026, 12, 9, 2),
                    nm, 100.0, 20.0, exptime=180)
    for i in range(4):                                  # a night of .02 only (both folders in the library)
        synth.frame(os.path.join(src, "x", f"l{i}.fit"), "light", datetime(2026, 12, 12, 2) + timedelta(minutes=i),
                    "TOI-1234.02", 100.0, 20.0, exptime=180, seed=i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    got = {g.label: os.path.basename(os.path.dirname(g.folder)) for g in plan.groups if g.kind == "target"}
    assert got == {"TOI-1234.02": "TOI-1234.02"}


# ---- D120-6 / 7 / 9 / 12 / 17: the cut-name rule (John, 13 Dec 2026) --------------------------------------------------
FULL, CUT = "2MASS J02481220+5052548", "2MASS J02481220+5052"
STAR = (42.0508, 50.8819)


def _lights(src, name, where, n, start, seed=500, sub=None):
    from datetime import timedelta
    return [synth.frame(os.path.join(src, sub or name, f"{name}_{seed + i}.fit"), "light", start + timedelta(minutes=i),
                        name, where[0], where[1], exptime=180, seed=seed + i) for i in range(n)]


def _rows(plan):
    return {g.label: g for g in plan.groups if g.kind == "target"}


def _t0():
    from datetime import datetime
    return datetime(2026, 12, 12, 2, 0, 0)


def _lib_light(lib, work, folder, obj, where, night="8Dec26"):
    from datetime import datetime
    return synth.frame(os.path.join(lib, work, folder, night, "Lights", "a.fit"), "light", datetime(2026, 12, 9, 2),
                       obj, where[0], where[1], exptime=180)


def test_is_cut_of():
    assert ingest.is_cut_of(CUT, FULL) and len(CUT) == ingest.CUT_LEN
    assert not ingest.is_cut_of("HD 219134", "HD 219134 comp")
    assert not ingest.is_cut_of("TIC 123456789", "TIC 123456789.01")
    assert not ingest.is_cut_of(FULL, FULL) and not ingest.is_cut_of(CUT.lower(), FULL)
    assert ingest.is_cut_of("Some Long Star Name", "Some Long Star Name Bb")     # 19: its 20th was a space


@pytest.mark.parametrize("case", ["A", "B", "E"])
def test_d120_6_the_libraries_an_asiair_user_has(tmp_path, case):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    if case == "A":                                     # the whole-name folder's own lights carry the cut name
        _lib_light(lib, "Variables", FULL, CUT, STAR)
    elif case == "B":                                   # 1.1.0's Discovery folder of the cut name beside it
        _lib_light(lib, "Variables", FULL, FULL, STAR)
        _lib_light(lib, "Discovery", CUT, CUT, STAR, night="9Dec26")
    else:                                               # a whole-name folder made by hand, no light yet
        os.makedirs(os.path.join(lib, "Variables", FULL))
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    rows = _rows(plan)
    assert list(rows) == [FULL]
    g = rows[FULL]
    assert os.path.join("Variables", FULL) in g.folder and {f.new_obj for f in g.frames} == {FULL}
    assert [(x.kind, x.on) for x in plan.fixes] == [("cut", True)]
    assert any("with a name the camera cut short" in n for n in plan.notes)
    assert not any("pointing at another" in n for n in plan.notes)              # D120-12
    if case == "B":
        assert plan.cut_leftovers == [(os.path.join(lib, "Discovery", CUT), os.path.join(lib, "Variables", FULL))]
        assert any(n.startswith("⚠ Your library has a folder named with a name the camera cut short")
                   for n in plan.notes)
    else:
        assert plan.cut_leftovers == []


@pytest.mark.parametrize("lib_name, shot, where", [
    ("HD 219134 comp", "HD 219134", ((348.9, 57.3), (348.32, 57.17))),
    ("TIC 123456789.01", "TIC 123456789", ((100.0, 20.0), (100.0, 20.0)))])
def test_d120_7_a_shorter_real_name_is_not_a_cut_one(tmp_path, lib_name, shot, where):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", lib_name, lib_name, where[0])
    _lights(src, shot, where[1], 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan.fixes
    assert all(f.new_obj == "" for g in plan.groups for f in g.frames)


def test_d120_9_a_carried_name_and_a_cut_name_end_in_one_folder(tmp_path):
    from datetime import timedelta
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, (STAR[0] + 0.7, STAR[1]))
    t0, other = _t0(), (300.0, 20.0)
    _lights(src, "HAT-P-23", other, 5, t0, seed=10)
    _lights(src, CUT, STAR, 5, t0 + timedelta(minutes=10), seed=30)
    _lights(src, "HAT-P-23", other, 5, t0 + timedelta(minutes=20), seed=50)
    _lights(src, "HAT-P-23", STAR, 5, t0 + timedelta(minutes=30), seed=70, sub="x")   # the name carried over
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    rows = _rows(plan)
    assert CUT not in rows and len(rows[FULL].frames) == 10
    assert {f.new_obj for f in rows[FULL].frames} == {FULL}


def test_d120_12_history_says_what_a_cut_fix_is(tmp_path, world):
    src, lib = str(tmp_path / "ssd2"), str(tmp_path / "W2")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    ingest.run(plan, replace=set())
    e = ingest.read_ingest_log()[-1]
    assert [x["kind"] for x in e["name_fixes"]] == ["cut"]


def test_d120_6_unticked_then_ticked_is_offered_again_and_the_leftover_merged(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, (STAR[0] + 0.7, STAR[1]))      # beyond a match by pointing alone
    lights = _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(lights))      # the fix unticked
    res = ingest.run(plan, replace=set())
    assert res.files_ok and os.path.isdir(os.path.join(lib, "Discovery", CUT))
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)                              # ticked again: still offered
    assert [(x.kind, x.on) for x in plan2.fixes] == [("cut", True)]
    assert plan2.cut_leftovers and any("Merge cut-name folders" in n for n in plan2.notes)
    cut_dir, whole_dir = plan2.cut_leftovers[0]
    moved, left = ingest.merge_folder(cut_dir, whole_dir)
    assert moved >= 4 and not left and not os.path.exists(cut_dir)
    night = os.listdir(whole_dir)
    assert len(night) == 2                                                     # 8Dec26 and tonight's night folder
    plan3 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan3.cut_leftovers


def test_merge_never_overwrites(tmp_path):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    os.makedirs(os.path.join(a, "N1", "Lights"))
    os.makedirs(os.path.join(b, "N1", "Lights"))
    open(os.path.join(a, "N1", "Lights", "x.fit"), "w").write("cut")
    open(os.path.join(a, "N1", "Lights", "y.fit"), "w").write("y")
    open(os.path.join(b, "N1", "Lights", "x.fit"), "w").write("whole")
    moved, left = ingest.merge_folder(a, b)
    assert moved == 1 and [os.path.basename(p) for p, _w in left] == ["x.fit"]
    assert open(os.path.join(b, "N1", "Lights", "x.fit")).read() == "whole"
    assert open(os.path.join(a, "N1", "Lights", "x.fit")).read() == "cut"           # left where it was
    assert os.path.isfile(os.path.join(b, "N1", "Lights", "y.fit"))


@needs_display
def test_merge_button_in_the_window(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="9Dec26")
    _lights(src, CUT, STAR, 4, _t0())
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    sp.save_button.invoke()
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    app.refresh_gates()
    assert ip.merge_button.winfo_manager() and not ip.merge_button.instate(["disabled"])
    app.answers = ["merge"]
    ip.merge_button.invoke()
    assert app.jobs.wait(30)
    assert app.status_var.get().startswith("✔ Merged: 1 file moved")
    assert not os.path.exists(os.path.join(lib, "Discovery", CUT))
    assert os.path.isfile(os.path.join(lib, "Variables", FULL, "9Dec26", "Lights", "a.fit"))
    assert ip.plan is None and not ip.merge_button.winfo_manager()


# ---- D120-10 / 11: the short groups' note ----------------------------------------------------------------------------
def test_d120_11_each_short_group_is_named_for_what_it_is():
    import qc
    main = [{"rotation": 0.0, "pix_flip": False} for _ in range(20)]
    flip = [{"rotation": 180.0, "pix_flip": False} for _ in range(2)]
    own = [{"rotation": 0.0, "pix_flip": False}]
    frames = flip + main + own                          # 2 before the flip, 1 at a recentered pointing much later
    why = ["few in filter"] * 2 + [""] * 20 + ["few in filter"]
    note = qc.short_groups_note(frames, why)
    assert note == ("2 frames shot on one side of the meridian flip and 1 frame shot at a pointing of its own "
                    "(before or after a recenter), too few there to judge: not judged for clouds.")
    assert "recentre" not in note
    frames2 = flip + main + flip
    why2 = ["few in filter"] * 2 + [""] * 20 + ["few in filter"] * 2
    assert qc.short_groups_note(frames2, why2).startswith("4 frames shot on one side of the meridian flip (in 2 places)")


# ---- D120-17: candidates by target --------------------------------------------------------------------------------
def test_d120_17_one_target_with_two_long_names_is_one_candidate(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL + " V", STAR)    # the folder's name and its lights' name both longer
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [(x.kind, x.filed_as) for x in plan.fixes] == [("cut", FULL)]


# ---- Fable round 2 -----------------------------------------------------------------------------------------------
@needs_display
@pytest.mark.parametrize("geo", ["1068x700", "1280x800"])
def test_r2_1_two_jobs_leave_the_status_line_room(app, geo):
    app.geometry(geo)
    app.update()
    hold = threading.Event()
    app.jobs.run(lambda step, cancel: hold.wait(10), lambda *_a: None, "Deleting the originals", background=True)
    tok = list(app.busy_bar.jobs)[-1]
    app.busy_bar.words(tok, "Deleting the originals: 120 of 506…")
    app.jobs.run(lambda step, cancel: hold.wait(10), lambda *_a: None, "Checking")
    tok2 = list(app.busy_bar.jobs)[-1]
    app.busy_bar.words(tok2, "Checking 2Dec26 · HD219134: frame 61 of 210…")
    app.set_status("Stopping the delete after the current file (the rest of the originals stay)…")
    time.sleep(0.4)
    app.update()
    strip = app.status_label.master.winfo_width()
    assert app.busy_bar.winfo_width() <= strip * 0.55
    assert app.status_label.winfo_ismapped() and app.status_label.winfo_width() >= strip * 0.4
    hold.set()
    assert app.jobs.wait(20)


def _leftover_world(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    _lib_light(lib, "Discovery", CUT, CUT, STAR, night="9Dec26")
    _lights(src, CUT, STAR, 4, _t0())
    return src, lib


def _scanned(app, src, lib):
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    sp.save_button.invoke()
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    return ip


@needs_display
def test_r2_2_cancel_stops_a_merge_and_says_so(app, tmp_path, monkeypatch):
    src, lib = _leftover_world(tmp_path)
    for i in range(5):                                   # more files to move
        _lib_light(lib, "Discovery", CUT, CUT, STAR, night=f"1{i}Nov26")
    ip = _scanned(app, src, lib)
    real = ingest.merge_folder
    started = threading.Event()

    def held(a, b, step=None, cancel=None):
        started.set()
        t0 = time.time()
        while not cancel.is_set() and time.time() - t0 < 10:
            time.sleep(0.01)
        return real(a, b, step, cancel)
    monkeypatch.setattr(ingest, "merge_folder", held)
    app.answers = ["merge"]
    ip.merge_button.invoke()
    assert _pump(app, started.is_set)
    app.refresh_gates()
    assert not ip.cancel_button.instate(["disabled"])
    ip.cancel_button.invoke()
    assert app.jobs.wait(30)
    s = app.status_var.get()
    assert s.startswith("⚠ Merging stopped: 0 files moved; 6 files stayed") and "stopped before it was reached" in s
    assert "already there" not in s


@needs_display
def test_r2_3_the_merge_button_sits_under_the_notes_and_the_row_fits(app, tmp_path):
    app.geometry("1068x700")
    app.update()
    src, lib = _leftover_world(tmp_path)
    ip = _scanned(app, src, lib)
    app.update()
    assert ip.merge_button.master is ip.extras and ip.extras.master is ip.lower
    assert ip.merge_button.winfo_ismapped() and ip.go_button.winfo_ismapped()
    row = ip.go_button.master
    assert row.winfo_reqwidth() <= ip.frame.winfo_width()


def test_r2_4_a_merge_across_drives_copies_nothing(tmp_path, monkeypatch):
    import errno
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    os.makedirs(os.path.join(a, "N1", "Lights"))
    os.makedirs(b)
    open(os.path.join(a, "N1", "Lights", "x.fit"), "wb").write(b"x" * 1000)

    def cross(_s, _d):
        raise OSError(errno.EXDEV, "Invalid cross-device link")
    monkeypatch.setattr(ingest.os, "rename", cross)
    moved, left = ingest.merge_folder(a, b)
    assert moved == 0 and left == [(os.path.join(a, "N1", "Lights", "x.fit"), ingest.MERGE_OTHER_DRIVE)]
    assert not os.path.exists(os.path.join(b, "N1", "Lights", "x.fit"))
    assert os.path.getsize(os.path.join(a, "N1", "Lights", "x.fit")) == 1000


def test_r2_5_logs_are_joined_and_a_merge_of_only_clashes_is_not_offered(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)
    cut_dir, whole_dir = os.path.join(lib, "Discovery", CUT), os.path.join(lib, "Variables", FULL)
    for d, words in ((cut_dir, "cut log"), (whole_dir, "whole log")):
        os.makedirs(os.path.join(d, "8Dec26"), exist_ok=True)
        open(os.path.join(d, "8Dec26", "ingest_log.txt"), "w").write(words)
    _lib_light(lib, "Discovery", CUT, CUT, STAR)                      # the same night under both names
    moved, left = ingest.merge_folder(cut_dir, whole_dir)
    assert moved == 1 and [os.path.basename(p) for p, _w in left] == ["a.fit"]
    log = open(os.path.join(whole_dir, "8Dec26", "ingest_log.txt")).read()
    assert log.startswith("whole log") and log.endswith("cut log")
    _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.cut_leftovers == [] and plan.cut_stuck == [(cut_dir, whole_dir)]
    assert any("holds only files that are already in the folder of the whole name" in n for n in plan.notes)
    assert not any("Merge cut-name folders" in n for n in plan.notes)


def test_r2_7_one_frame_of_its_own():
    import qc
    main = [{"rotation": 0.0, "pix_flip": False} for _ in range(20)]
    note = qc.short_groups_note(main + main[:1], [""] * 20 + ["few in filter"])
    assert note.startswith("1 frame shot at a pointing of its own (before or after a recenter)")


@needs_display
def test_r2_8_closing_during_a_delete_stops_it_and_closes(app, world, monkeypatch):
    gate = threading.Event()
    _start_held_delete(app, world, monkeypatch, gate)
    app.answers = ["stop"]
    gone = []
    monkeypatch.setattr(app, "destroy", lambda: gone.append(1))
    app.close()                                          # asks, then stops the delete and waits for it
    assert app.jobs.bg_cancel.is_set() and not gone
    gate.set()                                           # the delete reaches its first file: stopped there
    assert _pump(app, lambda: bool(gone), 30)
    assert not app.jobs.deleting
    assert os.path.isfile(os.path.join(world[0], "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    assert ingest.read_ingest_log()[-1].get("delete_stopped")


def test_r2_9_a_stopped_delete_is_counted_in_history(world):
    plan, res = _ingested(world)
    paths = list(res.verified_sources)
    cancel = threading.Event()
    cancel.set()
    n, kept = ingest.delete_originals(paths, res.dests, cancel=cancel, sizes=res.sizes)
    entry = ingest.read_ingest_log()[-1]
    ingest.note_deleted(n, entry["when"], entry["source"], kept=kept, stopped=True)
    e = ingest.read_ingest_log()[-1]
    assert e["delete_stopped"] == len(paths) and "kept_originals" not in e


def test_r2_9_a_host_without_its_letter_is_no_cut(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    host = "TIC 123456789012345"                                     # 19 characters
    _lib_light(lib, "Exoplanet", host + " b", host + " b", STAR)
    _lights(src, host, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan.fixes


# ---- Fable round 3 ----------------------------------------------------------------------------------------------
@needs_display
@pytest.mark.parametrize("geo", ["1067x584", "1280x720"])
def test_r3_1_table_and_buttons_both_keep_their_room(app, tmp_path, geo):
    app.geometry(geo)
    app.update()
    src, lib = _leftover_world(tmp_path)
    ip = _scanned(app, src, lib)
    ip.notes.set(ip.notes.get() + "\n" + "\n".join(f"⚠ Extra note {i}: a long line of words to wrap, about as long "
                                                   "as the notes under a real night are." for i in range(20)))
    ip.failed_button.pack(side=tk.LEFT)
    ip.kept_button.pack(side=tk.LEFT)
    for _ in range(10):
        app.update()
        time.sleep(0.03)
    row = int(tk.ttk.Style(app).lookup("Treeview", "rowheight") or 20)
    assert ip.tree.winfo_ismapped() and ip.tree.winfo_height() >= 4 * row
    assert ip.go_button.winfo_ismapped() and ip.go_button.winfo_height() >= ip.go_button.winfo_reqheight()
    assert ip.merge_button.winfo_ismapped() and ip.notes_label.sb.winfo_ismapped()


@needs_display
def test_r3_2_one_job_one_line_and_a_resize_rewraps(app):
    app.geometry("1280x800")
    app.update()
    hold = threading.Event()
    app.jobs.run(lambda step, cancel: hold.wait(10), lambda *_a: None, "Deleting the originals", background=True)
    tok = list(app.busy_bar.jobs)[-1]
    app.busy_bar.words(tok, "Deleting the originals: 120 of 506…")
    time.sleep(0.4)
    app.update()
    assert int(app.busy_bar.label.cget("wraplength") or 0) == 0 and "•" not in app.busy_bar.text
    app.jobs.run(lambda step, cancel: hold.wait(10), lambda *_a: None, "Checking")
    app.update()
    assert app.busy_bar.text.count("• ") == 2
    wide = int(app.busy_bar.label.cget("wraplength"))
    app.geometry("1067x700")
    for _ in range(5):
        app.update()
        time.sleep(0.03)
    assert int(app.busy_bar.label.cget("wraplength")) < wide
    hold.set()
    assert app.jobs.wait(20)


def test_r3_3_two_drives_make_nothing_and_are_not_offered(tmp_path, monkeypatch):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    os.makedirs(os.path.join(a, "N1", "Lights"))
    os.makedirs(b)
    open(os.path.join(a, "N1", "Lights", "x.fit"), "wb").write(b"x")
    real = os.stat

    class St:
        def __init__(self, st, dev):
            self.st_dev, self.st_mtime, self.st_size, self.st_mode = dev, st.st_mtime, st.st_size, st.st_mode

    monkeypatch.setattr(ingest.os, "stat", lambda p, *k, **kw: St(real(p, *k, **kw), 2 if str(p) == b else 1)
                        if str(p) in (a, b) else real(p, *k, **kw))
    moved, left = ingest.merge_folder(a, b)
    assert moved == 0 and left[0][1] == ingest.MERGE_OTHER_DRIVE and os.listdir(b) == []
    go, stuck, drives = ingest.stuck_leftovers([(a, b)])
    assert go == [] and stuck == [] and drives == [(a, b)]


def test_r3_3_a_failed_rename_leaves_no_empty_folder(tmp_path, monkeypatch):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    os.makedirs(os.path.join(a, "N1", "Lights"))
    os.makedirs(b)
    open(os.path.join(a, "N1", "Lights", "x.fit"), "wb").write(b"x")

    def no(_s, _d):
        raise PermissionError(13, "Access is denied")
    monkeypatch.setattr(ingest.os, "rename", no)
    moved, left = ingest.merge_folder(a, b)
    assert moved == 0 and len(left) == 1 and os.listdir(b) == []


def test_r3_4_a_rescan_after_an_unticked_ingest_finds_the_copies_there(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, STAR)                  # near enough to be filed there by pointing
    lights = _lights(src, CUT, STAR, 4, _t0())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(lights))
    res = ingest.run(plan, replace=set())
    assert res.files_ok == 4
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan2.kept_as_shot == 4 and all(not x.on for x in plan2.fixes)
    assert any("the fix is left off for them and the copy finds them there" in n for n in plan2.notes)
    assert not any("Merge cut-name folders" in n for n in plan2.notes)
    res2 = ingest.run(plan2, replace=set())
    assert not res2.failed and res2.already == 4


def test_r3_5_no_merge_named_where_none_is_offered(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    _lib_light(lib, "Variables", FULL, FULL, (STAR[0] + 0.7, STAR[1]))
    lights = _lights(src, CUT, STAR, 4, _t0())
    ingest.run(ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(lights)), replace=set())   # into Discovery/CUT
    first = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert first.cut_leftovers                                         # offered, but copied without merging first
    ingest.run(first, replace=set())
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.cut_stuck and not plan.cut_leftovers
    cut_notes = [n for n in plan.notes if "under the cut name" in n]
    assert cut_notes and all("Merge cut-name folders" not in n and "by hand" in n for n in cut_notes)


def test_r3_6_log_joined_once_and_an_empty_leftover_swept(tmp_path, monkeypatch):
    a, b = str(tmp_path / "cut"), str(tmp_path / "whole")
    for d, words in ((a, "cut log"), (b, "whole log")):
        os.makedirs(os.path.join(d, "N1"))
        open(os.path.join(d, "N1", "ingest_log.txt"), "w").write(words)
    real = os.remove
    monkeypatch.setattr(ingest.os, "remove", lambda p: (_ for _ in ()).throw(PermissionError(13, "read-only")))
    ingest.merge_folder(a, b)
    monkeypatch.setattr(ingest.os, "remove", real)
    ingest.merge_folder(a, b)
    assert open(os.path.join(b, "N1", "ingest_log.txt")).read().count("cut log") == 1
    assert not os.path.exists(a)
    os.makedirs(os.path.join(a, "N2", "Lights"))                           # emptied by hand
    assert ingest.stuck_leftovers([(a, b)]) == ([], [], []) and not os.path.exists(a)
