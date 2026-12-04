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


# ---- ledger.py on its own --------------------------------------------------------------------------------------------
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
    # a newer format with rows: never written over by change, add or remove
    newer = json.dumps({"format": 2, "rows": [{"status": "sent", "file": "Output/ExoClock_TOI-4427b.txt"}]})
    write(p, newer)
    for fn in (lambda: ledger.change(folder, kinds, "Exoplanet", ["output/exoclock_toi-4427b.txt"], ledger.PENDING),
               lambda: ledger.add(folder, kinds, "Exoplanet", "x"),
               lambda: ledger.remove(folder, kinds, "Exoplanet", ["output/exoclock_toi-4427b.txt"])):
        with pytest.raises(ledger.Unreadable):
            fn()
        assert open(p).read() == newer
    for fmt in (2.0, "2", "1", True):
        write(p, json.dumps({"format": fmt, "rows": []}))
        with pytest.raises(ledger.Unreadable):
            ledger.read(folder)
    write(p, "[" * 100000)                                           # nested deep enough to blow the parser's stack
    with pytest.raises(ledger.Unreadable):
        ledger.read(folder)


@pytest.mark.parametrize("row, why", [
    ({"status": "Sent", "file": "Output/a.txt"}, "status 'Sent'"),          # a hand edit with a capital S
    ({"status": "sent", "file": "Output/a.txt", "date": "12/1/2026"}, "date '12/1/2026'"),
    ({"status": "sent"}, "neither a file nor a row id"),
    ("x", "is not a row"),
    ({"status": "sent", "file": 7}, "file 7, not text"),
    ({"status": "sent", "file": "Output/a.txt", "_extra": "my note"}, "'_extra'"),       # check 2, S1
    ({"status": "sent", "file": "Output/a.txt", "_extra": 5}, "'_extra'"),
    ({"status": "sent", "file": "Output/a.txt", "_extra": {"status": "Sent!"}}, "'_extra'"),
    ({"status": "sent", "file": "Output/a.txt", "id": "h1"}, "both a file and a row id"),  # check 2, N8
])
def test_a_row_that_cannot_be_understood_leaves_the_whole_file_alone(tmp_path, row, why):
    """Review M2: such a row used to be dropped silently and lost at the next write."""
    folder, kinds = _night(tmp_path)
    p = os.path.join(folder, ledger.LEDGER_FILE)
    text = json.dumps({"format": 1, "rows": [{"status": "sent", "file": "Output/ExoClock_TOI-4427b.txt",
                                              "ref": "important"}, row]})
    write(p, text)
    with pytest.raises(ledger.Unreadable, match="row 2") as e:
        ledger.read(folder)
    assert why in str(e.value)
    with pytest.raises(ledger.Unreadable):
        ledger.change(folder, kinds, "Exoplanet", ["output/aavso_toi-4427b_01-dec-2026_shobs-p.txt"], ledger.SENT)
    assert open(p).read() == text


def test_keys_it_does_not_know_are_kept_and_repeated_rows_refused(tmp_path):
    folder, kinds = _night(tmp_path)
    p = os.path.join(folder, ledger.LEDGER_FILE)
    write(p, json.dumps({"format": 1, "rows": [
        {"status": "pending", "file": "Output/ExoClock_TOI-4427b.txt", "note": "kept by a later version"},
        {"status": "sent", "id": "h1", "result": "Times", "colour": "blue"}]}))
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.SENT)       # an unrelated change
    rows = json.load(open(p))["rows"]
    assert {"note": "kept by a later version"}.items() <= next(r for r in rows if r.get("file", "").startswith(
        "Output/ExoClock")).items()
    assert next(r for r in rows if r.get("id") == "h1")["colour"] == "blue"
    write(p, json.dumps({"format": 1, "rows": [{"status": "sent", "file": "Output/a.txt"},
                                               {"status": "pending", "file": "output\\A.TXT"}]}))
    with pytest.raises(ledger.Unreadable, match="repeats"):
        ledger.read(folder)


def test_stored_keys_match_by_case_and_slash(tmp_path):
    folder, kinds = _night(tmp_path)
    write(os.path.join(folder, ledger.LEDGER_FILE), json.dumps({"format": 1, "rows": [
        {"status": "sent", "file": "OUTPUT\\aavso_toi-4427B_01-DEC-2026_SHOBS-P.TXT", "date": "2026-12-02"}]}))
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    assert rs[0].status == ledger.SENT and rs[0].there and len(rs) == 3       # no '(gone)' copy


def test_an_exofop_package_keeps_its_row_when_zipped_or_unzipped(tmp_path):
    """Review M3: X marked sent, then X.zip appears beside it (or the zip is deleted after the upload)."""
    folder, kinds = _night(tmp_path)
    pkg = kinds["ExoFOP package"][0]
    rs = ledger.rows(folder, kinds, [], "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[1].key], ledger.SENT, ref="TAG 1")
    zipped = dict(kinds, **{"ExoFOP package": [pkg + ".zip"]})               # the zip is what catalogue now finds
    rs = ledger.rows(folder, zipped, ledger.read(folder), "Exoplanet")
    assert [(r.name, r.status, r.there) for r in rs if r.result == "ExoFOP package"] == [
        ("ExoFOP_TOI-4427b_JABA.zip", ledger.SENT, True)]
    ledger.change(folder, zipped, "Exoplanet", [rs[0].key], ledger.SENT, day=date(2026, 12, 1))   # stored as the zip
    assert any(e["file"].endswith(".zip") for e in ledger.read(folder))
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")         # zip deleted after upload
    assert [(r.name, r.status, r.ref) for r in rs if r.result == "ExoFOP package"] == [
        ("ExoFOP_TOI-4427b_JABA", ledger.SENT, "TAG 1")]


def test_a_dropped_drive_is_never_no_ledger_yet(tmp_path):
    """Review S9: the night folder can't be reached → Unreadable, so nothing is written in its place."""
    with pytest.raises(ledger.Unreadable, match="can't be reached"):
        ledger.read(str(tmp_path / "gone"))


def test_a_failed_write_keeps_the_old_file_and_leaves_no_temp(tmp_path, monkeypatch):
    folder, kinds = _night(tmp_path)
    rs = ledger.rows(folder, kinds, [], "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.SENT, ref="first")
    before = open(os.path.join(folder, ledger.LEDGER_FILE)).read()

    def boom(*_a):
        raise OSError("disk full")
    monkeypatch.setattr(ledger.os, "replace", boom)
    with pytest.raises(OSError):
        ledger.change(folder, kinds, "Exoplanet", [rs[1].key], ledger.SENT)
    assert open(os.path.join(folder, ledger.LEDGER_FILE)).read() == before
    assert [x for x in os.listdir(folder) if x.endswith(".tmp")] == []


def test_a_hand_renamed_ledger_file_is_still_the_ledger(tmp_path):
    folder, kinds = _night(tmp_path)
    write(os.path.join(folder, "Night_Ledger.json"), json.dumps({"format": 1, "rows": [
        {"status": "sent", "file": "Output/ExoClock_TOI-4427b.txt"}]}))
    assert ledger.read(folder)[0]["status"] == "sent"
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.SENT)
    assert sorted(x for x in os.listdir(folder) if x.lower() == ledger.LEDGER_FILE) == ["Night_Ledger.json"]


def test_not_planned_drops_the_date_keeps_the_note_and_rename_follows(tmp_path):
    folder, kinds = _night(tmp_path)
    rs = ledger.rows(folder, kinds, [], "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.SENT, day=date(2026, 12, 2), ref="WebObs 1")
    rs = ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.NOT_PLANNED)
    assert (rs[0].status, rs[0].date, rs[0].ref) == (ledger.NOT_PLANNED, "", "WebObs 1")
    # the results folder renamed (Ouput → Output by the app): its rows follow it
    assert ledger.rename_folder(folder, "output", "Results") == 1
    assert ledger.read(folder)[0]["file"].startswith("Results/")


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
    app.update()
    assert app.status_var.get().startswith("Catalogue:")                 # the list's own summary, which counts it
    assert "⚠ 1 night with a ledger file that can't be read" in app.status_var.get()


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
    import style
    lt.column("to", width=style.px(app, 400))                         # (scaled: at 200 % 400 px did not hold it)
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
    shown = [r.shown() for r in catalogue.ledger_rows(n) if r.result == "ExoFOP package"]
    assert shown == ["Rerun with 90s no flats/TOI-4427b_2026_JABA_SHOBS-P_2.zip", "TOI-4427b_2026_JABA_SHOBS-P.zip"]
    assert catalogue.ledger_rows(n)[1].shown(True) == "Output/Rerun with 90s no flats/TOI-4427b_2026_JABA_SHOBS-P_2.zip"


def test_exofop_files_in_a_rerun_folder_are_one_package_and_a_nested_package_counts(lib):
    """Review S8: loose ExoFOP_ files in a re-run sub-folder are that folder's one package; a package folder inside
    a re-run folder counts too."""
    out = os.path.join(lib, "Exoplanet", "TOI-4427 b", "1Dec26", "Output")
    for x in ("ExoFOP_measurements.tbl", "ExoFOP_lightcurve.png", "ExoFOP_notes.txt"):
        write(os.path.join(out, "Rerun", x), "x")
    write(os.path.join(out, "Rerun2", "TOI-4427b_2026_JABA_SHOBS-P", "plot.png"), "x")
    n = _find(catalogue.read(lib), "TOI-4427 b")
    pk = [os.path.relpath(p, out).replace("\\", "/") for p in catalogue.result_kinds(n)["ExoFOP package"]]
    assert pk == ["Rerun", "Rerun2/TOI-4427b_2026_JABA_SHOBS-P", "TOI-4427b_2026_JABA_SHOBS-P"]


# ---- review fixes on the page (Fable, 3 Dec 2026) --------------------------------------------------------------------
def _ledger_buttons(cp):
    return {b.cget("text"): b for b in cp.ledger_box.winfo_children()[-1].winfo_children()}


def test_rename_ouput_keeps_the_ledger(app):
    """Review M1: the app's own Rename Ouput → Output used to leave every ledger row behind as '(gone)'."""
    cp = _show(app)
    n = _open(app, cp, "HD219134", "1Dec26")
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()
    app.answers = [{"day": "2Dec26", "ref": "WebObs 99"}]
    cp.mark_sent()
    assert ledger.read(n.folder)[0]["file"].startswith("Ouput/")
    app.answers = ["yes"]
    cp.rename()
    assert app.jobs.wait(60)
    app.update()
    assert ledger.read(n.folder)[0]["file"].startswith("Output/")
    n = cp.night
    assert [(r.status, r.there) for r in catalogue.ledger_rows(n)] == [(ledger.SENT, True)]
    assert not catalogue.is_pending(n)


def test_status_line_after_a_mark_is_not_overwritten(app):
    """Review S2: the refilled list re-selects the heading; its line must not replace 'Marked N results sent'."""
    cp = _show(app)
    cp.group.set("target")
    head = next(i for i in cp.tree.get_children() if cp.tree.item(i, "values")[0] == "TOI-4427 b")
    cp.tree.selection_set(head)
    app.update()
    app.answers = [{}]
    cp.mark_list_sent()
    for _ in range(5):
        app.update()
    assert app.status_var.get().startswith("Marked 3 results sent (")
    assert cp.tree.item(cp.tree.selection()[0], "values")[0] == "TOI-4427 b"     # the heading stays selected
    # a real click on another row still puts its line on the status bar
    other = next(i for i, n in cp.rows.items() if n.target == "BL Cam")
    cp.tree.selection_set(other)
    app.update()
    assert app.status_var.get().startswith("BL Cam,")


def test_unreadable_ledgers_are_not_pending_and_say_why(app):
    """Review S1."""
    lib = app.prefs["library"]
    toi = _find(catalogue.read(lib), "TOI-4427 b")
    write(os.path.join(toi.folder, ledger.LEDGER_FILE), "{")
    cp = _show(app)
    toi = next(n for n in cp.cat.nights if n.target == "TOI-4427 b")
    assert not catalogue.is_pending(toi)
    assert "⚠ 1 night with a ledger file that can't be read" in catalogue.summary(cp.cat, cp.cat.nights)
    cp.results.set("Pending (not sent yet)")
    assert "TOI-4427 b" not in {n.target for n in cp.rows.values()}
    cp.results.set("Any")
    cp.group.set("target")
    head = next(i for i in cp.tree.get_children() if cp.tree.item(i, "values")[0] == "TOI-4427 b")
    cp.tree.selection_set(head)
    app.update()
    assert "can't be read" in cp.mark_list_why()


def test_a_read_finishing_after_a_click_shows_the_file(app):
    """Review S3: the open night's ledger is read from its file when a library read lands."""
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    stale = catalogue.read(app.prefs["library"])                    # read before the click
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()
    app.answers = [{"day": ""}]
    cp.mark_sent()
    cp.read_done(stale, None)
    assert cp.night.ledger and catalogue.ledger_rows(cp.night)[0].status == ledger.SENT
    assert ledger.read(n.folder)[0]["status"] == "sent"


def test_a_ledger_damaged_after_the_read_greys_the_buttons(app):
    """Review S4."""
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    write(os.path.join(n.folder, ledger.LEDGER_FILE), "{x")
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[2])
    app.update()
    cp.set_status_of(ledger.NOT_PLANNED)
    assert app.status_var.get().startswith("⚠ The night's ledger file can't be read, so nothing was written")
    assert n.ledger_problem and cp.ledger_hint.get().startswith("⚠")
    app.refresh_gates()
    assert all(b.instate(["disabled"]) for b in _ledger_buttons(cp).values())
    assert open(os.path.join(n.folder, ledger.LEDGER_FILE)).read() == "{x"


def test_mark_sent_one_row_and_several(app):
    """Review S5 and N4: one row shows what it says and what you leave is what it says; several rows keep each own
    date and reference when the box is empty."""
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    lt = cp.ledger_tree
    kids = lt.get_children()
    lt.selection_set(kids[0])
    app.update()
    app.answers = [{"day": "", "ref": "WebObs 1"}]                  # sent, date not known
    cp.mark_sent()
    lt.selection_set(lt.get_children()[0])
    app.update()
    app.answers = [{"ref": "WebObs 1b"}]                             # again: the date box shows '' (not today)
    cp.mark_sent()
    r0 = catalogue.ledger_rows(n)[0]
    assert (r0.date, r0.ref) == ("", "WebObs 1b")
    lt.selection_set(lt.get_children()[1])
    app.update()
    app.answers = [{"day": "1Dec26", "ref": "TAG 7"}]
    cp.mark_sent()
    lt.selection_set(lt.get_children()[:2])                          # both: empty boxes keep each row's own
    app.update()
    app.answers = [{}]
    cp.mark_sent()
    rs = catalogue.ledger_rows(n)
    assert [(r.date, r.ref) for r in rs[:2]] == [("", "WebObs 1b"), ("2026-12-01", "TAG 7")]
    lt.selection_set(lt.get_children()[1])
    app.update()
    app.answers = [{"to": ""}]                       # one row: an emptied place is the result's usual one
    cp.mark_sent()
    assert catalogue.ledger_rows(n)[1].to == "ExoFOP"
    app.answers = [{"name": "Times", "to": "AAVSO campaign team"}]
    cp.add_row()
    lt.selection_set(lt.get_children()[-1])
    app.update()
    app.answers = [{"to": ""}]                       # a hand row has no usual place: emptied is empty
    cp.mark_sent()
    assert catalogue.ledger_rows(n)[-1].to == ""


def test_status_line_of_a_night_not_reduced(app):
    """Review S7."""
    cp = _show(app)
    _open(app, cp, "WASP-50 b")
    assert app.status_var.get().endswith("not reduced yet.")
    app.answers = [{"name": "Data asked of Joanna", "status": ledger.PENDING}]
    cp.add_row()
    cp.show_night(cp.night)
    assert app.status_var.get().endswith("not reduced yet. 1 result pending (Data asked of Joanna).")


def _drive_dialog(app, steps):
    """Run the real ledger dialog (app.answers None) and act on it once it is up."""
    app.answers = None
    done = {}

    def act():
        tops = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
        if not tops:
            app.after(50, act)
            return
        w = tops[-1]                          # check 6 S4: no window manager here, so give the dialog the focus
        w.focus_lastfor().focus_force()       # (else a generated key can go nowhere and wait_window never ends)
        w.update()
        steps(w, done)
    app.after(100, act)
    return done


def _widgets(w, kind):
    out, todo = [], [w]
    while todo:
        x = todo.pop()
        todo.extend(x.winfo_children())
        if isinstance(x, kind):
            out.append(x)
    return out


def test_the_real_dialog(app):
    """Review S6, N1, N2: Enter on Cancel cancels; no name warning at the start; the date only counts for Sent."""
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    from tkinter import ttk

    def enter_on_cancel(w, done):
        warn = [lb for lb in _widgets(w, ttk.Label) if str(lb.cget("style")) == "Warn.TLabel"]
        done["warn"] = warn[0].cget("text") if warn else None
        entries = _widgets(w, ttk.Entry)
        name = next(e for e in entries if not isinstance(e, ttk.Combobox) and e.winfo_manager() == "grid"
                    and int(e.grid_info()["row"]) == 0)
        name.insert(0, "Times of maximum")
        green = next(b for b in _widgets(w, ttk.Button) if b.cget("text") == "Add the row")
        done["green_live"] = not green.instate(["disabled"])
        pending = next(r for r in _widgets(w, ttk.Radiobutton) if r.cget("text") == "Pending")
        pending.invoke()
        day = next(e for e in entries if str(e.cget("width")) == "12")
        done["day_off"] = day.instate(["disabled"])
        cancel = next(b for b in _widgets(w, ttk.Button) if b.cget("text") == "Cancel")
        cancel.focus_set()
        cancel.event_generate("<Return>")
    done = _drive_dialog(app, enter_on_cancel)
    cp.add_row()
    assert done == {"warn": "", "green_live": True, "day_off": True}
    assert not any(r.by_hand for r in catalogue.ledger_rows(n))          # cancelled: nothing added

    def bad_date_then_escape(w, done):
        day = next(e for e in _widgets(w, ttk.Entry) if str(e.cget("width")) == "12")
        day.delete(0, tk.END)
        day.insert(0, "tomorrow-ish")
        w.update()
        green = next(b for b in _widgets(w, ttk.Button) if b.cget("text") == "Mark sent")
        done["greyed"] = green.instate(["disabled"])
        day.focus_force()                     # no window manager: focus follows the pointer, which may be
        w.update()                            # off the dialog on a big virtual screen (the key went nowhere)
        day.event_generate("<Escape>")        # the dialog's own Escape binding fires from any child
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()
    done = _drive_dialog(app, bad_date_then_escape)
    cp.mark_sent()
    assert done == {"greyed": True} and catalogue.ledger_rows(n)[0].status == ledger.PENDING


def test_double_click_on_a_heading_does_nothing(app):
    """Review N9: resizing a column (double-click on its heading) never opens a dialog or a night."""
    cp = _show(app)
    _open(app, cp, "TOI-4427 b")
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()
    from types import SimpleNamespace as At
    app.answers = []
    cp.on_ledger_double(At(x=5, y=5))                                  # the heading row
    assert app.asked == []
    x, y, _w, h = lt.bbox(lt.get_children()[0], "result")
    app.answers = [None]
    cp.on_ledger_double(At(x=x + 3, y=y + h // 2))
    assert app.asked and app.asked[-1][0] == "Mark sent"
    cp.back()
    app.update()
    shown = cp.night
    cp.on_list_double(At(x=5, y=5))                                    # the list's heading row: nothing opens
    assert cp.night is shown is None


def test_two_results_folders_show_which(app):
    """Review N14."""
    lib = app.prefs["library"]
    toi = _find(catalogue.read(lib), "TOI-4427 b")
    write(os.path.join(toi.folder, "Results", "AAVSO_TOI-4427b_01-DEC-2026_SHOBS-P.txt"), "#\n")
    cp = _show(app)
    _open(app, cp, "TOI-4427 b")
    files = [cp.ledger_tree.item(i, "values")[1] for i in cp.ledger_tree.get_children()]
    assert "Output/AAVSO_TOI-4427b_01-DEC-2026_SHOBS-P.txt" in files
    assert "Results/AAVSO_TOI-4427b_01-DEC-2026_SHOBS-P.txt" in files



# ---- Fable check 2 (3 Dec 2026) ----------------------------------------------------------------------------------------
def test_rename_onto_a_row_already_there_keeps_one(tmp_path):
    """Check 2, S2: Ouput/x and a left-over Output/x both stored: the moved row wins and the file reads back."""
    folder, kinds = _night(tmp_path)
    write(os.path.join(folder, ledger.LEDGER_FILE), json.dumps({"format": 1, "rows": [
        {"status": "sent", "file": "Output/AAVSO_x.txt", "ref": "old"},
        {"status": "sent", "file": "Ouput/AAVSO_x.txt", "ref": "WebObs 1"}]}))
    assert ledger.rename_folder(folder, "Ouput", "Output") == 1
    assert ledger.read(folder) == [{"status": "sent", "file": "Output/AAVSO_x.txt", "ref": "WebObs 1"}]
    with pytest.raises(ValueError):                                   # no path can write two rows for one file
        ledger.write(folder, [{"status": "sent", "file": "Output/a.txt"}, {"status": "sent", "file": "output/A.txt"}])
    assert ledger.read(folder)[0]["ref"] == "WebObs 1"


def test_keys_beside_the_rows_are_kept(tmp_path):
    """Check 2, N3."""
    folder, kinds = _night(tmp_path)
    p = os.path.join(folder, ledger.LEDGER_FILE)
    write(p, json.dumps({"format": 1, "comment": "kept", "rows": [{"status": "sent", "file": "Output/z.txt"}]}))
    rs = ledger.rows(folder, kinds, ledger.read(folder), "Exoplanet")
    ledger.change(folder, kinds, "Exoplanet", [rs[0].key], ledger.SENT)
    assert json.load(open(p))["comment"] == "kept"


def test_a_click_during_the_read_after_rename_acts_on_the_new_rows(app):
    """Check 2, S3: after Rename the open night names Output/ at once."""
    cp = _show(app)
    n = _open(app, cp, "HD219134", "1Dec26")
    app.answers = ["yes"]
    cp.rename()                                                       # the read starts; the page already follows
    assert cp.night.outputs[0].name == "Output" and catalogue.ledger_rows(cp.night)[0].file.startswith("Output/")
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()
    cp.set_status_of(ledger.NOT_PLANNED)
    assert app.jobs.wait(60)
    app.update()
    rs = catalogue.ledger_rows(cp.night)
    assert [(r.status, r.there) for r in rs] == [(ledger.NOT_PLANNED, True)]
    assert all(e["file"].startswith("Output/") for e in ledger.read(n.folder))


def test_a_click_then_back_before_the_read_lands(app):
    """Check 2, S4: the list's Sent column shows the file once the read lands."""
    cp = _show(app)
    _open(app, cp, "TOI-4427 b")
    stale = catalogue.read(app.prefs["library"])
    real = type(app.jobs).busy
    try:
        type(app.jobs).busy = property(lambda self: True)            # a read is running
        lt = cp.ledger_tree
        lt.selection_set(lt.get_children()[0])
        app.update()
        app.answers = [{"day": ""}]
        cp.mark_sent()
    finally:
        type(app.jobs).busy = real
    cp.back()
    cp.read_done(stale, None)
    toi = next(n for n in cp.cat.nights if n.target == "TOI-4427 b")
    assert catalogue.sent_words(toi).startswith("AAVSO ✔")


def test_mark_pending_as_sent_marks_only_what_was_shown_and_says_what_failed(app):
    """Check 2, S5 and N4, N6; S12: the failure branch."""
    cp = _show(app)
    cp.group.set("target")
    toi = next(n for n in cp.cat.nights if n.target == "TOI-4427 b")
    ledger.add(toi.folder, catalogue.result_kinds(toi), toi.work, "Times of minimum (not sent yet!)")   # unseen
    head = next(i for i in cp.tree.get_children() if cp.tree.item(i, "values")[0] == "TOI-4427 b")
    cp.tree.selection_set(head)
    app.update()
    app.answers = [{}]
    cp.mark_list_sent()
    assert app.status_var.get().startswith("Marked 3 results sent (")
    hand = [r for r in catalogue.ledger_rows(toi) if r.by_hand]
    assert hand[0].status == ledger.PENDING                           # never seen, never marked
    # a ledger damaged after the read: said so, nothing written
    hd = [n for n in cp.cat.nights if n.target == "HD219134" and catalogue.is_pending(n)]
    write(os.path.join(hd[0].folder, ledger.LEDGER_FILE), "{")
    head = next(i for i in cp.tree.get_children() if cp.tree.item(i, "values")[0] == "HD219134")
    cp.tree.selection_set(head)
    app.update()
    app.answers = [{}]
    cp.mark_list_sent()
    st = app.status_var.get()
    assert st.startswith("✖ Marked") and "can't be read, so nothing was written" in st
    assert open(os.path.join(hd[0].folder, ledger.LEDGER_FILE)).read() == "{"
    assert hd[0].ledger_problem


def test_reselecting_after_a_refill_shows_the_night_again(app):
    """Check 2, N1: a click once the refill is over is never swallowed."""
    cp = _show(app)
    iid = next(i for i, n in cp.rows.items() if n.target == "BL Cam")
    cp.tree.selection_set(iid)
    app.update()
    cp.fill()                                                         # e.g. a Find pause
    app.update()
    assert app.status_var.get().startswith("Catalogue:")
    cp.tree.selection_remove(cp.tree.selection())
    app.update()
    iid = next(i for i, n in cp.rows.items() if n.target == "BL Cam")
    cp.tree.selection_set(iid)
    app.update()
    assert app.status_var.get().startswith("BL Cam,")


def test_an_emptied_place_is_stored_by_name(app):
    """Check 2, N2."""
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()
    app.answers = [{"to": ""}]
    cp.mark_sent()
    assert ledger.read(n.folder)[0]["to"] == "AAVSO Exoplanet Database"


def test_enter_presses_the_green_button_in_the_real_dialog(app):
    """S12: Return in a box presses Mark sent; the warning line is shown only with something to say."""
    cp = _show(app)
    n = _open(app, cp, "TOI-4427 b")
    from tkinter import ttk
    lt = cp.ledger_tree
    lt.selection_set(lt.get_children()[0])
    app.update()

    def press_enter(w, done):
        warn = [lb for lb in _widgets(w, ttk.Label) if str(lb.cget("style")) == "Warn.TLabel"]
        done["warn_shown"] = any(lb.winfo_manager() for lb in warn)
        ref = next(e for e in _widgets(w, ttk.Entry) if not isinstance(e, ttk.Combobox)
                   and str(e.cget("width")) == "40")
        ref.insert(0, "WebObs 5")
        ref.focus_set()
        ref.event_generate("<Return>")
    done = _drive_dialog(app, press_enter)
    cp.mark_sent()
    assert done == {"warn_shown": False}
    assert ledger.read(n.folder)[0]["ref"] == "WebObs 5"


def test_fable_check2_ledger_scrolls_sideways_and_keeps_its_up_down_bar(app):
    """Fable check 2: the ledger table had no test of its sideways bar."""
    import style
    cp = _show(app)
    _open(app, cp, "TOI-4427 b")
    lt = cp.ledger_tree
    vsb = next(w for w in lt.master.winfo_children()
               if w.winfo_class() == "TScrollbar" and str(w.cget("orient")) == "vertical")
    app.geometry(f"{style.px(app, 2600)}x{style.px(app, 900)}")
    for _ in range(4):
        app.update()
    assert cp.ledger_hsb.winfo_manager() == "" and vsb.winfo_ismapped()
    lt.column("file", width=style.px(app, 4000), minwidth=style.px(app, 4000))   # wider than any window
    for _ in range(4):
        app.update()
    assert cp.ledger_hsb.winfo_manager() == "grid" and cp.ledger_hsb.winfo_ismapped() and vsb.winfo_ismapped()
