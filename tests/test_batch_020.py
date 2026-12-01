"""SHOBS-DATA 0.2.0 batch (John, 1 Dec 2026, after his first real ingest from the camera's own storage D:\\):
Copy tick-boxes, a row per flat set, the nearest flat set, the ASIAIR's own folders skipped, dark/bias night,
notes that name the night, the delete message, the dark/bias replace rule, and the four rare name-fix nits."""
import os
from datetime import datetime, timedelta

import pytest

import ingest
from tests import synth
from tests.test_m2 import HD, T0, _lights, group, no_vsx

GSC = (42.04, 50.88)


def _john_1dec(src, lib=None):
    """The real 30Nov26 night in small: GSC 03308-00462 in focus (6186) and HD 219134 defocused +125 (6311), both at
    210.5°, then two dawn flat sets at 07:12 and 07:15 local, one at each focus (41.7 ms and 33.3 ms)."""
    gsc = [synth.frame(os.path.join(src, "Plan", "Light", "GSC 03308-00462", f"g{i}.fit"), "light",
                       datetime(2026, 12, 1, 0, 0) + timedelta(minutes=2 * i), "GSC 03308-00462", *GSC,
                       exptime=60, rotator=210.5, seed=i, extra={"FOCUSPOS": 6186}) for i in range(4)]
    hd = [synth.frame(os.path.join(src, "Autorun", "Light", "HD219134", f"h{i}.fit"), "light",
                      datetime(2026, 12, 1, 3, 0) + timedelta(minutes=i), "HD219134", *HD, exptime=0.5,
                      rotator=210.5, seed=20 + i, extra={"FOCUSPOS": 6311}) for i in range(4)]
    f41 = [synth.frame(os.path.join(src, "Autorun", "Flat", f"Flat_41.7ms_{i:04d}.fit"), "flat",
                       datetime(2026, 12, 1, 12, 12) + timedelta(seconds=3 * i), exptime=0.0416660010814667,
                       rotator=210.5, seed=40 + i, extra={"FOCUSPOS": 6186}) for i in range(3)]
    f33 = [synth.frame(os.path.join(src, "Autorun", "Flat", f"Flat_33.3ms_{i:04d}.fit"), "flat",
                       datetime(2026, 12, 1, 12, 15) + timedelta(seconds=3 * i), exptime=0.0333329997956753,
                       rotator=210.5, seed=60 + i, extra={"FOCUSPOS": 6311}) for i in range(3)]
    return gsc, hd, f41, f33


# ---- item 5: the nearest flat set -------------------------------------------------------------------------------------
def test_each_target_gets_the_flat_set_nearest_its_focus(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    gsc, hd, f41, f33 = _john_1dec(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "GSC 03308-00462").flats} == set(f41)
    assert {f.path for f in group(plan, "HD219134").flats} == set(f33)
    assert plan.files == plan.unique_files                       # nothing copied twice any more
    assert not any("shared" in g.note for g in plan.groups)


def test_one_set_that_suits_two_targets_is_still_shared(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    gsc, hd, f41, f33 = _john_1dec(src)
    for p in f33:
        os.remove(p)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "GSC 03308-00462").flats} == set(f41)
    assert {f.path for f in group(plan, "HD219134").flats} == set(f41)


def test_a_set_nobody_finds_nearest_is_never_dropped(tmp_path):
    """Two sets, both nearer to one target's focus than the other: the farther set stays with its nearest target."""
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "A", (100.0, 20.0), 3, T0, extra={"FOCUSPOS": 6000, "ROTATOR": 30.0})
    _lights(src, "B", (150.0, 40.0), 3, T0 + timedelta(minutes=10), seed=40, extra={"FOCUSPOS": 6050})
    near = [synth.frame(os.path.join(src, "F", f"n{i}.fit"), "flat", T0 + timedelta(hours=5, seconds=i),
                        exptime=0.03, seed=80 + i, extra={"FOCUSPOS": 6020}) for i in range(2)]
    far = [synth.frame(os.path.join(src, "F", f"f{i}.fit"), "flat", T0 + timedelta(hours=5, minutes=1, seconds=i),
                       exptime=0.04, seed=90 + i, extra={"FOCUSPOS": 6200}) for i in range(2)]
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    every = {f.path for g in plan.groups for f in g.flats + (g.frames if g.kind == "flats" else [])}
    assert set(near) | set(far) <= every
    assert set(far) <= {f.path for f in group(plan, "B").flats}


def test_flat_sets_and_their_labels(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    _john_1dec(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    sets = ingest.flat_sets(group(plan, "HD219134").flats)
    assert len(sets) == 1 and sets[0].label() == "Flats (focus 6,311, 33.3 ms)"
    assert ingest.night_name(sets[0].night) == "30Nov26"         # dawn of 1 Dec belongs to the night of 30 Nov


# ---- item 4: the ASIAIR's own folders ---------------------------------------------------------------------------------
def test_guide_dark_library_and_stacks_are_never_read(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    _john_1dec(src)
    guide = synth.frame(os.path.join(src, "GuidingDarkLibrary", "DarkLibrary_220MM_gain350_20260325-182301.fit"),
                        "dark", datetime(2026, 3, 25, 22), exptime=0.5, gain=350)
    synth.frame(os.path.join(src, "Stacked", "DSO", "Master Dark", "m.fit"), "dark", T0, exptime=0.5)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not any(g.kind == "darks" for g in plan.groups)
    assert guide not in {f.path for g in plan.groups for f in g.frames + g.flats}
    assert any("GuidingDarkLibrary" in n and "never deleted" in n for n in plan.notes)
    assert any("Plan" in os.path.relpath(f.path, src) for f in group(plan, "GSC 03308-00462").frames)   # Plan kept


# ---- item 3: darks/bias show their night ------------------------------------------------------------------------------
def test_dark_row_night_is_the_night_shot(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "Dark", "d1.fit"), "dark", datetime(2026, 11, 25, 4), exptime=120)
    synth.frame(os.path.join(src, "Dark", "d2.fit"), "dark", datetime(2026, 12, 1, 4), exptime=120)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert ingest.night_name(g.night) == "30Nov26" and not g.night_from_file


def test_dark_with_no_date_obs_shows_its_file_date(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    p = synth.frame(os.path.join(src, "Dark", "d1.fit"), "dark", datetime(2026, 11, 25, 4), exptime=120)
    from astropy.io import fits
    with fits.open(p, mode="update") as h:
        del h[0].header["DATE-OBS"]
    t = datetime(2026, 3, 25, 23, 0).timestamp()
    os.utime(p, (t, t))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.night is not None and g.night_from_file


# ---- item 1: the Copy tick-boxes (engine) -----------------------------------------------------------------------------
def test_unticked_row_stays_on_the_source_and_is_never_offered_for_deleting(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    gsc, hd, f41, f33 = _john_1dec(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    h = group(plan, "HD219134")
    h.on = False                                                 # its lights
    h.flats_off = {s.key for s in ingest.flat_sets(h.flats)}     # and its flat set (each box stands alone)
    assert {f.path for f in plan.ticked_unique().values()} == set(gsc) | set(f41)
    plan.apply_ticks()
    res = ingest.run(plan)
    assert set(res.verified_sources) == set(gsc) | set(f41)
    assert not os.path.exists(group(plan, "HD219134").folder)
    assert plan.unsent == len(hd) + len(f33)


def test_a_shared_flat_set_unticked_under_one_target_still_goes_to_the_other_but_stays_on_the_source(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    gsc, hd, f41, f33 = _john_1dec(src)
    for p in f33:
        os.remove(p)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    h = group(plan, "HD219134")
    h.flats_off = {s.key for s in ingest.flat_sets(h.flats)}
    plan.apply_ticks()
    res = ingest.run(plan)
    assert set(f41) <= set(res.proven)                           # copied to GSC and proven
    assert not set(f41) & set(res.verified_sources) and res.held == len(f41)   # but HD still wants them


def test_unticked_dark_set_leaves_the_dark_check_and_is_not_replaced(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    d = next(g for g in plan.groups if g.kind == "darks")
    assert d.old_set and d in plan.replacements()
    d.on = False
    assert d not in plan.replacements()
    ingest._dark_checks(plan, plan.off_ids())
    toi = next(g for g in plan.groups if g.kind == "target" and g.label.startswith("TOI"))
    assert any("library" in c[1] for c in toi.dark_checks)
    plan.apply_ticks()
    ingest.run(plan)
    assert os.path.exists(os.path.join(lib, "Darks", "120 Sec", "Dark_old_0000.fit"))


@pytest.fixture
def world(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    return src, lib


# ---- item 10: a smaller set is asked about, a set at least as big replaces quietly ------------------------------------
def test_replace_rule_counts_frames(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    d = next(g for g in plan.groups if g.kind == "darks")       # 3 new vs 2 old
    assert ingest.old_count(d) == 2 and ingest.replaces_quietly(d)
    for i in range(3):
        synth.frame(os.path.join(lib, "Darks", "120 Sec", f"Dark_more_{i}.fit"), "dark", datetime(2026, 10, 6, 15),
                    exptime=120, seed=95 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    d = next(g for g in plan.groups if g.kind == "darks")       # 3 new vs 5 old
    assert ingest.old_count(d) == 5 and not ingest.replaces_quietly(d)


# ---- item 8: the delete message -----------------------------------------------------------------------------------------
def test_delete_words():
    import data_app
    g = data_app.GUARD
    s = data_app.delete_words(290, [(f"p{i}", g) for i in range(101)])
    assert "✖" not in s and "⚠" not in s and "Deleted 290 originals" in s and "101 originals kept" in s
    assert "copies were moved or changed" in s
    s = data_app.delete_words(1, [("p", g)])
    assert "Deleted 1 original from" in s and "1 original kept" in s and "copy was" in s
    s = data_app.delete_words(3, [("p", "Access is denied")])
    assert s.count("⚠") == 1 and "still on the source" in s
    assert data_app.delete_words(2, []) == "✔ Deleted 2 originals from the source."


# ---- item 9: the four rare name-fix nits (30 Nov check 7) ---------------------------------------------------------------
def test_n2_two_library_targets_share_a_field_and_a_second_field_tonight(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Variables", "F1", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "F1", 100.0, 20.0)
    synth.frame(os.path.join(lib, "Variables", "F2", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "F2", 100.0, 20.2)
    _lights(src, "F1", (100.0, 20.0), 8, T0, seed=10)
    _lights(src, "F1", (130.0, 20.0), 8, T0 + timedelta(hours=2), seed=30, sub="f2")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == [] and not any(c[0] == "⚠ lights on another target" for c in group(plan, "F1").checks)


def test_n5_drifted_carried_part_follows_an_alias_folder(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Variables", "Vega field", "1Nov26", "Lights", "a.fit"), "light",
                datetime(2026, 11, 2, 3), "Alpha Lyr", 279.23, 38.78)
    _lights(src, "T1", (100.0, 20.0), 8, T0, seed=10)
    _lights(src, "T1", (279.23, 38.78), 3, T0 + timedelta(minutes=10), seed=30, sub="c1")
    _lights(src, "T1", (279.23, 39.5), 10, T0 + timedelta(minutes=14), seed=50, sub="c2")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    row = group(plan, "Alpha Lyr")
    assert row.existing is not None and row.existing.name == "Vega field" and len(row.frames) == 13
    assert not os.path.join("Discovery", "Alpha Lyr") in row.folder


@pytest.mark.parametrize("nights", [1, 2])
def test_n6_october_with_an_empty_library_warns_on_every_night(tmp_path, nights):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    for k in range(nights):
        n = T0 - timedelta(days=k)
        _lights(src, "HAT-P-23 b", (306.12, 16.76), 8, n, seed=10 + 50 * k, sub=f"h{k}")
        _lights(src, "HAT-P-23 b", HD, 20, n + timedelta(minutes=18), seed=30 + 50 * k, sub=f"x{k}", exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    rows = [g for g in plan.groups if g.kind == "target"]
    assert len(rows) == nights
    assert all(any(c[0] == "⚠ lights at another place" for c in g.checks) for g in rows)


def test_s10_polluted_library_and_a_neighbour_in_the_names_own_field_moves_nothing(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Exoplanet", "A", "13Oct26", "Lights", "a.fit"), "light", datetime(2026, 10, 14, 3),
                "A", *HD)                                    # earlier mis-named lights left in A's folder
    synth.frame(os.path.join(lib, "Variables", "B", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "B", 100.0, 20.2)                            # another target 0.2° from A's real field
    a = _lights(src, "A", (100.0, 20.0), 32, T0, seed=10)
    _lights(src, "A", HD, 2, T0 + timedelta(minutes=40), seed=300, sub="x", exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    g = group(plan, "A")
    assert set(a) <= {f.path for f in g.frames}
    warn = [c[1] for c in g.checks if c[0] == "⚠ lights on another target"]
    assert len(warn) == 1 and warn[0].startswith("⚠ 2 lights named A")


# ---- the window: tick-boxes, flat-set rows, notes that name the night (needs a display) -------------------------------
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


@needs_display
def test_window_ticks_flat_rows_and_night_names(tmp_path, monkeypatch):
    import tkinter as tk
    from tests.test_app import _ready
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    import data_app
    app = data_app.App(testing=True)
    app.ask_vsx = lambda name: None
    app.answers = []
    try:
        src, lib = str(tmp_path / "D"), str(tmp_path / "W")
        os.makedirs(lib)
        gsc, hd, f41, f33 = _john_1dec(src)
        ip = _ready(app, src, lib)
        app.show_page(0)
        app.update()
        kids = ip.tree.get_children()
        names = [ip.tree.set(i, "target") for i in kids]
        assert names == ["GSC 03308-00462", "↳ Flats (focus 6,186, 41.7 ms)", "HD219134",
                         "↳ Flats (focus 6,311, 33.3 ms)"]
        flat_row = kids[3]
        assert ip.tree.set(flat_row, "checks") == "✔ focus matches"
        assert ip.tree.set(flat_row, "night") == "30Nov26"
        assert ip.tree.set(flat_row, "dest").endswith(os.path.join("30Nov26", "Flats"))
        assert all(ip.tree.set(i, "copy") == data_app.TICK_ON for i in kids)
        assert "(14 files)" in ip.go_button.cget("text")
        assert "HD219134 30Nov26" in ip.notes.get()                  # the notes name the night
        # click the HD flat set's box: only that set is left
        ip.tree.see(flat_row)
        app.update()
        x, y, w, h = ip.tree.bbox(flat_row, "copy")
        ip.tree.event_generate("<ButtonRelease-1>", x=x + 5, y=y + 5)
        app.update()
        kids = ip.tree.get_children()
        assert ip.tree.set(kids[3], "copy") == data_app.TICK_OFF and ip.tree.set(kids[3], "state") == \
            "Left on the source"
        assert ip.tree.set(kids[2], "flats") == "—" and "(11 files)" in ip.go_button.cget("text")
        assert "3 files in unticked rows stay on the source" in ip.notes.get()
        # select both GSC rows and press Space: both unticked; Space again ticks them back
        ip.tree.selection_set([kids[0], kids[1]])
        ip.tree.focus_set()
        ip.on_space()
        app.update()
        kids = ip.tree.get_children()
        assert ip.tree.set(kids[0], "copy") == data_app.TICK_OFF and ip.tree.set(kids[1], "copy") == data_app.TICK_OFF
        assert "(4 files)" in ip.go_button.cget("text")
        # untick the HD target too: nothing left to copy, Copy greys with the reason
        ip.toggle([kids[2]])
        app.refresh_gates()
        assert ip.go_button.instate(["disabled"]) and "unticked" in ip.go_why()
        # every box stands alone (John, 10:25): ticking the GSC target back brings its lights, not its flats
        ip.toggle([kids[0]])
        kids = ip.tree.get_children()
        assert ip.tree.set(kids[0], "copy") == data_app.TICK_ON and ip.tree.set(kids[1], "copy") == data_app.TICK_OFF
        assert "(4 files)" in ip.go_button.cget("text")
        ip.toggle([kids[1]])
        kids = ip.tree.get_children()
        # copy: only GSC and its flats; nothing of HD touched; the delete question offers only those
        app.answers = ["keep"]
        app.probe.now(lib)
        app.refresh_gates()
        ip.go_button.invoke()
        assert app.jobs.wait(60)
        assert app.asked[-1][0].startswith("Delete the originals")
        assert "These 7 files" in app.asked[-1][1] and "unticked rows" in app.asked[-1][1]
        assert os.path.isdir(os.path.join(lib, "Discovery", "GSC 03308-00462", "30Nov26", "Flats"))
        assert not os.path.exists(os.path.join(lib, "Discovery", "HD219134"))
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass


def test_target_night_folder_gets_an_empty_output_folder(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    plan.apply_ticks()
    ingest.run(plan, replace={g.label for g in plan.replacements()})
    for g in plan.groups:
        out = os.path.join(g.folder, "Output")
        if g.kind == "target":
            assert os.path.isdir(out) and os.listdir(out) == []
        else:
            assert not os.path.exists(out)


def test_every_tick_stands_alone_lights_unticked_flats_still_go(tmp_path):
    """John (1 Dec 2026, 10:25): a target's box is its lights only; its flat set still goes when ticked."""
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    gsc, hd, f41, f33 = _john_1dec(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    group(plan, "HD219134").on = False
    assert {p for p in plan.ticked_unique()} == set(gsc) | set(f41) | set(f33)
    plan.apply_ticks()
    res = ingest.run(plan)
    assert set(f33) <= set(res.verified_sources) and not set(hd) & set(res.verified_sources)
    assert os.path.isdir(os.path.join(group(plan, "HD219134").folder, "Flats"))
    assert not os.path.exists(os.path.join(group(plan, "HD219134").folder, "Lights"))


# ---- Fable review of the batch (1 Dec 2026) ---------------------------------------------------------------------------
def test_m1_a_source_inside_the_guide_dark_library_is_refused(tmp_path):
    src = str(tmp_path / "E" / "GuidingDarkLibrary")
    lib = str(tmp_path / "W")
    os.makedirs(lib)
    p = synth.frame(os.path.join(src, "g.fit"), "dark", T0, exptime=2)
    for s in (src, os.path.join(src), p, str(tmp_path / "E" / "guidingdarklibrary")):
        assert "ASIAIR's own" in ingest.source_problem(s, lib)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.groups == [] and plan.notes[0].startswith("✖")
    assert ingest.list_fits(p)[0] == []


def test_m2_apply_ticks_twice_keeps_what_the_first_held(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    gsc, hd, f41, f33 = _john_1dec(src)
    for p in f33:
        os.remove(p)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    h = group(plan, "HD219134")
    h.on = False
    h.flats_off = {s.key for s in ingest.flat_sets(h.flats)}
    plan.apply_ticks()
    plan.apply_ticks()
    res = ingest.run(plan)
    assert set(f41) <= set(res.proven) and not set(f41) & set(res.verified_sources)


def test_m3_alias_needs_the_lights_to_point_there(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Variables", "HD219134", "13Oct26", "Lights", "a.fit"), "light",
                datetime(2026, 10, 14, 3), "HAT-P-23 b", *HD)            # a hand-filed stray, sorted first
    import shutil
    shutil.rmtree(os.path.join(lib, "Variables", "HD219134", "15Nov26"))
    hat = _lights(src, "HAT-P-23 b", (306.12, 16.76), 8, T0, seed=10)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = group(plan, "HAT-P-23 b")
    assert g.existing is None or g.existing.name != "HD219134"


def test_s1_a_subset_of_the_library_set_is_asked_about(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    import shutil
    frames = [synth.frame(os.path.join(lib, "Darks", "120 Sec", f"d{i}.fit"), "dark", datetime(2026, 10, 6, 15 + i // 10,
                                                                                       i % 10), exptime=120, seed=i)
              for i in range(5)]
    os.makedirs(os.path.join(src, "Dark"))
    for p in frames[:3]:
        shutil.copy2(p, os.path.join(src, "Dark", os.path.basename(p)))
    synth.frame(os.path.join(src, "Dark", "new.fit"), "dark", T0, exptime=120, seed=99)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    d = next(g for g in plan.groups if g.kind == "darks")
    assert ingest.old_count(d) == 5 and not ingest.replaces_quietly(d)


def test_s5_whole_october_night_first_run_keeps_the_full_radius(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    late = _lights(src, "HD 219134 b", (21.07, 74.12 + 0.25), 4, T0, seed=10, exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len(plan.fixes) == 1 and plan.fixes[0].filed_as == "TOI-2046b"


def test_s6_log_and_video_skipped_only_at_the_top_and_named_when_they_hold_frames(tmp_path):
    src, lib = str(tmp_path / "D"), str(tmp_path / "W")
    os.makedirs(lib)
    deep = synth.frame(os.path.join(src, "Nights", "log", "a.fit"), "light", T0, "X", 10.0, 10.0)
    synth.frame(os.path.join(src, "Video", "v.fit"), "light", T0, "X", 10.0, 10.0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert deep in {f.path for g in plan.groups for f in g.frames}
    assert any("Video" in n for n in plan.notes)


def test_n9_sky_flats_with_growing_exposure_are_one_set(tmp_path):
    fl = [ingest.Frame(path=f"f{i}", size=1, kind="flat", night=T0.date(), exptime=0.01 * (i + 1), focus=6000)
          for i in range(5)]
    sets = ingest.flat_sets(fl)
    assert len(sets) == 1 and "10.0 ms to 50.0 ms" in sets[0].label()


def test_n1_words():
    import data_app
    assert data_app.delete_words(0, []) == "No originals deleted."
    s = data_app.delete_words(5, [("a", "not deleted: stopped"), ("b", data_app.GUARD)])
    assert s.startswith("Stopped: 5 originals deleted, 1 kept.") and "1 original kept on the source" in s
