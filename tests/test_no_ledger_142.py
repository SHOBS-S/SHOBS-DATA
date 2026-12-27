"""1.4.2, 27 Dec 2026 (John): the ledger (where each night's results were sent, and what was pending) is gone. What is
left of its tests: the Catalog reads results as before, says nothing about sending, and never touches a
night_ledger.json an earlier version wrote."""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import tkinter as tk
from datetime import datetime
from types import SimpleNamespace as At

import pytest

import catalogue
import data_app
import settings
from tests.test_m3 import _show, lights, write
from tests.test_m3 import lib as m3_lib          # noqa: F401  (the M3 library fixture)

LEDGER = "night_ledger.json"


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


def _all_words(w) -> str:
    out = []
    for x in w.winfo_children():
        try:
            out.append(str(x.cget("text")))
        except tk.TclError:
            pass
        out.append(_all_words(x))
    return "\n".join(out)


def test_nothing_about_sending_is_left(app, tmp_path):
    assert importlib.util.find_spec("ledger") is None
    assert "sent" not in data_app.CAT_COLS and "Sent" not in catalogue.CSV_COLS
    assert catalogue.RESULTS_CHOICES == ("Any", "Reduced", "Not reduced")
    cp = _show(app)
    line = app.status_var.get()
    assert line.startswith("Catalog:") and "reduced)." in line and "sent" not in line
    n = _open(app, cp, "TOI-4427 b")
    assert app.status_var.get().endswith(" reduced.")
    for frame in (cp.list_frame, cp.night_frame):
        words = _all_words(frame).lower()
        for gone in ("ledger", "pending", "mark sent", "not planned"):
            assert gone not in words, gone
    out = str(tmp_path / "c.csv")
    catalogue.export_csv(out, cp.cat.nights)
    row = next(r for r in csv.DictReader(open(out, encoding="utf-8-sig")) if r["Target"] == "TOI-4427 b")
    assert row["Results"].startswith("AAVSO report") and row["Folder"] == n.folder


def test_an_old_ledger_file_is_left_alone_even_a_damaged_one(app):
    """Read, note, rename: the file an earlier version wrote keeps every byte, and a damaged one is no problem."""
    lib = app.prefs["library"]
    toi = _find(catalogue.read(lib), "TOI-4427 b")
    hd = _find(catalogue.read(lib), "HD219134", "1Dec26")              # its results folder is spelled Ouput
    old = json.dumps({"format": 1, "rows": [{"file": "Ouput/x.txt", "result": "AAVSO report", "status": "sent"}]})
    write(os.path.join(hd.folder, LEDGER), old)
    write(os.path.join(toi.folder, LEDGER), "{damaged")
    cp = _show(app)
    assert not any(str(cp.tree.item(i, "values")[0]).startswith("⚠") for i in cp.rows)
    _open(app, cp, "TOI-4427 b")
    assert "⚠" not in app.status_var.get()
    cp.back()
    _open(app, cp, "HD219134", "1Dec26")
    app.answers = ["yes"]
    cp.rename()
    assert app.jobs.wait(60)
    app.update()
    assert cp.night.outputs[0].name == "Output"
    assert open(os.path.join(hd.folder, LEDGER), encoding="utf-8").read() == old
    assert open(os.path.join(toi.folder, LEDGER), encoding="utf-8").read() == "{damaged"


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


def test_a_cut_off_cell_shows_its_whole_text_on_hover(app):
    import style
    from style import HeadingTips
    cp = _show(app)
    t = cp.tree
    iid = next(i for i, n in cp.rows.items() if n.target == "TOI-4427 b")
    t.see(iid)
    t.column("results", width=40, minwidth=20, stretch=False)
    app.update()
    x, y, _w, h = t.bbox(iid, "results")
    ht = HeadingTips(t, {}, cells=True)
    assert ht.cut_cell_at(x + 5, y + h // 2) == (iid, "results", t.set(iid, "results"))
    t.column("results", width=style.px(app, 900))
    app.update()
    x, y, _w, h = t.bbox(iid, "results")
    assert ht.cut_cell_at(x + 5, y + h // 2) is None                  # fits: no tip


def test_status_line_of_a_night_not_reduced(app):
    cp = _show(app)
    _open(app, cp, "WASP-50 b")
    assert app.status_var.get().endswith("not reduced yet.")


def test_double_click_on_a_heading_does_nothing(app):
    """Review N9: resizing a column (double-click on its heading) never opens a night."""
    cp = _show(app)
    cp.on_list_double(At(x=5, y=5))
    assert cp.night is None


def test_reselecting_after_a_refill_shows_the_night_again(app):
    """Check 2, N1: a click once the refill is over is never swallowed."""
    cp = _show(app)
    iid = next(i for i, n in cp.rows.items() if n.target == "BL Cam")
    cp.tree.selection_set(iid)
    app.update()
    cp.fill()                                                         # e.g. a Find pause
    app.update()
    assert app.status_var.get().startswith("Catalog:")
    cp.tree.selection_remove(cp.tree.selection())
    app.update()
    iid = next(i for i, n in cp.rows.items() if n.target == "BL Cam")
    cp.tree.selection_set(iid)
    app.update()
    assert app.status_var.get().startswith("BL Cam,")
