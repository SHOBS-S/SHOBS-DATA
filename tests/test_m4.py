"""M4: the ledger (ledger.py, the Catalogue's Sent column and Pending filter, the night page's ledger), on the M3 test
library plus an exoplanet night with an ExoFOP package and an ExoClock file."""
from __future__ import annotations

import csv
import json
import os
import tkinter as tk
from datetime import date, datetime

import pytest

import catalogue
import data_app
import ledger
import settings
from tests.test_m3 import _show, lights, write
from tests.test_m3 import lib as m3_lib          # noqa: F401  (the M3 library fixture)


# ---- ledger.py on its own ----------------------------------------------------------------------------------------------
def _night(tmp_path, work="Exoplanet"):
    folder = str(tmp_path / "night")
    out = os.path.join(folder, "Output")
    files = {"AAVSO report": ["AAVSO_TOI-4427b_01-DEC-2026_SHOBS-P.txt"],
             "ExoFOP package": ["ExoFOP_TOI-4427b_JABA"],
             "ExoClock file": ["ExoClock_TOI-4427b.txt"]}
    kinds = {}
    for k, names in files.items():
        kinds[k] = []
        for nm in names:
            p = os.path.join(out, nm)
            write(os.path.join(p, "x.txt") if k == "ExoFOP package" else p, "x")
            kinds[k].append(p)
    kinds["light curve"] = [os.path.join(out, "lc.csv")]            # not usually sent: no row
    return folder, kinds


def test_rows_found_in_output_are_pending_with_their_usual_place(tmp_path):
    folder, kinds = _night(tmp_path)
    rs = ledger.rows(folder, kinds, [], "Exoplanet")
    assert [r.result for r in rs] == ["AAVSO report", "ExoFOP package", "ExoClock file"]
    assert [r.to for r in rs] == ["AAVSO Exoplanet Database", "ExoFOP", "ExoClock"]
    assert all(r.status == ledger.PENDING and r.there and not r.by_hand for r in rs)
    assert rs[1].file == "Output/ExoFOP_TOI-4427b_JABA"
    assert ledger.rows(folder, {"AAVSO report": kinds["AAVSO report"]}, [], "Variables")[0].to == "AAVSO WebObs"
    assert ledger.sent_words(rs) == "AAVSO pending · ExoFOP pending · ExoClock pending"
    assert ledger.sent_words([]) == "—"


def test_mark_sent_is_kept_in_the_night_folder(tmp_path):
    folder, kinds = _night(tmp_path)
    rs = ledger.rows(folder, kinds, [], "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.SENT, day=date(2026, 12, 2), ref="WebObs 12345",
                  written_by="SHOBS-DATA test")
    data = json.load(open(os.path.join(folder, ledger.LEDGER_FILE), encoding="utf-8"))
    assert data["format"] == 1 and data["written_by"] == "SHOBS-DATA test"
    assert data["rows"] == [{"file": "Output/AAVSO_TOI-4427b_01-DEC-2026_SHOBS-P.txt", "result": "AAVSO report",
                             "status": "sent", "to": "AAVSO Exoplanet Database", "date": "2026-12-02",
                             "ref": "WebObs 12345"}]          # pending rows with nothing said are not stored
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    assert rs[0].status == ledger.SENT and ledger.date_words(rs[0].date) == "2Dec26"
    assert ledger.sent_words(rs) == "AAVSO ✔ · ExoFOP pending · ExoClock pending"
    # not planned: out of Pending and out of the Sent words; back to pending clears when and the reference
    ledger.change(folder, kinds, "Exoplanet", [rs[2].key], ledger.NOT_PLANNED)
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.PENDING)
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    assert [r.status for r in rs] == [ledger.PENDING, ledger.PENDING, ledger.NOT_PLANNED]
    assert rs[0].date == "" and rs[0].ref == ""
    assert ledger.sent_words(rs) == "AAVSO pending · ExoFOP pending"
    # everything back to plain pending: the file goes (like an empty note)
    ledger.change(folder, kinds, "Exoplanet", [rs[2].key], ledger.PENDING)
    assert not os.path.exists(os.path.join(folder, ledger.LEDGER_FILE))


def test_a_sent_result_whose_file_went_stays_and_can_be_removed(tmp_path):
    folder, kinds = _night(tmp_path)
    rs = ledger.rows(folder, kinds, [], "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[2].key], ledger.SENT, day=None)
    kinds.pop("ExoClock file")                                       # the file was renamed or deleted
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    gone = rs[-1]
    assert gone.result == "ExoClock file" and not gone.there and gone.status == ledger.SENT and gone.date == ""
    # a result still in Output is never removed (it would only come back); the gone one is
    left = ledger.remove(folder, kinds, "Exoplanet", [rs[0].key, gone.key])
    assert [r.result for r in left] == ["AAVSO report", "ExoFOP package"]
    assert not os.path.exists(os.path.join(folder, ledger.LEDGER_FILE))


def test_rows_added_by_hand(tmp_path):
    folder, kinds = _night(tmp_path, "Variables")
    rs = ledger.add(folder, kinds, "Variables", "  Times of maximum ", to="AAVSO campaign team",
                    status=ledger.SENT, day=date(2026, 12, 1), ref="emailed Dr. Hintz")
    hand = rs[-1]
    assert hand.by_hand and hand.result == "Times of maximum" and hand.key.startswith("id:")
    assert ledger.sent_words(rs).endswith("campaign ✔")
    ledger.change(folder, kinds, "Variables", [hand.key], ledger.PENDING)
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Variables")
    assert rs[-1].status == ledger.PENDING and rs[-1].by_hand        # a pending hand row is kept
    with pytest.raises(ValueError):
        ledger.add(folder, kinds, "Variables", "   ")
    left = ledger.remove(folder, kinds, "Variables", [rs[-1].key])
    assert not any(r.by_hand for r in left)


def test_a_damaged_or_newer_ledger_is_never_read_as_empty(tmp_path):
    folder, kinds = _night(tmp_path)
    p = os.path.join(folder, ledger.LEDGER_FILE)
    write(p, "{not json")
    with pytest.raises(ledger.Unreadable):
        ledger.read(folder)
    with pytest.raises(ledger.Unreadable):                           # change reads first: nothing is written over
        ledger.change(folder, kinds, "Exoplanet", ["output/exoclock_toi-4427b.txt"], ledger.SENT)
    assert open(p).read() == "{not json"
    write(p, json.dumps({"format": 99, "rows": []}))
    with pytest.raises(ledger.Unreadable):
        ledger.read(folder)
    write(p, json.dumps({"format": 1, "rows": [{"status": "lost"}, {"status": "sent"}, "x",
                                               {"status": "sent", "file": "Output/a.txt", "date": "2 Dec"}]}))
    assert ledger.read(folder) == [{"status": "sent", "file": "Output/a.txt"}]        # odd rows and dates dropped


def test_ledger_dialog_problems():
    today = date(2026, 12, 3)
    assert data_app.ledger_problem("", "", True, today).startswith("Give the row a name")
    assert data_app.ledger_problem("", "", False, today) == ""
    assert "not a date" in data_app.ledger_problem("x", "2 Decc", True, today)
    assert data_app.ledger_problem("x", "4Dec26", True, today).startswith("That date is still to come")
    assert data_app.ledger_problem("x", "2026-12-02", True, today) == ""


# ---- the catalogue ---------------------------------------------------------------------------------------------------
@pytest.fixture
def lib(m3_lib):                                # noqa: F811
    e = os.path.join(m3_lib, "Exoplanet", "TOI-4427 b", "1Dec26")
    lights(os.path.join(e, "Lights"), 2, "TOI-4427 b", when=datetime(2026, 12, 2, 2, 0), exptime=120)
    write(os.path.join(e, "Output", "AAVSO_TOI-4427b_01-DEC-2026_SHOBS-P.txt"), "#\n")
    write(os.path.join(e, "Output", "ExoClock_TOI-4427b_01-DEC-2026.txt"), "x\n")
    write(os.path.join(e, "Output", "ExoClock_info.txt"), "x\n")                  # not a result
    write(os.path.join(e, "Output", "TOI-4427b_2026_JABA_SHOBS-P", "plot.png"), "x")
    return m3_lib


def _find(cat, target, label=None):
    return next(n for n in cat.nights if n.target == target and (label is None or n.night_label == label))


def test_catalogue_pending_filter_summary_and_csv(lib, tmp_path):
    cat = catalogue.read(lib)
    toi = _find(cat, "TOI-4427 b")
    assert [r.result for r in catalogue.ledger_rows(toi)] == ["AAVSO report", "ExoFOP package", "ExoClock file"]
    assert catalogue.sent_words(toi) == "AAVSO pending · ExoFOP pending · ExoClock pending"
    hd = _find(cat, "HD219134", "30Nov26")
    assert [r.name for r in catalogue.ledger_rows(hd)] == ["AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P.txt"]   # the
    # whole-series report goes with the series, not the night
    pend = catalogue.select(cat, results="Pending (not sent yet)")
    assert {n.target for n in pend} == {"TOI-4427 b", "HD219134", "BL Cam"}
    assert "with results not sent yet" in catalogue.summary(cat, cat.nights)
    rs = catalogue.ledger_rows(toi)
    ledger.change(toi.folder, catalogue.result_kinds(toi), toi.work, [r.key for r in rs], ledger.SENT)
    cat = catalogue.read(lib)                                        # read back from the night folder
    toi = _find(cat, "TOI-4427 b")
    assert not catalogue.is_pending(toi) and catalogue.sent_words(toi) == "AAVSO ✔ · ExoFOP ✔ · ExoClock ✔"
    assert toi not in catalogue.select(cat, results="Pending (not sent yet)")
    out = str(tmp_path / "c.csv")
    catalogue.export_csv(out, cat.nights)
    rows = list(csv.DictReader(open(out, encoding="utf-8-sig")))
    assert next(r for r in rows if r["Target"] == "TOI-4427 b")["Sent"] == "AAVSO ✔ · ExoFOP ✔ · ExoClock ✔"
    # a damaged ledger: said so, never counted as pending or sent
    write(os.path.join(toi.folder, ledger.LEDGER_FILE), "{")
    toi = _find(catalogue.read(lib), "TOI-4427 b")
    assert toi.ledger_problem and catalogue.sent_words(toi).startswith("⚠")


# ---- the page --------------------------------------------------------------------------------------------------------
@pytest.fixture
def app(lib):
    settings.save({**settings.DEFAULTS, "library": lib})
    a = data_app.App(testing=True)
    a.update()
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


def _open(app, cp, target, label=None):
    iid = next(i for i, n in cp.rows.items() if n.target == target and (label is None or n.night_label == label))
    cp.tree.selection_set(iid)
    app.update()
    cp.open_night()
    return cp.night


def test_sent_column_and_pending_filter_on_the_page(app):
    cp = _show(app)
    vals = {cp.tree.item(i, "values")[0]: cp.tree.item(i, "values") for i in cp.rows}
    assert vals["TOI-4427 b"][data_app.CAT_COLS.index("sent")] == "AAVSO pending · ExoFOP pending · ExoClock pending"
    head = cp.tree.item(cp.tree.get_children()[0], "values")
    assert head[data_app.CAT_COLS.index("sent")] == "2 pending"        # TOI-4427 b and HD219134 (Ouput)
    assert "with results not sent yet" in app.status_var.get()
    cp.results.set("Pending (not sent yet)")
    assert {n.target for n in cp.rows.values()} == {"TOI-4427 b", "HD219134", "BL Cam"}


def test_night_page_ledger(app):
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    lt = cp.ledger_tree
    assert [lt.item(i, "values")[0] for i in lt.get_children()] == ["AAVSO report", "ExoFOP package",
                                                                      "ExoClock file"]
    assert "3 results pending" in app.status_var.get()
    app.refresh_gates()
    assert cp.ledger_tree.selection() == ()
    # nothing selected: every row button greyed with its reason; Add a row is live
    buttons = {b.cget("text"): b for b in cp.ledger_box.winfo_children()[-1].winfo_children()}
    for words in ("Mark sent…", "Not planned", "Pending again", "Remove row"):
        assert buttons[words].instate(["disabled"]), words
    assert not buttons["Add a row…"].instate(["disabled"])
    # Mark sent… on the AAVSO row: where, when, a reference
    first = lt.get_children()[0]
    lt.selection_set(first)
    app.update()
    app.refresh_gates()
    assert not buttons["Mark sent…"].instate(["disabled"]) and buttons["Pending again"].instate(["disabled"])
    app.answers = [{"day": "2Dec26", "ref": "WebObs 4711"}]
    cp.mark_sent()
    stored = ledger.read(n.folder)
    assert stored[0]["status"] == "sent" and stored[0]["date"] == "2026-12-02" and stored[0]["ref"] == "WebObs 4711"
    assert lt.item(lt.get_children()[0], "values")[3] == "✔ Sent" and lt.selection() == (lt.get_children()[0],)
    assert "2 results pending (ExoClock, ExoFOP)" in app.status_var.get()
    # a bad date: OK would be greyed, nothing written
    app.answers = [{"day": "yesterday"}]
    cp.mark_sent()
    assert ledger.read(n.folder)[0]["date"] == "2026-12-02"
    # Not planned on the ExoClock row, then Pending again
    lt.selection_set(lt.get_children()[2])
    app.update()
    cp.set_status_of(ledger.NOT_PLANNED)
    assert lt.item(lt.get_children()[2], "values")[3] == "Not planned"
    app.refresh_gates()
    assert buttons["Not planned"].instate(["disabled"]) and "already" in cp.status_why(ledger.NOT_PLANNED)
    # a result still in Output can't be removed
    assert buttons["Remove row"].instate(["disabled"]) and "Not planned" in cp.remove_why()
    # Add a row… then remove it (asked first; Keep keeps it)
    app.answers = [{"name": "Transit time", "to": "Exoplanet Watch", "status": ledger.SENT, "day": "",
                    "ref": "via EXOTIC"}]
    cp.add_row()
    last = lt.get_children()[-1]
    assert lt.item(last, "values")[:4] == ("Transit time", "(added by hand)", "Exoplanet Watch", "✔ Sent")
    assert lt.item(last, "values")[4] == "not known"
    lt.selection_set(last)
    app.update()
    app.answers = ["keep"]
    cp.remove_rows()
    assert len(lt.get_children()) == 4
    app.answers = ["remove"]
    cp.remove_rows()
    assert len(lt.get_children()) == 3 and app.asked[-1][0] == "Remove from the ledger?"
    # back to the list: the Sent column shows the change
    cp.back()
    vals = {cp.tree.item(i, "values")[0]: cp.tree.item(i, "values") for i in cp.rows}
    assert vals["TOI-4427 b"][data_app.CAT_COLS.index("sent")] == "AAVSO ✔ · ExoFOP pending"


def test_mark_pending_as_sent_from_the_list(app):
    cp = _show(app)
    cp.group.set("target")
    head = next(i for i in cp.tree.get_children() if cp.tree.item(i, "values")[0] == "HD219134")
    cp.tree.selection_set(head)
    app.update()
    app.refresh_gates()
    assert not cp.mark_list_button.instate(["disabled"])
    app.answers = [None]                                              # Cancel: nothing written
    cp.mark_list_sent()
    assert all(catalogue.is_pending(n) for n in cp.list_targets() if n.reduced)
    app.answers = [{"day": "", "ref": "sent before the ledger"}]
    cp.mark_list_sent()
    for n in cp.cat.nights:
        if n.target == "HD219134":
            assert not catalogue.is_pending(n)
            for r in catalogue.ledger_rows(n):
                assert r.to == "AAVSO WebObs" and r.date == "" and r.ref == "sent before the ledger"
    assert app.status_var.get().startswith("Marked 2 results sent (")
    app.refresh_gates()
    assert cp.mark_list_button.instate(["disabled"]) and cp.mark_list_why().startswith("Nothing pending")


def test_a_damaged_ledger_greys_the_buttons_and_is_left_alone(app):
    cat = catalogue.read(app.prefs["library"])
    folder = _find(cat, "TOI-4427 b").folder
    p = os.path.join(folder, ledger.LEDGER_FILE)
    write(p, "{oops")
    cp = _show(app)
    _open(app, cp, "TOI-4427 b")
    assert cp.ledger_hint.get().startswith("⚠") and cp.ledger_hint_label.cget("style") == "Warn.TLabel"
    assert cp.add_why().startswith("The night's ledger file can't be read")
    app.refresh_gates()
    buttons = {b.cget("text"): b for b in cp.ledger_box.winfo_children()[-1].winfo_children()}
    assert all(b.instate(["disabled"]) for b in buttons.values())
    assert open(p).read() == "{oops"
    cp.back()
    assert "⚠ Its ledger file can't be read." not in app.status_var.get()    # the list's own summary shows instead


def test_a_cut_off_cell_shows_its_whole_text_on_hover(app):
    cp = _show(app)
    _open(app, cp, "TOI-4427 b")
    lt = cp.ledger_tree
    lt.column("to", width=40)
    app.update()
    row = lt.get_children()[0]
    x, y, w, h = lt.bbox(row, "to")
    from style import HeadingTips
    ht = HeadingTips(lt, {}, cells=True)
    assert ht.cut_cell_at(x + 5, y + h // 2) == (row, "to", "AAVSO Exoplanet Database")
    lt.column("to", width=400)
    app.update()
    x, y, w, h = lt.bbox(row, "to")
    assert ht.cut_cell_at(x + 5, y + h // 2) is None                  # fits: no tip


def test_an_exofop_zip_and_its_unzipped_folder_are_one_package(lib):
    """Found on W: (3 Dec 2026): TOI-2046b_…_JABA_SHOBS-P.zip beside its unzipped folder counted twice, and a zip in
    a re-run's sub-folder was named after that sub-folder."""
    out = os.path.join(lib, "Exoplanet", "TOI-4427 b", "1Dec26", "Output")
    write(os.path.join(out, "TOI-4427b_2026_JABA_SHOBS-P.zip"), "zip")              # beside its folder (fixture)
    write(os.path.join(out, "Rerun with 90s no flats", "TOI-4427b_2026_JABA_SHOBS-P_2.zip"), "zip")
    write(os.path.join(out, "Rerun with 90s no flats", "notes.txt"), "x")
    n = _find(catalogue.read(lib), "TOI-4427 b")
    pk = catalogue.result_kinds(n)["ExoFOP package"]
    assert [os.path.relpath(p, out).replace("\\", "/") for p in pk] == [
        "Rerun with 90s no flats/TOI-4427b_2026_JABA_SHOBS-P_2.zip", "TOI-4427b_2026_JABA_SHOBS-P.zip"]
    assert catalogue.results_words(n).startswith("AAVSO report, 2 ExoFOP packages")
    shown = [r.shown for r in catalogue.ledger_rows(n) if r.result == "ExoFOP package"]
    assert shown == ["Rerun with 90s no flats/TOI-4427b_2026_JABA_SHOBS-P_2.zip", "TOI-4427b_2026_JABA_SHOBS-P.zip"]
