"""1.4.2, John's screenshots of 26 Dec 2026: the three LCO runs of HD 219134 going through Ingest and the Quality check."""
import os
import tkinter as tk
from datetime import datetime

import numpy as np
import pytest
from astropy.io import fits

import ingest
import qc
from tests import synth
from tests.test_lco_142 import TFN, put
from tests.test_qc_142 import FLUX, NX, NY, XY, no_simbad, words

needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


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


def disks(tmp_path, seeing, hole=4.0, n=4):
    """A run of 2.2 s frames whose stars are rings 9 px in radius, blurred by the seeing."""
    from scipy.ndimage import gaussian_filter
    out = []
    yy, xx = np.mgrid[0:NY, 0:NX]
    img = np.zeros((NY, NX))
    for (x, y), f in list(zip(XY, FLUX))[:60]:
        r = np.hypot(xx - x, yy - y)
        m = (r <= 9) & (r >= hole)
        if 30 < x < NX - 30 and 30 < y < NY - 30:
            img[m] += 4 * f / m.sum()
    img = gaussian_filter(img, seeing) + 498.0
    for i in range(n):
        data = np.random.default_rng(i).poisson(np.clip(img, 0, 60000)).astype(np.uint16)
        h = fits.Header({"IMAGETYP": "Light", "EXPTIME": 2.2, "INSTRUME": "X", "OBJECT": "T",
                         "DATE-OBS": f"2026-12-25T19:45:{10 * i:02d}"})
        out.append(str(tmp_path / f"L{i}.fit"))
        fits.PrimaryHDU(data, h).writeto(out[-1], overwrite=True)
    return out


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))


def test_defocused_stars_are_called_that_with_or_without_a_dark_middle(tmp_path):
    r = qc.check(disks(tmp_path, 1.0), "T", {}, ask=no_simbad)
    assert r["donut"] and r["defocused"] and words(r, "Star size").endswith("Defocused stars (donuts), so shape is not judged")
    assert "Star shape" not in dict(r["checks"])
    r = qc.check(disks(tmp_path, 3.5), "T", {}, ask=no_simbad)
    assert not r["donut"] and r["defocused"] and words(r, "Star size").endswith("Defocused stars (disks with no dark middle)")
    assert "Star shape" in dict(r["checks"])                         # a disk's roundness still says something
    assert "too short to show the sky (498 ADU)" in words(r, "Sky level")


def test_stars_in_focus_are_never_called_defocused(tmp_path):
    for seeing in (2.5, 4.0, 6.0):
        r = qc.check(gauss(tmp_path, seeing), "T", {}, ask=no_simbad)
        assert not r["defocused"] and "efocused" not in words(r, "Star size"), seeing


def gauss(tmp_path, sigma, n=4):
    from scipy.ndimage import gaussian_filter
    img = np.zeros((NY, NX))
    for (x, y), f in list(zip(XY, FLUX))[:60]:
        if 30 < x < NX - 30 and 30 < y < NY - 30:
            img[int(y), int(x)] += 4 * f
    img = gaussian_filter(img, sigma) + 800.0
    out = []
    for i in range(n):
        data = np.random.default_rng(i).poisson(np.clip(img, 0, 60000)).astype(np.uint16)
        h = fits.Header({"IMAGETYP": "Light", "EXPTIME": 30.0, "INSTRUME": "X", "OBJECT": "T",
                         "DATE-OBS": f"2026-12-25T19:4{i}:00"})
        out.append(str(tmp_path / f"G{i}.fit"))
        fits.PrimaryHDU(data, h).writeto(out[-1], overwrite=True)
    return out


@needs_display
def test_the_undated_warning_counts_only_ticked_rows(app, tmp_path):
    src, lib = tmp_path / "in", tmp_path / "W"
    lib.mkdir()
    synth.frame(str(src / "L1.fit"), "light", datetime(2026, 12, 25, 1), "HD219134", 348.3, 57.2)
    for i in range(5):
        p = synth.frame(str(src / f"F{i}.fit"), "flat", datetime(2026, 12, 25, 1), exptime=2.0)
        fits.delval(p, "DATE-OBS")
    p = synth.frame(str(src / "D1.fit"), "dark", datetime(2026, 12, 25, 1), exptime=30.0)
    fits.delval(p, "DATE-OBS")
    ip = app.ingest_page
    app.show_page(0)
    ip.plan = ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None)
    app.update()
    before = {c: int(ip.tree.column(c, "width")) for c in ip.tree["columns"]}
    ip.fill()
    ip.fill()                                                         # (twice: the widths do not creep)
    ip.show_notes()
    assert "⚠ 5 frames with no DATE-OBS" in ip.notes.get()
    for iid, (g, st) in list(ip.rows.items()):
        if g.kind == "flats":
            ip.set_tick(iid, False)
    ip.show_notes()
    assert "DATE-OBS" not in ip.notes.get() and "5 files in unticked rows stay" in ip.notes.get()
    # and the Night column shows 'file date' whole
    from tkinter import font as tkfont, ttk
    font = tkfont.Font(font=ttk.Style(ip.tree).lookup("Treeview", "font") or "TkDefaultFont")
    nights = [ip.tree.set(i, "night") for i in ip.tree.get_children()]
    assert any(n.endswith("(file date)") for n in nights), nights
    wide = int(ip.tree.column("night", "width"))
    assert wide > max(font.measure(n) for n in nights)
    app.update()
    assert not ip.hsb.winfo_ismapped()                                # the room came from the wide columns
    os.remove(p)                                                      # no file date any more: back to its own width
    ip.plan = ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None)
    ip.fill()
    app.update()
    assert int(ip.tree.column("night", "width")) < wide and not ip.hsb.winfo_ismapped()
    assert {c: int(ip.tree.column(c, "width")) for c in ip.tree["columns"]} == before


@needs_display
def test_the_quality_list_names_the_telescope_of_an_lco_run(app, tmp_path):
    import data_app
    import settings
    lib = tmp_path / "W"
    base = lib / "Variables" / "HD219134"
    synth.frame(str(base / "25Dec26" / "Lights" / "L1.fit"), "light", datetime(2026, 12, 26, 1), "HD219134", 348.3, 57.2)
    for scope, name in ((TFN, "Tenerife sq32"), (dict(TELESCOP="0m4-14", INSTRUME="sq31"), "Texas sq31")):
        put(base / "LCO" / name / "25Dec26" / "Lights", scope, "20261225", 97, when="2026-12-26T01:35:22")
    app.prefs["library"] = str(lib)
    settings.save(app.prefs)
    app.refresh_gates()
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    q = app.quality_page
    for group, plain in (("night", "HD219134"), ("target", "25Dec26")):
        q.group.set(group)
        q.group_changed()
        assert app.jobs.wait(30)
        got = sorted(q.tree.set(i, "night") for i in q.items)
        assert got == [plain, f"{plain} · LCO Tenerife sq32", f"{plain} · LCO Texas sq31"], got
        head = q.tree.set(next(iter(q.groups)), "night")
        assert head == ("25Dec26 · 1 target" if group == "night" else "HD219134 · 1 night, 3 runs"), head
