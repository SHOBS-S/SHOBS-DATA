"""M3: the catalogue (catalogue.py and the Catalogue page), on a small library laid out like John's W:\\ — ingested
nights, hand-filed targets, Matthew's loose frames, a MicroObservatory night, a series file, a misspelled 'Ouput'."""
from __future__ import annotations

import csv
import json
import os
import tkinter as tk
from datetime import date, datetime, timedelta

import numpy as np
import pytest
from astropy.io import fits

import catalogue
import data_app
import settings
from tests import synth

T0 = datetime(2026, 12, 1, 2, 0, 0)          # UTC: the night of 30 Nov 2026 at the site


def lights(folder, n, obj, when=T0, exptime=0.75, prefix="Light", kind="light", extra=None):
    for i in range(n):
        synth.frame(os.path.join(folder, f"{prefix}_{obj}_{i:04d}.fit"), kind, when + timedelta(minutes=i), obj,
                    348.47, 57.23, exptime=exptime, seed=i, extra=extra)


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def mobs_frame(path, when_text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    h = fits.Header()
    h["DATE-OBS"] = when_text
    h["OBJECT"] = "WASP-50"
    h["TELESCOP"] = "Cecilia"
    h["OBSERVAT"] = "Whipple Observatory"
    h["EXPTIME"] = 60.0
    fits.PrimaryHDU(np.zeros((8, 8), np.int16), h).writeto(path, overwrite=True)


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    root = str(tmp_path / "W")
    v = os.path.join(root, "Variables", "HD219134")
    # an ingested night: lights, flats, Output with a one-night and a whole-series report, an ingest log
    lights(os.path.join(v, "30Nov26", "Lights"), 3, "HD 219134", extra={"FOCUSPOS": 6303, "AIRMASS": 1.2})
    lights(os.path.join(v, "30Nov26", "Flats"), 2, "", kind="flat", prefix="Flat", extra={"FOCUSPOS": 6303})
    out = os.path.join(v, "30Nov26", "Output")
    write(os.path.join(out, "AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P.txt"), "#TYPE=EXTENDED\n")
    write(os.path.join(out, "AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P_settings.txt"),
          "SHOBS-P 2.3.6 settings for AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P.txt\n")
    write(os.path.join(out, "AAVSO_HD_219134_TG_26-SEP-2026_to_01-DEC-2026_SHOBS-P.txt"), "#\n")
    write(os.path.join(out, "HD_219134_TG_01-DEC-2026_SHOBS-P_lightcurve.csv"), "jd,mag\n")
    write(os.path.join(v, "30Nov26", "ingest_log.txt"), "2026-12-01 07:49:11  SHOBS-DATA 0.2.0  from D:\\\n")
    # the next night: results in a misspelled 'Ouput'
    lights(os.path.join(v, "1Dec26", "Lights"), 2, "HD 219134", when=T0 + timedelta(days=1))
    write(os.path.join(v, "1Dec26", "Ouput", "AAVSO_HD_219134_TG_02-DEC-2026_SHOBS-P.txt"), "#\n")
    # an older night: a second lights folder and a defocus test inside it (one night), headers saying Flat
    lights(os.path.join(v, "21-22Oct26", "Lights"), 2, "HD 219134", when=datetime(2026, 10, 22, 1, 0))
    lights(os.path.join(v, "21-22Oct26", "Lights post-flip"), 2, "HD 219134", when=datetime(2026, 10, 22, 4, 0))
    lights(os.path.join(v, "21-22Oct26", "Defocus Test", "HD219134-150"), 1, "HD219134-150",
           when=datetime(2026, 10, 22, 5, 0))
    lights(os.path.join(v, "29-30Sep26", "Science"), 2, "", when=datetime(2026, 9, 30, 0, 5), kind="flat")
    # the series: two of the nights, its own _prev copy (left out), a times CSV beside it
    sdir = os.path.join(v, "Series File")
    obs = [{"jd": 1, "path": os.path.join(v, "30Nov26", "Lights", "Light_x.fit").replace("/", "\\")},
           {"jd": 2, "path": "W:/Variables/HD219134/21-22Oct26/Lights\\Light_y.fit"}]
    write(os.path.join(sdir, "HD_219134.cvseries"), json.dumps({"version": 1, "meta": {"star_id": "HD 219134"},
                                                               "observations": obs}))
    write(os.path.join(sdir, "HD_219134_prev.cvseries"), json.dumps({"meta": {}, "observations": obs}))
    write(os.path.join(sdir, "HD_219134_times_of_extremum.csv"), "t\n")
    # a hand-filed target: lights at the target folder's top
    bl = os.path.join(root, "Variables", "BL Cam")
    lights(os.path.join(bl, "Lights"), 2, "BL Cam", when=datetime(2026, 10, 20, 2, 0), exptime=120)
    write(os.path.join(bl, "SHOBS-P Output", "AAVSO_BL_Cam_TG_20-OCT-2026_SHOBS-P.txt"), "#\n")
    # Matthew's loose frames (no date in the folder name usable, OBJECT names the star)
    mg = os.path.join(root, "Exoplanet", "Matthew Garrod", "TrES-1b_20250611")
    lights(mg, 3, "TrES-1", when=datetime(2025, 6, 11, 4, 0), exptime=65)
    lights(os.path.join(mg, "flats"), 2, "", kind="flat", prefix="Flat")
    lights(os.path.join(mg, "bad"), 1, "TrES-1", when=datetime(2025, 6, 11, 5, 0), exptime=65)
    # a MicroObservatory night: no IMAGETYP, local time with its offset
    mo = os.path.join(root, "Exoplanet", "WASP-50 b", "23-24Oct26 MOBS (Joanna)", "Lights")
    mobs_frame(os.path.join(mo, "WASP-50261024064536.FITS"), "2026-10-23T23:45:36.129-0700")
    mobs_frame(os.path.join(mo, "WASP-50261024074536.FITS"), "2026-10-24T00:45:36.129-0700")
    # folders that are not nights
    os.makedirs(os.path.join(root, "Variables", "New folder"))
    write(os.path.join(root, "Exoplanet", "WASP-43", "MOBS_x.FITS.gz"), "gz")
    synth.frame(os.path.join(root, "Darks", "0.75 Sec", "Dark_0001.fit"), "dark", T0, exptime=0.75)
    return root


def test_reads_every_kind_of_night(lib):
    cat = catalogue.read(lib)
    got = {(n.target, n.night_label) for n in cat.nights}
    assert got == {("HD219134", "30Nov26"), ("HD219134", "1Dec26"), ("HD219134", "21Oct26"),
                   ("HD219134", "29Sep26"), ("BL Cam", "19Oct26"), ("TrES-1", "10Jun25"), ("WASP-50 b", "23Oct26")}
    n30 = next(n for n in cat.nights if n.night_label == "30Nov26")
    assert n30.n_lights == 3 and n30.n_flats == 2 and n30.flat_focus == 6303 and n30.exptime == 0.75
    assert n30.made_by == "SHOBS-P 2.3.6" and n30.ingested.startswith("2026-12-01") and n30.source_words() == \
        "Own (ingested)"
    assert n30.reduced and n30.airmass[0] == pytest.approx(1.2)


def test_mobs_local_time_and_source(lib):
    cat = catalogue.read(lib)
    m = next(n for n in cat.nights if n.mobs)
    # 23:45 at UTC-7 is the night of 23 Oct there (read as UTC it would be the 24th's 06:45 → night of the 23rd too,
    # but the first frame's UTC time must be right)
    assert m.night == date(2026, 10, 23) and m.first.hour == 6 and m.source_words() == "MicroObservatory"
    assert m.target == "WASP-50 b" and m.n_lights == 2


def test_one_night_folder_is_one_night(lib):
    cat = catalogue.read(lib)
    n = next(n for n in cat.nights if n.night_label == "21Oct26")
    assert n.n_lights == 2 and sorted(c for _d, c in n.extra) == [1, 2] and n.all_lights == 5
    assert catalogue.lights_words(n) == "2 + 3 × 0.75 s"
    tres = next(n for n in cat.nights if n.target == "TrES-1")
    assert tres.n_lights == 3 and tres.extra and tres.n_flats == 2
    old = next(n for n in cat.nights if n.night_label == "29Sep26")
    assert old.said == "Flat"                                  # named Light_ in Science, header says Flat


def test_series_membership_and_reports(lib):
    cat = catalogue.read(lib)
    assert [s.name for s in cat.series] == ["HD_219134.cvseries"]     # the _prev copy is left out
    s = cat.series[0]
    held = sorted(n.night_label for n in cat.nights if s in n.series)
    assert held == ["21Oct26", "30Nov26"] and s.n_nights == 2          # Windows path and moved-library tail both match
    assert len(s.reports) == 1 and "_to_" in s.reports[0] and len(s.times) == 1
    n30 = next(n for n in cat.nights if n.night_label == "30Nov26")
    words = catalogue.results_words(n30)
    assert words.startswith("AAVSO report, light curve") and "whole-series report" in words
    assert "AAVSO report" in catalogue.result_kinds(n30) and len(catalogue.result_kinds(n30)["AAVSO report"]) == 1
    hd = [g for g in catalogue.by_target(cat.nights) if g[1] == "HD219134"][0]
    line = catalogue.series_line(hd[2], cat)
    assert "HD_219134.cvseries in Series File (2 of the 4 nights)" in line and "26Sep–1Dec" in line
    assert "not in any series: 1Dec26, 29Sep26" in line


def test_ouput_flagged_and_renamed(lib):
    cat = catalogue.read(lib)
    n = next(n for n in cat.nights if n.night_label == "1Dec26")
    assert catalogue.results_words(n).startswith("⚠ In a folder named Ouput, not Output")
    o = n.misspelled[0]
    assert catalogue.rename_problem(o) == ""
    new = catalogue.rename_output(o)
    assert os.path.basename(new) == "Output" and os.path.isfile(os.path.join(new, os.listdir(new)[0]))
    n2 = next(x for x in catalogue.read(lib).nights if x.night_label == "1Dec26")
    assert not n2.misspelled and n2.reduced
    # a folder already named Output beside it: not renamed
    os.makedirs(os.path.join(os.path.dirname(new), "SHOBS-P Ouput"))
    os.makedirs(os.path.join(os.path.dirname(new), "SHOBS-P Output"))
    o2 = catalogue.Output(folder=os.path.join(os.path.dirname(new), "SHOBS-P Ouput"), misspelled=True)
    assert "already a folder named SHOBS-P Output" in catalogue.rename_problem(o2)


def test_unread_folders(lib):
    cat = catalogue.read(lib)
    un = dict(cat.unread)
    assert un.get(os.path.join("Variables", "New folder")) == "no frames in it"
    assert un.get(os.path.join("Exoplanet", "WASP-43")) == "frames still zipped (.gz)"
    assert not any("Series File" in r or "Output" in r for r in un)


def test_find_filters_and_groups(lib):
    cat = catalogue.read(lib)
    assert {n.target for n in catalogue.select(cat, find="hd 219134")} == {"HD219134"}
    assert [n.target for n in catalogue.select(cat, find="MOBS")] == ["WASP-50 b"]      # part of a folder name
    assert {n.night_label for n in catalogue.select(cat, find="tres1")} == {"10Jun25"}   # spaces/hyphens ignored
    assert len(catalogue.select(cat, work="Exoplanet")) == 2
    assert {n.night_label for n in catalogue.select(cat, start=date(2026, 11, 1))} == {"30Nov26", "1Dec26"}
    red = catalogue.select(cat, results="Reduced")
    assert all(n.reduced for n in red) and not any(n.reduced for n in catalogue.select(cat, results="Not reduced"))
    n30 = next(n for n in cat.nights if n.night_label == "30Nov26")
    catalogue.write_note(n30.folder, "Clear until midnight, then thin cloud.")
    cat = catalogue.read(lib)
    assert [n.night_label for n in catalogue.select(cat, find="thin cloud")] == ["30Nov26"]
    g = catalogue.by_target(cat.nights)
    assert g[0][1] == "HD219134" and [n.night_label for n in g[0][2]][:2] == ["1Dec26", "30Nov26"]
    head = catalogue.target_head("HD219134", g[0][2], cat, today=date(2026, 12, 2))
    assert "4 nights" in head and "first 29Sep26" in head and "last 1Dec26, 1 day ago" in head
    nights = catalogue.by_night(cat.nights)
    assert nights[0][0] == date(2026, 12, 1)
    assert catalogue.night_head(date(2026, 11, 30), nights[1][1]).startswith("Night of 30 Nov–1 Dec 2026 (30Nov26)")
    assert catalogue.parse_day("1Dec26") == date(2026, 12, 1) and catalogue.parse_day("2026-12-01") == date(2026, 12, 1)
    assert catalogue.day_problem("tuesday") and not catalogue.day_problem("")


def test_note_write_and_remove(lib, tmp_path):
    f = str(tmp_path / "night")
    os.makedirs(f)
    catalogue.write_note(f, "  Dew after 3 am  ")
    assert catalogue.read_note(f) == "Dew after 3 am"
    catalogue.write_note(f, "")
    assert not os.path.exists(os.path.join(f, catalogue.NOTE_FILE))


def test_export_csv(lib, tmp_path):
    cat = catalogue.read(lib)
    p = str(tmp_path / "cat.csv")
    catalogue.export_csv(p, cat.nights)
    with open(p, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == len(cat.nights) and rows[0]["Night"] == "2026-12-01"
    assert any(r["In a series"] == "HD_219134.cvseries" for r in rows)


def test_second_read_uses_the_cache(lib, monkeypatch):
    first = catalogue.read(lib)
    calls = []
    real = catalogue._light_info
    monkeypatch.setattr(catalogue, "_light_info", lambda *a, **k: calls.append(a) or real(*a, **k))
    again = catalogue.read(lib)
    assert not calls
    assert [(n.target, n.night, n.size) for n in again.nights] == [(n.target, n.night, n.size) for n in first.nights]


def test_reveal_shows_the_place_not_the_file(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("x")
    monkeypatch.setattr(catalogue.sys if hasattr(catalogue, "sys") else __import__("sys"), "platform", "win32")
    assert catalogue.reveal_command(str(f))[:2] == ["explorer", "/select,"]
    assert catalogue.reveal_command(str(tmp_path)) == ["explorer", os.path.normpath(str(tmp_path))]
    monkeypatch.setattr(__import__("sys"), "platform", "darwin")
    assert catalogue.reveal_command(str(f))[:2] == ["open", "-R"]


# ---- the page ---------------------------------------------------------------------------------------------------------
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


def _show(app):
    app.show_page(data_app.PAGES.index("Catalogue"))
    assert app.jobs.wait(60)
    return app.catalogue_page


def test_page_lists_groups_and_opens_a_night(app):
    cp = _show(app)
    t = cp.tree
    heads = [t.item(i, "values")[0] for i in t.get_children()]
    assert heads[0] == "1–2 Dec 2026" and len(cp.rows) == 7
    assert "Catalogue: 7 nights, 7 target-nights" in app.status_var.get()
    cp.group.set("target")
    heads = [t.item(i, "values")[0] for i in t.get_children()]
    assert heads[0] == "HD219134" and t.heading("first", "text") == "Night"
    cp.find.set("bl cam")
    assert [n.target for n in cp.rows.values()] == ["BL Cam"]
    cp.find.set("")
    cp.start.set("not a date")
    assert cp.hint.get().startswith("⚠") and cp.hint_label.cget("style") == "Warn.TLabel"
    cp.start.set("")
    app.refresh_gates()
    assert cp.open_button.instate(["disabled"])                      # nothing selected: greyed, with its reason
    iid = next(i for i, n in cp.rows.items() if n.night_label == "30Nov26")
    t.selection_set(iid)
    app.update()
    app.refresh_gates()
    assert not cp.open_button.instate(["disabled"])
    cp.open_night()
    n = cp.night
    assert n.night_label == "30Nov26" and "HD219134 · night of 30 Nov–1 Dec 2026" in cp.night_title.get()
    body = cp.text.get("1.0", tk.END)
    assert "AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P.txt" in body and "SHOBS-P 2.3.6" in body
    assert "HD_219134.cvseries" in body and "0.75 Sec, 1 frame" in body
    # every path is a link that shows where it is
    assert any(isinstance(w, data_app.Link) and w.path == n.folder for w in cp.where_row.winfo_children())
    assert any(p.endswith("_lightcurve.csv") for p in cp.links.values())
    tag = next(k for k, p in cp.links.items() if p.endswith("HD_219134.cvseries"))
    data_app.show_where(app, cp.links[tag])
    assert app.shown[-1].endswith("HD_219134.cvseries")
    # the note: Save greyed until it changes
    app.refresh_gates()
    assert cp.save_note_button.instate(["disabled"])
    cp.note.insert("1.0", "Thin cloud after 2 am")
    app.refresh_gates()
    assert not cp.save_note_button.instate(["disabled"])
    cp.save_note()
    assert catalogue.read_note(n.folder) == "Thin cloud after 2 am"
    assert cp.rename_button.instate(["disabled"])                    # spelled Output: nothing to rename
    assert cp.reduce_button.instate(["disabled"])                    # M6
    cp.back()
    assert cp.night is None


def test_page_renames_ouput_after_asking(app):
    cp = _show(app)
    n = next(n for n in cp.cat.nights if n.night_label == "1Dec26")
    cp.show_night(n)
    app.refresh_gates()
    assert not cp.rename_button.instate(["disabled"])
    app.answers = ["no"]
    cp.rename()
    assert os.path.isdir(n.misspelled[0].folder)
    app.answers = ["yes"]
    cp.rename()
    assert app.jobs.wait(60)
    assert os.path.isdir(os.path.join(n.folder, "Output")) and cp.night is not None and not cp.night.misspelled


def test_page_export_and_unread(app, tmp_path):
    cp = _show(app)
    assert "folders in the library are not read as nights" in cp.unread_var.get()
    cp.toggle_unread()
    app.update()
    assert cp.unread_box.winfo_children()
    p = str(tmp_path / "out.csv")
    app.answers = [p]
    cp.export()
    assert os.path.isfile(p) and "Exported 7 target-nights" in app.status_var.get()


def test_catalogue_rereads_after_an_ingest(app):
    cp = _show(app)
    assert not cp.stale
    cp.stale = True
    app.show_page(0)
    app.show_page(data_app.PAGES.index("Catalogue"))
    assert app.jobs.wait(60) and not cp.stale
