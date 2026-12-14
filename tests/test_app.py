"""The window: first run, a whole ingest (scan, Work change, replacement question, copy, delete question), the log,
and the House rules (greyed buttons with reasons, darker when pressed, one busy bar)."""
from __future__ import annotations

import os
import tkinter as tk
from datetime import datetime

import pytest

import data_app
import ingest
import settings
import style
from tests import synth

pytestmark = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    import data_app
    a = data_app.App(testing=True)
    a.ask_vsx = lambda name: None
    a.answers = []
    a.update()
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


def test_first_run_then_ingest(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    # first run: Settings, Ingest greyed, Use this library greyed until a real folder is typed
    assert app.page_index == data_app.SETTINGS_PAGE and app.title_var.get() == "Welcome"
    app.refresh_gates()
    assert app.step_buttons[0].instate(["disabled"])
    sp = app.settings_page
    assert sp.save_button.instate(["disabled"]) and sp.save_button.cget("text") == "Use this library"
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    assert "Variables" in sp.hint.get() and not sp.save_button.instate(["disabled"])
    sp.save_button.invoke()
    assert settings.load()["library"] == lib and app.page_index == 0
    assert not app.step_buttons[0].instate(["disabled"])
    # ingest: Copy greyed (with its reason) until a source is scanned
    ip = app.ingest_page
    assert ip.go_button.instate(["disabled"]) and "source" in ip.go_why()
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    assert ip.plan and len([i for i in ip.tree.get_children() if ip.rows[i][1] is None]) == len(ip.plan.groups)
    assert ip.go_button.cget("text").startswith("Copy and verify (") and not ip.go_button.instate(["disabled"])
    rows = {ip.tree.set(i, "target"): i for i in ip.tree.get_children()}
    hd = next(i for t, i in rows.items() if t.startswith("HD 219134 b"))
    assert ip.tree.set(hd, "work") == "Variables" and ip.tree.set(hd, "dest").endswith("29Nov26")
    # change a Work through the drop-down: a real click opens it and it stays open (review M4)
    g = ip.rows[rows["TOI-2046 b → TOI-2046b"]][0]
    x, y, w, h = ip.tree.bbox(rows["TOI-2046 b → TOI-2046b"], "work")
    ip.tree.event_generate("<ButtonPress-1>", x=x + 5, y=y + 5)
    ip.tree.event_generate("<ButtonRelease-1>", x=x + 5, y=y + 5)
    for _ in range(5):
        app.update()
    assert ip.work_box is not None and ip.work_box.winfo_exists()
    ip.work_box.set("Discovery")
    ip.work_box.event_generate("<<ComboboxSelected>>")
    app.update()
    assert g.work == "Discovery" and g.folder == os.path.join(lib, "Discovery", "TOI-2046 b", "29Nov26")
    # go: the new dark and bias sets are at least as big as the old ones, so they replace them without a question
    # (John, 1 Dec 2026); then the delete question (Keep them)
    app.answers = ["keep"]
    ip.go_button.invoke()
    assert app.jobs.busy and ip.go_button.instate(["disabled"]) and not ip.cancel_button.instate(["disabled"])
    assert app.jobs.wait(60)
    assert len(app.asked) == 1 and app.asked[0][0].startswith("Delete the originals from")
    assert "These " in app.asked[0][1]
    assert not os.path.exists(os.path.join(lib, "Darks", "120 Sec", "Dark_old_0000.fit"))   # replaced
    assert app.status_var.get().startswith("✔ Done: all ")
    assert "Originals kept." in app.status_var.get()
    assert os.path.isfile(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    assert ip.go_button.instate(["disabled"]) and ip.go_why().startswith("Done.")
    # Ingest history… (the Ingest log page until 0.4.0) lists it, in its own window
    app.refresh_gates()
    assert not ip.history_button.instate(["disabled"])
    ip.history_button.invoke()
    assert app.history_win is not None and app.history_win.winfo_exists()
    assert len(app.log_page.tree.get_children()) == 1
    assert "29Nov26" in app.log_page.detail.get("1.0", tk.END)
    ip.history_button.invoke()                       # a second click brings the same window forward
    assert len([w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]) == 1
    app.close_history()
    assert app.history_win is None and app.log_page is None
    app.refresh_history()                            # nothing open: nothing to refresh, no error
    # the sidebar: four pages; Quality check (M5) open once there is a library
    assert data_app.PAGES == ("Ingest", "Quality check", "Catalog", "Sky map", "Settings")   # 1.3.0: Sky map
    assert not app.step_buttons[data_app.QUALITY_PAGE].instate(["disabled"])
    assert app.step_why(data_app.QUALITY_PAGE) == ""


def test_delete_originals_after_yes(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    os.makedirs(lib)
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(0)
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    app.answers = ["delete"]
    app.probe.now(lib)
    app.refresh_gates()
    ip.go_button.invoke()
    assert app.jobs.wait(60)
    assert app.jobs.wait(30)
    assert app.status_var.get().startswith("✔ Deleted ")
    assert not os.path.exists(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    assert ingest.read_ingest_log()[-1]["deleted_originals"] > 0


def test_cancel_at_replacement_question_copies_nothing(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    for i in range(5):                                   # a bigger old dark set: the new, smaller one is asked about
        synth.frame(os.path.join(lib, "Darks", "120 Sec", f"Dark_older_{i:04d}.fit"), "dark",
                    datetime(2026, 10, 6, 15), exptime=120, seed=70 + i)
    app.prefs["library"] = lib
    app.show_page(0)
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    app.answers = ["cancel"]
    app.probe.now(lib)
    app.refresh_gates()
    ip.go_button.invoke()
    app.update()
    assert not app.jobs.busy and app.status_var.get() == "Nothing copied."
    assert not os.path.exists(os.path.join(lib, "Variables", "HD219134", "29Nov26"))


def test_house_rules_buttons(app):
    st = tk.ttk.Style(app)
    lum = lambda c: sum(int(str(c)[i:i + 2], 16) for i in (1, 3, 5))
    for name, base in (("Green.TButton", style.GREEN), ("TButton", style.FRAME_BG), ("Step.TButton", style.STEP)):
        bg = {" ".join(str(x) for x in item[:-1]): str(item[-1]) for item in st.map(name, "background")}
        p = next(v for k, v in bg.items() if "pressed" in k)
        a = next(v for k, v in bg.items() if "active" in k)
        assert lum(p) < lum(a) and lum(p) < lum(base), name     # darker when pressed
        assert any("disabled" in k for k in bg), name            # greyed when disabled


def test_probe_answers_the_newest_question(tmp_path):
    """Review check 2, M1: 60 paths asked (a path typed key by key): the last one still gets its answer."""
    import time
    import data_app
    pr = data_app.Probe()
    target = str(tmp_path)
    for i in range(1, len(target) + 40):
        pr.is_dir((target + "x" * 40)[:i])
    pr.is_dir(target)
    t0 = time.time()
    while pr.is_dir(target) is None and time.time() - t0 < 5:
        time.sleep(0.05)
    assert pr.is_dir(target) is True


def test_settings_hint_with_the_real_probe(tmp_path, monkeypatch):
    """Check 3, S1: with the threaded Probe (as in real use) the library line fills in once the answers come."""
    import time
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    import data_app
    lib = str(tmp_path / "W")
    synth.library(lib)
    a = data_app.App(testing=True)
    try:
        a.probe = data_app.Probe()                     # the real, threaded one
        sp = a.settings_page
        sp.library.set(lib)
        sp.update_hint()
        t0 = time.time()
        while "Found" not in sp.hint.get() and time.time() - t0 < 6:
            a.update()
            time.sleep(0.05)
        assert sp.hint.get().startswith("Found Exoplanet, Variables and Discovery here")
        assert "Darks" in sp.where.get()
    finally:
        a.destroy()


def test_probe_fresh_answers_since(tmp_path):
    """Check 4 S1 / check 5 S1: an answer from before a moment is not taken as fresh, so a folder made since is seen;
    the gates keep their answers (no blinking)."""
    import time
    import data_app
    pr = data_app.Probe()
    p = str(tmp_path / "Exoplanet")
    pr.now(p)
    assert pr.is_dir(p) is False
    os.makedirs(p)
    since = time.time()
    assert pr.is_dir(p, since) is None                 # the old answer is from before: asked afresh
    t0 = time.time()
    while pr.is_dir(p, since) is None and time.time() - t0 < 5:
        time.sleep(0.05)
    assert pr.is_dir(p, since) is True


def test_empty_source_and_status_words_left_aligned(app, tmp_path):
    """John's first run on an empty SSD (30 Nov 2026): say there is nothing to copy, and once the busy bar has gone
    the status words start at the left again."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(os.path.join(src, "Preview"))
    os.makedirs(lib)
    app.prefs["library"] = lib
    app.show_page(0)
    app.update()
    x0 = app.status_label.winfo_x()
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    for _ in range(5):
        app.update()
    assert app.status_var.get() == f"No FITS frames to copy in {src}."
    bb = app.busy_bar
    tok = bb.begin("Working on something long")
    bb._show()
    app.update()
    assert app.status_label.winfo_x() > x0 + 50          # pushed right while the bar shows
    bb.end(tok)
    app.update()
    assert app.status_label.winfo_x() <= x0 + 2          # and back at the left once it has gone


def _ready(app, src, lib):
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.probe.now(lib)
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    return ip


def test_m2_checks_column_and_name_fixes_round_trip(app, tmp_path):
    from datetime import datetime, timedelta
    import data_app
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    late = [synth.frame(os.path.join(src, "Autorun", "Light", "HD 219134 b", f"Light_late_{i}.fit"), "light",
                        datetime(2026, 11, 30, 1, 10) + timedelta(minutes=i), "HD 219134 b", 21.07, 74.12,
                        exptime=0.75, seed=300 + i) for i in range(3)]
    ip = _ready(app, src, lib)
    rows = {ip.tree.set(i, "target"): i for i in ip.tree.get_children()}
    toi = rows["TOI-2046 b → TOI-2046b"]
    assert "3 names fixed" in ip.tree.set(toi, "checks")
    assert "✔ bias + 120 s darks" in ip.tree.set(toi, "checks")
    assert "Name fixes: 3 frames" in app.status_var.get()
    assert "shot here" in ip.notes.get()
    app.refresh_gates()
    assert not ip.fixes_button.instate(["disabled"])
    # untick the fix: a rescan files them by their name again; a Work choice made before survives the rescan
    hd = ip.rows[rows["HD 219134 b → HD219134"]][0]
    ip.plan.set_work(hd, "Discovery")
    ip.work_choice[(hd.label, hd.night)] = "Discovery"
    dlg = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)
    dlg.vars[0][0].set(False)
    dlg.ok()
    assert app.jobs.wait(30)
    assert ip.keep_names == set(late)
    assert not ip.plan.fixes[0].on
    hd2 = next(g for g in ip.plan.groups if g.label == "HD 219134 b")
    assert set(late) <= {f.path for f in hd2.frames}
    assert hd2.work == "Discovery"
    # a fresh scan by the user forgets the choices
    ip.scan()
    assert app.jobs.wait(30)
    assert ip.plan.fixes[0].on and ip.keep_names == set()


def test_m2_name_fixes_greyed_without_fixes(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    ip = _ready(app, src, lib)
    app.refresh_gates()
    assert ip.fixes_button.instate(["disabled"]) and "No name fixes" in ip.fixes_why()


def test_m2_untick_when_the_source_is_gone_changes_nothing_and_says_so(app, tmp_path):
    from datetime import datetime, timedelta
    import shutil
    import data_app
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    late = [synth.frame(os.path.join(src, "Autorun", "Light", "HD 219134 b", f"Light_late_{i}.fit"), "light",
                        datetime(2026, 11, 30, 1, 10) + timedelta(minutes=i), "HD 219134 b", 21.07, 74.12,
                        exptime=0.75, seed=300 + i) for i in range(3)]
    ip = _ready(app, src, lib)
    shutil.move(src, src + "_away")                   # the SSD unplugged while the window was open
    dlg = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)
    dlg.vars[0][0].set(False)
    dlg.ok()
    app.update()
    assert not app.jobs.busy
    assert app.status_var.get().startswith("✖ The source could not be read again")
    assert ip.plan.fixes[0].on and ip.keep_names == set()
    shutil.move(src + "_away", src)                   # back: the same untick now works
    dlg = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)
    dlg.vars[0][0].set(False)
    dlg.ok()
    assert app.jobs.wait(30)
    assert not ip.plan.fixes[0].on and set(late) <= ip.keep_names



def test_settings_flat_focus_window_saved_and_used(app, tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    ip = _ready(app, src, lib)
    assert ip.plan.flat_focus == 250
    sp = app.settings_page
    app.show_page(data_app.SETTINGS_PAGE)
    sp.refresh()
    app.update()
    assert sp._fbox_shown                                 # shown once a library is set (not on the first-run page)
    sp.library.set(lib)
    for bad in ("abc", "²", "25,0", "0", "2000000"):
        sp.flat_focus.set(bad)                            # the trace greys Save whatever way the value changed
        app.update()
        assert "whole number" in sp.save_why(), bad
        assert sp.save_button.instate(["disabled"]), bad
    sp.flat_focus.set("1,250")
    app.probe.now(lib)
    app.update()
    assert sp.flat_focus_value() == 1250 and sp.save_why() == ""
    sp.save()
    assert app.prefs["flat_focus_steps"] == 1250 and settings.load()["flat_focus_steps"] == 1250
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    assert ip.plan.flat_focus == 1250                     # the scan uses the setting


def test_shots_sidebar_library_line_follows_save(app, tmp_path):
    """1.0.0 shots: after Save with a new library the sidebar's Library line kept the old one."""
    a, b = str(tmp_path / "A"), str(tmp_path / "B")
    for d in (a, b):
        synth.library(d)
    app.prefs["library"] = a
    sp = app.settings_page
    app.show_page(data_app.SETTINGS_PAGE)
    app.update()
    assert app.library_var.get() == "Library\n" + os.path.normpath(a)
    sp.library.set(b)
    app.probe.now(b)
    app.update()
    sp.save()
    app.update()
    assert app.prefs["library"] == os.path.normpath(b)
    assert app.library_var.get() == "Library\n" + os.path.normpath(b)


def test_settings_first_run_page_has_no_flats_box(app, tmp_path):
    app.prefs["library"] = ""
    sp = app.settings_page
    sp.refresh()
    app.update()
    assert not sp._fbox_shown


def test_a_plain_leftover_status_gives_way_to_a_job_but_a_warning_stays(app):
    """3 Dec 2026 shots: 'X goes to …' sat on the status bar beside the busy bar's 'Copying …' words."""
    import threading
    gate = threading.Event()
    app.set_status("HD219134 goes to W:\\Variables\\HD219134\\2Dec26.")
    app.jobs.run(lambda step, cancel: None, lambda r, e: None, "Reading the quality results")   # background read
    assert app.status_var.get().startswith("HD219134 goes")      # 1.0.0 shots: a background read keeps the line
    assert app.jobs.wait(10)
    app.jobs.run(lambda step, cancel: gate.wait(5), lambda r, e: None, "Copying and verifying", clear_status=True)
    assert app.status_var.get() == ""
    gate.set()
    for _ in range(50):
        app.update()
        if not app.jobs.busy:
            break
        import time
        time.sleep(0.05)
    app.set_status("⚠ 2 files are cut short on the source.")
    gate.clear()
    app.jobs.run(lambda step, cancel: gate.wait(5), lambda r, e: None, "Copying and verifying", clear_status=True)
    assert app.status_var.get().startswith("⚠")
    gate.set()
    for _ in range(50):
        app.update()
        if not app.jobs.busy:
            break
        import time
        time.sleep(0.05)


def test_shots_catalogue_lights_column_fits_a_merged_count(app):
    """1.0.0 shots: '107 + 4 × 180 s' (lights plus a merged extra folder) was cut off in the Catalogue's Lights column."""
    import tkinter.font as tkfont
    import style
    tree = app.catalogue_page.tree
    need = tkfont.Font(font=style.font(10)).measure("999 + 9 × 180 s") + 8
    assert int(tree.column("lights", "width")) >= need


def test_shots_long_status_line_wraps_and_from_column_fits_a_camera(app):
    """1.0.0 shots: a target's series line ran off the status bar; 'ZWO ASI2600MC Air' was cut off in From."""
    import tkinter.font as tkfont
    import style
    app.geometry("1000x700")
    app.set_status("Series: " + "x" * 600)
    app.update()
    wl = int(str(app.status_label.cget("wraplength")) or 0)
    assert 0 < wl <= app.status_label.winfo_width()
    assert app.status_label.winfo_reqheight() > tkfont.Font(font=style.font(10)).metrics("linespace") * 1.5
    tree = app.catalogue_page.tree
    assert int(tree.column("source", "width")) >= tkfont.Font(font=style.font(10)).measure("ZWO ASI2600MC Air") + 8


def test_shots_catalogue_series_column_gets_the_room(app):
    """1.0.0 shots: the bold group row's 'X.cvseries (35 of 37) +4 more' was cut off; Sent had room to spare."""
    tree = app.catalogue_page.tree
    assert int(tree.column("series", "width")) > int(tree.column("sent", "width"))


def test_shots_sidebar_keeps_its_width_on_credits(app):
    """1.0.0 shots: picking Credits and sources made the sidebar wider (its bold words), so the page jumped."""
    import data_app
    side = app.step_buttons[0].master
    app.prefs["library"] = "W:\\"
    app.show_page(data_app.SETTINGS_PAGE)
    app.update()
    w1 = side.winfo_width()
    app.show_credits()
    app.update()
    assert side.winfo_width() == w1
    assert str(app.credits_button.cget("style")) == "StepOnPlain.TButton"       # lit, still shown as picked


def test_fable_s1_a_plain_line_stays_on_its_own_page(app):
    """Fable 1.0.0 S1: a plain line (the Catalogue's '… in a series: …') followed you onto the Quality check page; a
    warning still stays, and the first Save's 'Library: …' line survives its own page change."""
    app.page_index = 0
    app.set_status("HD219134 in a series: W:\\Variables\\HD219134 (SHOBS-P series).")
    app.show_page(data_app.QUALITY_PAGE)
    assert app.status_var.get() == ""
    app.set_status("⚠ 2 files are cut short on the source.")
    app.show_page(0)
    assert app.status_var.get().startswith("⚠")
    app.set_status("Library: W:\\")
    app.show_page(data_app.QUALITY_PAGE, keep_status=True)
    assert app.status_var.get() == "Library: W:\\"
    app.show_page(data_app.QUALITY_PAGE)                        # the same page again: nothing changes
    assert app.status_var.get() == "Library: W:\\"


def test_fable_s1_add_folder_clears_an_old_refusal(app, tmp_path, monkeypatch):
    """Fable 1.0.0 S1: 'No light frames in X' stayed after a good folder was then added."""
    from tkinter import filedialog
    good = tmp_path / "tester night"
    synth.frame(str(good / "Lights" / "a.fit"), "light", datetime(2026, 12, 3, 1, 0), "WASP-43", 160.4, -9.8)
    app.show_page(data_app.QUALITY_PAGE)
    app.jobs.wait(30)
    app.set_status(f"No light frames in {tmp_path / 'empty'} or its Lights folder.")
    monkeypatch.setattr(filedialog, "askdirectory", lambda **k: str(good))
    app.quality_page.add_folder()
    assert not app.status_var.get().startswith("No light frames")
    assert app.jobs.wait(30)
    assert not app.status_var.get().startswith("No light frames"), app.status_var.get()


def _vsb(tree):
    return next(w for w in tree.master.winfo_children()
                if w.winfo_class() == "TScrollbar" and str(w.cget("orient")) == "vertical")


def _laptop_size(a, p):
    """The 1366x768 laptop's window (1120x688). Fonts differ between machines: where the columns still fit at that
    width (a cloud test machine's narrower font), the window is narrowed until they do not, so the test always looks
    at a window too narrow for the columns (found 7 Dec 2026: the Catalogue's floors were 928 px in a 934 px tree)."""
    w = 1120
    a.geometry(f"{style.px(a, w)}x{style.px(a, 688)}")
    for _ in range(4):
        a.update()
    floors = lambda: sum(int(p.tree.column(c, "minwidth")) for c in _cols(p.tree))   # noqa: E731
    while floors() <= p.tree.winfo_width() and w > 600:
        w -= 40
        a.geometry(f"{style.px(a, w)}x{style.px(a, 688)}")
        for _ in range(4):
            a.update()


@pytest.mark.parametrize("page", ["catalogue", "ingest"])
def test_fable_check2_tables_start_right_on_a_small_screen(tmp_path, monkeypatch, page):
    """Fable check 2 S-a: opened straight onto a 1366x768 laptop's window, the sideways bar shows AND the up-down bar
    stays (it was squeezed out)."""
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    a = data_app.App(testing=True)
    try:
        a.geometry(f"{style.px(a, 1120)}x{style.px(a, 688)}")
        lib = str(tmp_path / "W")
        synth.library(lib)
        a.prefs["library"] = lib
        a.show_page(data_app.PAGES.index("Catalog") if page == "catalogue" else 0)
        assert a.jobs.wait(30)
        for _ in range(4):
            a.update()
        p = a.catalogue_page if page == "catalogue" else a.ingest_page
        _laptop_size(a, p)
        assert p.hsb.winfo_manager() == "grid" and p.hsb.winfo_ismapped()
        assert _vsb(p.tree).winfo_ismapped()
    finally:
        try:
            a.destroy()
        except tk.TclError:
            pass


@pytest.mark.parametrize("page", ["catalogue", "ingest"])
def test_fable_s2_columns_keep_their_width_and_scroll_on_a_small_screen(app, page):
    """Fable 1.0.0 S2: on a 1366x768 screen the Catalogue's Sent column was squeezed to 20 px. Columns now keep their
    designed width and a sideways scrollbar shows only while the window is too narrow; a big window has none."""
    p = app.catalogue_page if page == "catalogue" else app.ingest_page
    app.show_page(data_app.PAGES.index("Catalog") if page == "catalogue" else 0)
    app.jobs.wait(30)
    designed = {c: int(p.tree.column(c, "minwidth")) for c in p.tree["columns"]}
    _laptop_size(app, p)                                               # the window on a 1366x768 laptop
    assert all(int(p.tree.column(c, "width")) >= designed[c] for c in designed)
    assert p.hsb.winfo_ismapped() and _vsb(p.tree).winfo_ismapped()
    app.geometry(f"{style.px(app, 2400)}x{style.px(app, 800)}")
    for _ in range(4):
        app.update()
    assert not p.hsb.winfo_ismapped()


def test_check2_a_long_library_path_never_widens_the_sidebar(app, tmp_path):
    """Found by Fable check 2's start-narrow test: the sidebar's Library line took a long path's full width."""
    side = app.step_buttons[0].master
    app.prefs["library"] = "W:\\"
    app.show_library()
    for _ in range(3):
        app.update()
    short = side.winfo_reqwidth()
    app.prefs["library"] = "D:\\Astronomy Data\\Shiloh Hill Observatory Library\\" + "x" * 60
    app.show_library()
    for _ in range(3):
        app.update()
    assert side.winfo_reqwidth() == short


def _cols(tree):
    return (("#0",) if "tree" in str(tree.cget("show")) else ()) + tuple(tree["columns"])


@pytest.mark.parametrize("page", ["catalogue", "ingest"])
def test_check3_opened_narrow_the_stretch_columns_give_way_before_any_bar(tmp_path, monkeypatch, page):
    """Fable check 3 S1: opened straight onto a window where the columns fit at their floor but not at full width,
    the stretch columns give way and no sideways bar shows (ttk alone kept them full width and showed a bar)."""
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    a = data_app.App(testing=True)
    try:
        lib = str(tmp_path / "W")
        synth.library(lib)
        a.prefs["library"] = lib
        p = a.catalogue_page if page == "catalogue" else a.ingest_page
        t = p.tree
        design = sum(int(t.column(c, "width")) for c in _cols(t))
        floor = sum(int(t.column(c, "minwidth")) for c in _cols(t))
        a.geometry(f"{style.px(a, 1120)}x{style.px(a, 688)}")
        a.show_page(data_app.PAGES.index("Catalog") if page == "catalogue" else 0)
        assert a.jobs.wait(30)
        for _ in range(4):
            a.update()
        # widen the window so the table sits half way between its floor and its full width
        a.geometry(f"{a.winfo_width() + (floor + design) // 2 - t.winfo_width()}x{a.winfo_height()}")
        for _ in range(4):
            a.update()
        assert floor < t.winfo_width() < design
        assert t.xview() == (0.0, 1.0), t.xview()
        assert p.hsb.winfo_manager() == ""
        assert sum(int(t.column(c, "width")) for c in _cols(t)) < design
    finally:
        try:
            a.destroy()
        except tk.TclError:
            pass


def test_check3_window_is_never_smaller_than_1024_wide_where_the_screen_allows(app):
    """Fable check 2 S-d: the window can't be dragged narrower than 1024 (scaled), or its own width if less."""
    assert app.minsize()[0] == min(app.winfo_width(), style.px(app, 1024)), (app.minsize(), app.winfo_width())


def test_check3_quality_list_narrow_then_wide_gets_its_width_back(app):
    q = app.quality_page
    app.show_page(data_app.QUALITY_PAGE)
    app.geometry(f"{style.px(app, 2400)}x{style.px(app, 900)}")
    for _ in range(4):
        app.update()
    wide = int(q.tree.column("night", "width"))
    app.geometry(f"{style.px(app, 1120)}x{style.px(app, 688)}")
    for _ in range(4):
        app.update()
    assert int(q.tree.column("night", "width")) < wide
    app.geometry(f"{style.px(app, 2400)}x{style.px(app, 900)}")
    for _ in range(4):
        app.update()
    assert int(q.tree.column("night", "width")) == wide
    assert q.tree.xview() == (0.0, 1.0) and q.checks.xview() == (0.0, 1.0)
