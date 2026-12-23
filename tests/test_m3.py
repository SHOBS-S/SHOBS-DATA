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
    d = tmp_path / "V1,2 x"
    d.mkdir()
    f = d / "a,b.txt"
    f.write_text("x")
    monkeypatch.setattr(catalogue.sys, "platform", "win32")
    p = os.path.normpath(str(f))
    assert catalogue.reveal_command(str(f)) == f'explorer /select,"{p}"'      # always quoted, commas and all
    assert catalogue.reveal_command(str(d)) == f'explorer "{os.path.normpath(str(d))}"'
    gone = str(tmp_path / "gone.txt")                                           # not a folder: still only /select
    assert catalogue.reveal_command(gone).startswith("explorer /select,")
    monkeypatch.setattr(catalogue.sys, "platform", "darwin")
    assert catalogue.reveal_command(str(f))[:2] == ["open", "-R"]
    monkeypatch.setattr(catalogue.sys, "platform", "linux")
    assert catalogue.reveal_command(str(f)) == ["xdg-open", os.path.normpath(str(d))]   # the folder, never the file


# ---- the review's cases (Fable, 2 Dec 2026) ------------------------------------------------------------------------
def test_odd_headers_and_a_bad_cache_never_stop_the_read(lib):
    v = os.path.join(lib, "Variables", "Odd")
    synth.frame(os.path.join(v, "1Nov26", "Lights", "Light_a.fit"), "light", datetime(2026, 11, 2, 2, 0), "Odd",
                exptime=10, extra={"XBINNING": 0})
    bad = os.path.join(v, "2Nov26", "Lights", "Light_b.fit")
    synth.frame(bad, "light", datetime(2026, 11, 3, 2, 0), "Odd", exptime=10)
    with fits.open(bad, mode="update") as h:
        h[0].header["DATE-OBS"] = "0001-01-01T00:00:00"
    mobs_dir = os.path.join(v, "3Nov26", "Lights")
    os.makedirs(mobs_dir)
    h = fits.Header()
    h["DATE_OBS"] = "2026-11-03T22:00:00-0700"
    h["OBJECT"] = "Odd"
    fits.PrimaryHDU(np.zeros((4, 4), np.int16), h).writeto(os.path.join(mobs_dir, "x.fits"))
    with open(os.path.join(settings.data_dir(), catalogue.CACHE_NAME), "w") as fh:
        json.dump({"v": catalogue.CACHE_VERSION, "lights": []}, fh)
    cat = catalogue.read(lib)
    odd = {n.night_label: n for n in cat.nights if n.target == "Odd"}
    assert "1Nov26" in odd and odd["1Nov26"].binning is None and "3Nov26" in odd
    assert len(cat.nights) >= 9                                   # the rest of the library is all there


def test_loose_folder_with_darks_first(lib):
    mg = os.path.join(lib, "Exoplanet", "Matthew Garrod", "WASP-10b_20250702")
    for i in range(4):
        synth.frame(os.path.join(mg, f"Dark_{i}.fit"), "dark", datetime(2025, 7, 2, 10, 0), exptime=65)
    lights(mg, 3, "WASP-10", when=datetime(2025, 7, 2, 4, 0), exptime=65)
    cat = catalogue.read(lib)
    n = next(n for n in cat.nights if n.target == "WASP-10")
    assert n.n_lights == 3 and n.last.minute == 2                 # the darks are neither counted nor the 'last'


def test_a_stray_frame_never_swallows_a_real_night(lib):
    v = os.path.join(lib, "Variables", "HD219134")
    synth.frame(os.path.join(v, "Light_test.fit"), "light", T0 + timedelta(minutes=30), "HD 219134", exptime=0.75)
    synth.frame(os.path.join(lib, "Variables", "Light_loose.fit"), "light", T0, "HD 219134", exptime=0.75)
    cat = catalogue.read(lib)
    n30 = next(n for n in cat.nights if n.night_label == "30Nov26" and n.folder.endswith("30Nov26"))
    assert n30.n_lights == 3 and not n30.extra and n30.reduced and n30.series
    stray = [n for n in cat.nights if n.folder == v]
    assert len(stray) == 1 and stray[0].n_lights == 1             # listed as what it is, beside the real night
    assert not any(n.folder == os.path.join(lib, "Variables") for n in cat.nights)


def test_missing_library_says_so_and_keeps_the_cache(lib, tmp_path):
    catalogue.read(lib)
    cache = os.path.join(settings.data_dir(), catalogue.CACHE_NAME)
    before = open(cache).read()
    with pytest.raises(catalogue.NotThere):
        catalogue.read(str(tmp_path / "unplugged"))
    assert open(cache).read() == before


def test_cancelled_read_gives_nothing(lib):
    import threading
    ev = threading.Event()
    ev.set()
    assert catalogue.read(lib, cancel=ev) is None


def test_lights_spanning_nights_are_shown_as_such(lib):
    bl = os.path.join(lib, "Variables", "BL Cam", "Lights")
    synth.frame(os.path.join(bl, "Light_BL Cam_9999.fit"), "light", datetime(2026, 10, 25, 2, 0), "BL Cam",
                exptime=120)
    cat = catalogue.read(lib)
    n = next(n for n in cat.nights if n.target == "BL Cam")
    assert n.night_label == "19Oct26–24Oct26" and n.latest == date(2026, 10, 24)
    g = [x for x in catalogue.by_target(cat.nights) if x[1] == "BL Cam"][0]
    assert "last 24Oct26" in catalogue.target_head("BL Cam", g[2], cat)


def test_newest_whole_series_report_and_loose_series(lib):
    v = os.path.join(lib, "Variables", "HD219134")
    write(os.path.join(v, "21-22Oct26", "Output", "AAVSO_HD_219134_TG_26-SEP-2026_to_22-OCT-2026_SHOBS-P.txt"), "#")
    write(os.path.join(v, "Series File", "Broken.cvseries"), "not json")
    write(os.path.join(v, "Series File", "List.cvseries"), "[1, 2]")
    write(os.path.join(v, "Series File", "Old.cvseries"), json.dumps(
        {"meta": {"star_id": "GSC 1234-5678"}, "observations": [{"path": "Z:/old/Lights/a.fit"}]}))
    write(os.path.join(v, "Series File", "HD_219134_backup2.cvseries"), "{}")
    cat = catalogue.read(lib)
    s = next(s for s in cat.series if s.name == "HD_219134.cvseries")
    assert os.path.basename(s.reports[-1]).endswith("01-DEC-2026_SHOBS-P.txt")
    assert "HD_219134_backup2.cvseries" not in [x.name for x in cat.series]
    hd = [g for g in catalogue.by_target(cat.nights) if g[1] == "HD219134"][0]
    line = catalogue.series_line(hd[2], cat)
    assert "Broken.cvseries could not be read" in line and "List.cvseries could not be read" in line
    assert "Old.cvseries holds no night found here" in line


def test_find_with_planet_letter_and_extra_folders(lib):
    cat = catalogue.read(lib)
    assert {n.target for n in catalogue.select(cat, find="HD 219134 b")} == {"HD219134"}
    assert [n.night_label for n in catalogue.select(cat, find="defocus")] == ["21Oct26"]
    assert catalogue.select(cat, find="13430") == []              # no match across folder names joined together


def test_derived_lights_folders_are_not_lights(lib):
    lights(os.path.join(lib, "Variables", "HD219134", "30Nov26", "Lights_calibrated"), 3, "HD 219134")
    lights(os.path.join(lib, "Variables", "HD219134", "30Nov26", "process"), 2, "HD 219134")
    cat = catalogue.read(lib)
    n = next(n for n in cat.nights if n.night_label == "30Nov26")
    assert n.n_lights == 3 and not n.extra


def test_replaced_frame_is_read_again(lib):
    catalogue.read(lib)
    p = os.path.join(lib, "Variables", "BL Cam", "Lights", "Light_BL Cam_0000.fit")
    synth.frame(p, "light", datetime(2026, 10, 20, 2, 0), "BL Cam", exptime=300)
    st = os.stat(os.path.dirname(p))
    os.utime(os.path.dirname(p), (st.st_atime, st.st_mtime))      # same folder time: only the file changed
    n = next(n for n in catalogue.read(lib).nights if n.target == "BL Cam")
    assert [300, 1] in n.exposures                    # read again (1.4.1: one odd frame is not the night's exposure)


def test_notes_odd_encodings_and_no_leftovers(lib, tmp_path, monkeypatch):
    f = str(tmp_path / "n")
    os.makedirs(f)
    with open(os.path.join(f, catalogue.NOTE_FILE), "wb") as fh:
        fh.write("Café clouds".encode("cp1252"))
    assert catalogue.read_note(f) == "Café clouds"
    monkeypatch.setattr(catalogue.os, "replace", lambda *_a: (_ for _ in ()).throw(OSError("locked")))
    with pytest.raises(OSError):
        catalogue.write_note(f, "new")
    assert sorted(os.listdir(f)) == [catalogue.NOTE_FILE]


def test_norm_path_and_tail():
    assert catalogue.norm_path("W:\\Variables\\HD219134\\10Nov26\\Lights\\") == "w:/variables/hd219134/10nov26/lights"
    assert catalogue.tail("W:/Variables/HD219134/10Nov26/Lights") == catalogue.tail(
        "\\\\NAS\\astro\\Variables\\HD219134\\10NOV26\\lights") == "hd219134/10nov26/lights"


def test_summary_words(lib):
    cat = catalogue.read(lib)
    one = catalogue.select(cat, find="bl cam")
    assert "1 of " in catalogue.summary(cat, one) and "1 target-nights" not in catalogue.summary(cat, one)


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
    app.show_page(data_app.PAGES.index("Catalog"))
    assert app.jobs.wait(60)
    return app.catalogue_page


def test_page_lists_groups_and_opens_a_night(app):
    cp = _show(app)
    t = cp.tree
    heads = [t.item(i, "values")[0] for i in t.get_children()]
    assert heads[0] == "1–2 Dec 2026" and len(cp.rows) == 7
    assert "Catalog: 7 nights, 7 target-nights" in app.status_var.get()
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
    assert not hasattr(cp, "reduce_button")                           # 1.0.0: no dead placeholder button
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
    app.show_page(data_app.PAGES.index("Catalog"))
    assert app.jobs.wait(60) and not cp.stale


def test_library_change_forgets_the_old_catalogue(app, tmp_path):
    cp = _show(app)
    n = next(n for n in cp.cat.nights if n.night_label == "30Nov26")
    cp.show_night(n)
    other = str(tmp_path / "W2")
    lights(os.path.join(other, "Variables", "XX Cyg", "5Nov26", "Lights"), 2, "XX Cyg",
           when=datetime(2026, 11, 6, 2, 0))
    sp = app.settings_page
    app.show_page(data_app.SETTINGS_PAGE)
    sp.library.set(other)
    app.probe.now(other)
    sp.save()
    assert cp.cat is None and cp.night is None
    _show(app)
    assert [n.target for n in cp.cat.nights] == ["XX Cyg"]


def test_unsaved_note_survives_a_rename_and_is_asked_about(app):
    cp = _show(app)
    n = next(n for n in cp.cat.nights if n.night_label == "1Dec26")
    cp.show_night(n)
    cp.note.insert("1.0", "Typed, not saved")
    assert cp.rename_button.cget("text") == "Rename Ouput to Output…"
    app.answers = ["yes"]
    cp.rename()
    assert app.jobs.wait(60)
    assert cp.note.get("1.0", tk.END).strip() == "Typed, not saved"
    app.answers = ["save"]
    cp.back()
    assert catalogue.read_note(n.folder) == "Typed, not saved" and cp.night is None


def test_missing_library_on_the_page(app, tmp_path):
    cp = _show(app)
    app.prefs["library"] = str(tmp_path / "unplugged")
    cp.library_changed()
    os.makedirs(str(tmp_path / "unplugged"))
    os.rmdir(str(tmp_path / "unplugged"))
    cp.read()
    assert app.jobs.wait(60)
    assert "is not there (is the drive connected?)" in app.status_var.get() and cp.cat is None


def test_heading_folder_and_export_link(app, tmp_path):
    cp = _show(app)
    cp.group.set("target")
    head = list(cp.tree.get_children())[0]
    cp.tree.selection_set(head)
    app.update()
    app.refresh_gates()
    assert not cp.folder_button.instate(["disabled"])
    cp.show_folder()
    assert app.shown[-1].endswith(os.path.join("Variables", "HD219134"))
    p = str(tmp_path / "x.csv")
    app.answers = [p]
    cp.export()
    links = [w for w in cp.export_row.winfo_children() if isinstance(w, data_app.Link)]
    assert links and links[0].path == p


# ---- the follow-up check's cases (Fable, 2 Dec 2026) -------------------------------------------------------------
def test_target_names_inside_light_names_never_hide_a_night(lib):
    lights(os.path.join(lib, "Exoplanet", "Flat Galaxy", "10Nov26", "Lights"), 2, "Flat Galaxy",
           when=datetime(2026, 11, 11, 2, 0))
    lights(os.path.join(lib, "Variables", "M31", "10Nov26", "Lights"), 2, "M31_60s_gain100_offset50",
           when=datetime(2026, 11, 11, 3, 0))
    hd = os.path.join(lib, "Variables", "HD1", "10Nov26", "Lights")
    lights(hd, 4, "HD1", when=datetime(2026, 11, 11, 4, 0))
    lights(hd, 1, "HD1_Bias test", when=datetime(2026, 11, 11, 5, 0))
    synth.frame(os.path.join(hd, "MasterDark.fits"), "dark", T0, exptime=0.75)
    cat = catalogue.read(lib)
    got = {n.target: n.n_lights for n in cat.nights if n.night_label == "10Nov26"}
    assert got == {"Flat Galaxy": 2, "M31": 2, "HD1": 5}
    assert catalogue.light_names(["Dark_1.fit", "MasterFlat.fits", "Master_Bias.fit", "Offset_2.fit",
                                  "Light_Dark Nebula.fit", "Light_V Zero Cam.fit"]) == \
        ["Light_Dark Nebula.fit", "Light_V Zero Cam.fit"]


def test_frames_loose_in_a_work_folder_are_listed(lib):
    synth.frame(os.path.join(lib, "Variables", "Stray_HD 219134_0000.fit"), "light", T0, "HD 219134", exptime=0.75)
    lights(os.path.join(lib, "Variables", "Lights"), 1, "X", when=T0)
    cat = catalogue.read(lib)
    un = dict(cat.unread)
    assert un.get("Variables") == un.get(os.path.join("Variables", "Lights")) == \
        "frames loose in a Work folder: file them under a target"


def test_a_stray_frame_never_swallows_a_bigger_loose_night(lib):
    w = os.path.join(lib, "Exoplanet", "Matthew Garrod", "WASP-2")
    lights(os.path.join(w, "night1"), 5, "WASP-2", when=datetime(2026, 11, 5, 2, 0), exptime=60)
    synth.frame(os.path.join(w, "Stray_WASP-2.fit"), "light", datetime(2026, 11, 5, 3, 0), "WASP-2", exptime=60)
    cat = catalogue.read(lib)
    rows = sorted((os.path.basename(n.folder), n.n_lights, len(n.extra)) for n in cat.nights if n.target == "WASP-2")
    assert rows == [("WASP-2", 1, 0), ("night1", 5, 0)]


def test_a_lights_folder_in_a_subfolder_of_a_dated_night_merges(lib):
    lights(os.path.join(lib, "Variables", "HD219134", "30Nov26", "Defocus Test2", "Lights"), 2, "HD 219134",
           when=T0 + timedelta(hours=1))
    cat = catalogue.read(lib)
    n = [x for x in cat.nights if x.night_label == "30Nov26"]
    assert len(n) == 1 and n[0].all_lights == 5


def test_multi_night_folder_found_by_its_later_night(lib):
    synth.frame(os.path.join(lib, "Variables", "BL Cam", "Lights", "Light_BL Cam_9999.fit"), "light",
                datetime(2026, 10, 25, 2, 0), "BL Cam", exptime=120)
    cat = catalogue.read(lib)
    assert "BL Cam" in [n.target for n in catalogue.select(cat, start=date(2026, 10, 22), end=date(2026, 10, 30))]
    assert "BL Cam" in [n.target for n in catalogue.select(cat, find="24Oct26")]


def test_second_read_lists_no_unchanged_folder(lib, monkeypatch):
    catalogue.read(lib)
    scans = []
    real = catalogue._scan
    monkeypatch.setattr(catalogue, "_scan", lambda f: scans.append(f) or real(f))
    reads = []
    monkeypatch.setattr(catalogue.fitsinfo, "read_header", lambda p: reads.append(p) or {})
    catalogue.read(lib)
    assert not reads                                              # no header opened again (flats' focus cached)
    lights_lists = [f for f in scans if os.path.basename(f) == "Flats"]
    assert not lights_lists                                       # sizes: an unchanged Flats folder is not listed


def test_settings_change_without_new_library_keeps_the_catalogue(app):
    cp = _show(app)
    sp = app.settings_page
    app.show_page(data_app.SETTINGS_PAGE)
    sp.night_style.set("iso")
    sp.save()
    assert cp.cat is not None


def test_closing_asks_about_an_unsaved_note(app):
    cp = _show(app)
    n = next(n for n in cp.cat.nights if n.night_label == "30Nov26")
    cp.show_night(n)
    cp.note.insert("1.0", "Before closing")
    app.answers = ["save"]
    assert cp.keep_or_lose_note()
    assert catalogue.read_note(n.folder) == "Before closing"


def test_open_night_vanished_goes_back_without_asking(app):
    import shutil
    cp = _show(app)
    n = next(n for n in cp.cat.nights if n.night_label == "1Dec26")
    cp.show_night(n)
    cp.note.insert("1.0", "pending")
    shutil.rmtree(n.folder)
    app.answers = []
    cp.read()
    assert app.jobs.wait(60) and cp.night is None and not app.asked
