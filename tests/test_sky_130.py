"""1.3.0: the Sky map (skymap.py, the catalogue's footprints and data_app.SkyPage), checked against a real ASIAIR
header (SZ Lyn, 11 Dec 2026) and Astropy's own plate-solution code."""
from __future__ import annotations

import hashlib
import io
import math
import os
import threading
import tkinter as tk
import warnings
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from astropy.coordinates import FK5, SkyCoord
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
import astropy.units as u

import catalogue
import credits as cr
import data_app
import settings
import skymap
from tests import synth

# John's SZ Lyn frame of 11-12 Dec 2026 (ASIAIR: TAN-SIP solve, mount RA/DEC of date, ROTATOR = image angle)
SZ_LYN = {"SIMPLE": True, "BITPIX": 16, "NAXIS": 2, "NAXIS1": 6248, "NAXIS2": 4176, "CREATOR": "ZWO 2600AIR",
          "FOCALLEN": 2900, "XBINNING": 1, "YBINNING": 1, "XPIXSZ": 3.75999999046326, "YPIXSZ": 3.75999999046326,
          "IMAGETYP": "Light", "EXPTIME": 40.0, "RA": 122.89797, "DEC": 44.370099,
          "DATE-OBS": "2026-12-12T08:44:18.598662", "INSTRUME": "ZWO ASI2600MC Air", "TELESCOP": "EQMod Mount",
          "OBJECT": "SZ Lyn", "ROTATOR": 209.5, "CTYPE1": "RA---TAN-SIP", "CTYPE2": "DEC--TAN-SIP",
          "CRVAL1": 122.415291438, "CRVAL2": 44.4594888699, "CRPIX1": 2941.258728028, "CRPIX2": 1947.347213744,
          "CD1_1": 6.472199262025e-05, "CD1_2": -3.65313893455e-05, "CD2_1": 3.660747480225e-05,
          "CD2_2": 6.4703107572e-05, "A_ORDER": 2, "B_ORDER": 2, "A_0_2": -8.791235660525e-08,
          "A_1_1": 6.8307410127e-08, "A_2_0": -1.91850516665e-07, "B_0_2": 2.63074560105e-07,
          "B_1_1": 1.4496375215425e-07, "B_2_0": 1.413572079445e-07}
WHEN = datetime(2026, 12, 12, 8, 44, 18, tzinfo=timezone.utc)


class _QuietWcs:
    """Astropy's WCS with its FITSFixedWarning (DATE-OBS to MJD-OBS) kept quiet, here and in its calls."""

    def __init__(self, hd):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.w = WCS(hd)

    def all_pix2world(self, *a):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return self.w.all_pix2world(*a)


def astropy_wcs(h):
    hd = fits.Header()
    for k, v in h.items():
        hd[k] = v
    return _QuietWcs(hd)


def test_solved_footprint_matches_astropy():
    fp = skymap.footprint(SZ_LYN, WHEN)
    assert fp["by"] == "solve"
    w = astropy_wcs(SZ_LYN)
    nx, ny = 6248, 4176
    ref = w.all_pix2world([[0.5, 0.5], [nx + .5, .5], [nx + .5, ny + .5], [.5, ny + .5], [(nx + 1) / 2, (ny + 1) / 2]], 1)
    ours = np.array(fp["corners"] + [[fp["ra"], fp["dec"]]])
    sep = skymap.separation(ref[:, 0], ref[:, 1], ours[:, 0], ours[:, 1]) * 3600
    assert sep.max() < 0.05                                   # arcsec
    # the centre is NOT CRVAL (the reference point sits far from the middle on ASIAIR frames)
    assert float(skymap.separation(fp["ra"], fp["dec"], SZ_LYN["CRVAL1"], SZ_LYN["CRVAL2"])) * 60 > 0.8
    assert fp["w"] * 60 == pytest.approx(27.9, abs=0.2) and fp["h"] * 60 == pytest.approx(18.6, abs=0.2)
    # ASIAIR's ROTATOR is its solved image angle: the frame's +y points to 180 - ROTATOR
    assert abs((fp["pa"] - (180 - 209.5)) % 360) < 1.5 or abs((fp["pa"] - (180 - 209.5)) % 360) > 358.5


def test_mount_position_is_brought_to_j2000():
    """Without the solve, the ASIAIR mount position (of date, no EQUINOX) lands within a few arcmin of the solve's
    centre once precessed; unprecessed it would be about 20' off."""
    solved = skymap.footprint(SZ_LYN, WHEN)
    h = {k: v for k, v in SZ_LYN.items() if not k.startswith(("CTYPE", "CRVAL", "CRPIX", "CD", "A_", "B_"))}
    fp = skymap.footprint(h, WHEN)
    assert fp["by"] == "mount"
    off = float(skymap.separation(fp["ra"], fp["dec"], solved["ra"], solved["dec"])) * 60
    raw = float(skymap.separation(h["RA"], h["DEC"], solved["ra"], solved["dec"])) * 60
    assert off < 3.0 and raw > 15.0
    # the same answer as Astropy's FK5 precession
    c = SkyCoord(h["RA"] * u.deg, h["DEC"] * u.deg, frame=FK5(equinox=Time(WHEN))).transform_to(FK5(equinox="J2000"))
    assert float(skymap.separation(fp["ra"], fp["dec"], c.ra.deg, c.dec.deg)) * 3600 < 2.0
    # size from pixel size and focal length (XPIXSZ already holds the binning); angle from ROTATOR
    assert fp["w"] == pytest.approx(6248 * 3.76e-3 / 2900 * 180 / math.pi, rel=1e-3)
    assert fp["pa"] == pytest.approx((180 - 209.5) % 360)
    assert len(fp["corners"]) == 4


def test_mount_corners_agree_with_a_solve_of_the_same_angle():
    """corners_from (no solve) puts the corners where a plate solution with that angle and scale would."""
    fp = skymap.footprint(SZ_LYN, WHEN)
    c = skymap.corners_from(fp["ra"], fp["dec"], fp["w"], fp["h"], fp["pa"])
    # (as a set: this frame is stored mirrored, as ASIAIR writes them, which a rectangle does not show)
    sep = [min(float(skymap.separation(a[0], a[1], b[0], b[1])) for b in fp["corners"]) * 60 for a in c]
    assert max(sep) < 0.5                                     # arcmin (the solve has a little distortion)


def test_j2000_headers_and_microobservatory_are_not_precessed():
    nina = {"NAXIS1": 2048, "NAXIS2": 2048, "RA": 309.311174627, "DEC": 53.277278621, "EQUINOX": 2000.0,
            "XPIXSZ": 13.5, "FOCALLEN": 4250.0, "ROTATOR": 314.99}
    fp = skymap.footprint(nina, datetime(2026, 9, 27, 3, tzinfo=timezone.utc))
    assert (fp["ra"], fp["dec"]) == (pytest.approx(309.311175), pytest.approx(53.277279))
    assert fp["w"] * 60 == pytest.approx(22.37, abs=0.05)
    mobs = {"NAXIS1": 650, "NAXIS2": 500, "RA": 31.454749, "DEC": 46.812015, "IM_SCALE": 5.0, "XPIXSZ": 13.6,
            "FOCALLEN": 560, "XBINNING": 2}
    fp = skymap.footprint(mobs, datetime(2026, 11, 16, 1, tzinfo=timezone.utc), mobs=True)
    assert (fp["ra"], fp["dec"]) == (pytest.approx(31.454749), pytest.approx(46.812015))
    assert fp["w"] * 3600 / 650 == pytest.approx(5.0, rel=1e-4)            # MicroObservatory's own arcsec-per-pixel key
    assert skymap.footprint({"NAXIS1": 100, "NAXIS2": 100}, WHEN) is None
    assert skymap.footprint({"NAXIS1": 100, "NAXIS2": 100, "RA": 10.0, "DEC": 95.0}, WHEN) is None
    # a broken solution falls back to the mount, never fails
    bad = dict(SZ_LYN, CD1_1=0.0, CD1_2=0.0, CD2_1=0.0, CD2_2=0.0)
    assert skymap.footprint(bad, WHEN)["by"] == "mount"


def test_projection_round_trip_and_east_left():
    v = skymap.View(1000, 600)
    ra = np.array([0.0, 10.0, 350.0, 120.0, 250.0])
    dec = np.array([0.0, 20.0, -40.0, 70.0, -80.0])
    x, y, _ = v.forward(ra, dec)
    r2, d2, inside = v.inverse(x, y)
    assert inside.all()
    assert np.allclose(skymap.separation(ra, dec, r2, d2), 0, atol=1e-6)
    assert x[1] < 500 < x[2]                                   # RA 10 deg is east of 0h: to the left
    assert y[1] < 300                                          # north up
    assert not v.inverse(np.array([2.0]), np.array([2.0]))[2][0]   # a corner of the window is off the oval
    z = skymap.View(1000, 600, 348.5, 57.1, v.scale * 200)
    x, y, _ = z.forward(348.5, 57.1)
    assert (float(x), float(y)) == (pytest.approx(500), pytest.approx(300))
    assert z.radius() < 1.5 and v.radius() == 180.0


def test_star_files_round_trip(tmp_path):
    rng = np.random.default_rng(3)
    ra, dec, mag = rng.uniform(0, 360, 5000), np.degrees(np.arcsin(rng.uniform(-1, 1, 5000))), rng.uniform(8, 11.5,
                                                                                                          5000)
    r, d, m = skymap.unpack_stars(skymap.pack_stars(ra, dec, mag))
    assert np.allclose(r, ra, atol=1e-6) and np.allclose(d, dec, atol=1e-6) and np.allclose(m, mag, atol=0.006)
    p = tmp_path / "deep.bin"
    p.write_bytes(skymap.pack_deep(ra, dec, mag))
    deep = skymap.DeepStars(str(p))
    for ra0, dec0, rad in ((10.0, 20.0, 4.0), (350.0, -60.0, 6.0), (180.0, 88.0, 5.0), (0.5, 0.0, 3.0)):
        r, d, _m = deep.near(ra0, dec0, rad)
        want = skymap.separation(ra, dec, ra0, dec0) <= rad
        got = skymap.separation(r, d, ra0, dec0) <= rad
        assert got.sum() == want.sum()                         # every star within the radius comes back
    (tmp_path / "cut.bin").write_bytes(p.read_bytes()[:-10])
    with pytest.raises(ValueError):
        skymap.DeepStars(str(tmp_path / "cut.bin"))


def test_bundled_sky_data():
    ra, dec, mag = skymap.load_bright()
    assert 40000 < len(ra) < 45000 and mag.max() <= 8.0
    sirius = np.argmin(mag)
    assert (ra[sirius], dec[sirius]) == (pytest.approx(101.29, abs=0.05), pytest.approx(-16.71, abs=0.05))
    lines = skymap.load_lines()
    assert len(lines["names"]) == 89 and len(lines["lines"]) > 100     # 88 + Serpens drawn in two parts
    mw = skymap.load_milky_way()
    assert mw.shape == (skymap.MW_H, skymap.MW_W)
    # the galactic plane is brighter than the galactic pole (NGP: RA 192.86, Dec +27.13)
    def at(r, d):
        return mw[int((90 - d) / 180 * skymap.MW_H), int(r / 360 * skymap.MW_W)]
    assert at(266.4, -29.0) > at(192.86, 27.13) + 60          # toward the galactic centre vs the pole
    assert os.path.exists(os.path.join(skymap.SKY_DIR, "README.md"))


def test_render_and_grid():
    v = skymap.View(400, 240)
    img = skymap.render(v, skymap.load_milky_way(), skymap.stars_near(v, skymap.load_bright(), None))
    assert img.shape == (240, 400, 3) and img.dtype == np.uint8
    assert tuple(img[2, 2]) == skymap.OUT_RGB and img[120, 200].sum() > 0
    assert skymap.ppm(img).startswith(b"P6 400 240 255 ")
    assert skymap.graticule(v) and skymap.graticule(skymap.View(400, 240, 10, 50, v.scale * 50))
    assert skymap.star_limit(v) == pytest.approx(6.0) and skymap.star_limit(v.moved(0, 0, v.scale * 100)) == 11.5
    assert skymap.ra_words(23 * 15 + 7.5) == "23h30m" and skymap.dec_words(-5.5) == "-5°30′"


def test_download_checks_size_and_hash(tmp_path, monkeypatch):
    good = b"x" * 1000
    monkeypatch.setattr(skymap, "DEEP_BYTES", len(good))
    monkeypatch.setattr(skymap, "DEEP_SHA256", hashlib.sha256(good).hexdigest())

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    p = skymap.download_deep(str(tmp_path), opener=lambda req, timeout: Resp(good))
    assert open(p, "rb").read() == good and skymap.deep_ok(p)
    os.remove(p)
    with pytest.raises(ValueError):
        skymap.download_deep(str(tmp_path), opener=lambda req, timeout: Resp(b"y" * 1000))
    assert os.listdir(skymap.deep_dir(str(tmp_path))) == []    # nothing half-kept
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        skymap.download_deep(str(tmp_path), cancel=cancel, opener=lambda req, timeout: Resp(good))
    assert not skymap.deep_ok(skymap.deep_path(str(tmp_path)))


# ---- the catalogue and the page ----------------------------------------------------------------------------------
T0 = datetime(2026, 12, 1, 2, 0, 0)


def lights(folder, n, obj, when=T0, ra=348.47, dec=57.23, extra=None):
    for i in range(n):
        synth.frame(os.path.join(folder, f"Light_{obj}_{i:04d}.fit"), "light", when + timedelta(minutes=i), obj,
                    ra, dec, seed=i, extra=dict({"XPIXSZ": 3.76, "FOCALLEN": 2900}, **(extra or {})))


@pytest.fixture
def lib(tmp_path):
    root = tmp_path / "W"
    lights(str(root / "Variables" / "HD219134" / "30Nov26" / "Lights"), 2, "HD219134")
    lights(str(root / "Variables" / "HD 219134" / "1Dec26" / "Lights"), 2, "HD 219134", T0 + timedelta(days=1))
    # the same frames kept under the star's two names: one field
    lights(str(root / "Variables" / "GSC 03308-00462" / "30Nov26" / "Lights"), 2, "GSC", ra=42.05, dec=50.88)
    lights(str(root / "Variables" / "2MASS J02481220+5052548" / "30Nov26" / "Lights"), 2, "GSC", ra=42.05,
           dec=50.88)
    lights(str(root / "Exoplanet" / "TOI-2046 b" / "28Nov26" / "Lights"), 2, "TOI-2046", T0 - timedelta(days=2),
           ra=6.7, dec=74.4)
    # no position at all
    os.makedirs(root / "Exoplanet" / "TESS" / "6Apr23" / "Lights", exist_ok=True)
    synth.frame(str(root / "Exoplanet" / "TESS" / "6Apr23" / "Lights" / "Light_t_0001.fit"), "light",
                datetime(2023, 4, 6, 14), "TIC 1")
    s = settings.load()
    s["library"] = str(root)
    settings.save(s)
    return str(root)


def test_catalogue_keeps_each_nights_footprint(lib):
    cat = catalogue.read(lib)
    by = {n.target: n for n in cat.nights}
    assert by["HD219134"].fp["by"] == "mount" and by["HD219134"].fp["w"] > 0
    assert by["TESS"].fp is None
    fields, none = data_app.sky_fields(cat.nights)
    assert [n.target for n in none] == ["TESS"]
    gsc = [f for f in fields if "GSC 03308-00462" in f["names"]]
    assert len(gsc) == 1 and sorted(gsc[0]["names"]) == ["2MASS J02481220+5052548", "GSC 03308-00462"]
    groups = skymap.groups([(f["keys"], f["ra"], f["dec"], f) for f in fields])
    hd = [g for g in groups if "hd219134" in g["keys"]]
    assert len(hd) == 1 and len(hd[0]["items"]) == 2           # HD219134 and HD 219134: one star, one place
    assert data_app.group_names(hd[0]) in (["HD 219134"], ["HD219134"])
    assert catalogue.CACHE_VERSION >= 5


@pytest.fixture
def app(lib):
    a = data_app.App(testing=True)
    a.update()
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


def _sky(app):
    app.geometry("1300x820")
    app.show_page(data_app.PAGES.index("Sky map"))
    assert app.jobs.wait(60)
    app.update()
    return app.sky_page


def test_page_order_and_first_view(app):
    assert data_app.PAGES == ("Ingest", "Quality check", "Catalog", "Sky map", "Settings")
    assert data_app.SETTINGS_PAGE == 4 and app.pages[3] is app.sky_page
    sp = _sky(app)
    assert app.title_var.get() == "Sky map"
    assert sp.is_whole() and sp.whole_b.instate(["disabled"]) and sp.minus_b.instate(["disabled"])
    assert sp.fit_b.instate(["disabled"]) and not sp.plus_b.instate(["disabled"])
    assert len(sp.groups) == 3 and app.status_var.get() == "Sky map: 3 targets, 4 nights in view."
    assert sp.nopos_var.get().startswith("1 night with no position")
    sp.list_no_position()
    assert app.list_windows[-1][0] == "Nights with no position" and "TESS" in app.list_windows[-1][1][0]
    # whole sky: targets are dots; nothing warns
    assert sp.items and all(sp.canvas.type(i) == "oval" for i in sp.items)
    assert not any(t.startswith(("⚠", "✖")) for t in (app.status_var.get(), sp.note_var.get()))


def test_select_fit_and_rectangles(app):
    sp = _sky(app)
    g = next(g for g in sp.groups if "hd219134" in g["keys"])
    sp.select(g)
    assert sp.side_title.get() == data_app.group_names(g)[0] and not sp.fit_b.instate(["disabled"])
    sp.fit_selected()
    app.update()
    assert not sp.is_whole() and not sp.whole_b.instate(["disabled"])
    kinds = {sp.canvas.type(i) for i, k in sp.items.items() if k == g["index"]}
    assert kinds == {"polygon"}                                 # zoomed in: true-size fields, not a dot
    assert app.status_var.get() == "Sky map: 1 target, 2 nights in view."   # the count follows the view
    dashed = [i for i, k in sp.items.items() if k == g["index"] and sp.canvas.itemcget(i, "dash")]
    assert dashed                                               # placed by the mount: dashed
    assert "No solve" in " ".join(sp.key.itemcget(i, "text") for i in sp.key.find_all() if
                                  sp.key.type(i) == "text")
    # the night list: hide a night, and open one in the Catalog
    tv = sp.night_tree
    first = tv.get_children()[0]
    f = g["items"][int(first)][3]
    tv.selection_set(first)
    app.update()
    assert not sp.open_night_b.instate(["disabled"])
    f["show"] = False
    sp.redraw()
    assert sum(1 for k in sp.items.values() if k == g["index"]) == 1
    sp.open_night()
    assert app.page_index == data_app.PAGES.index("Catalog")
    assert app.catalogue_page.night is f["nights"][0]
    app.catalogue_page.back()
    sp = _sky(app)
    sp.whole_sky()
    assert sp.is_whole()


def test_filters_zoom_and_color(app):
    sp = _sky(app)
    sp.work.set("Exoplanet")
    sp.fill()
    assert len(sp.groups) == 1 and app.status_var.get() == "Sky map: 1 target, 1 night in view."
    sp.work.set("All")
    sp.find.set("GSC")
    sp.fill()
    assert len(sp.groups) == 1 and len(sp.groups[0]["items"]) == 1
    assert data_app.list_name(sp.groups[0]) == "2MASS J02481220+5052548 (+1 name)"
    sp.find.set("")
    sp.period.set("Last year")
    sp.fill()
    assert sp.groups == [] and sp.side_sub.get().startswith("No nights here")
    sp.period.set("All")
    sp.fill()
    sp.zoom_by(2.0)
    assert sp.view.zoom == pytest.approx(2.0) and not sp.minus_b.instate(["disabled"])
    sp.zoom_by(0.5)
    assert sp.is_whole()
    sp.set_color_by("Age")
    assert sp.by_buttons["Age"].cget("style") == "SegOn.TButton"
    colors = {sp.canvas.itemcget(i, "fill") for i in sp.items}
    assert colors <= {c for _n, _d, c in data_app.AGE_COLORS}
    assert data_app.sky_period("This year", date(2026, 12, 14)) == (date(2026, 1, 1), None)


def test_open_in_catalog_and_credits(app):
    sp = _sky(app)
    sp.select(next(g for g in sp.groups if "toi2046" in "".join(g["keys"])))
    sp.open_in_catalog()
    assert app.page_index == data_app.PAGES.index("Catalog") and app.catalogue_page.find.get() == "TOI-2046 b"
    text = cr.credits_text()
    assert "AT-HYG" in text and "d3-celestial" in text and "CC BY-SA 4.0" in text


def test_deep_note_without_the_faint_catalog(app, monkeypatch):
    monkeypatch.setattr(skymap, "DEEP_SHA256", "")
    sp = _sky(app)
    sp.set_view(348.5, 57.1, sp.view.whole_scale() * 300)
    assert sp.note_var.get().startswith("Stars to magnitude 8 shown here")
    assert not sp.note_var.get().startswith(("⚠", "✖"))


def test_hover_drag_and_wheel(app):
    sp = _sky(app)
    g = sp.groups[0]
    x, y, _ = sp.view.forward(g["ra"], g["dec"])

    class E:
        pass
    e = E()
    e.x, e.y = int(round(float(x))), int(round(float(y)))
    sp.on_motion(e)
    tips = [i for i in sp.canvas.find_withtag("tip") if sp.canvas.type(i) == "text"]
    assert tips and data_app.group_names(g)[0] in sp.canvas.itemcget(tips[0], "text")
    sp.wheel(e, 1)
    assert sp.view.zoom == pytest.approx(1.5)
    before = (sp.view.ra0, sp.view.dec0)
    a, b = E(), E()
    a.x, a.y, b.x, b.y = 300, 300, 380, 340
    sp.on_press(a)
    sp.on_drag(b)
    sp.on_release(b)
    assert (sp.view.ra0, sp.view.dec0) != before and sp.selected is None   # a drag pans, it never selects
    x, y, _ = sp.view.forward(g["ra"], g["dec"])
    e.x, e.y = int(round(float(x))), int(round(float(y)))
    sp.on_press(e)
    sp.on_release(e)
    assert sp.selected is g                                     # a plain click selects


def test_double_click_fits_and_keeps_the_target(app):
    sp = _sky(app)
    g = sp.groups[0]
    x, y, _ = sp.view.forward(g["ra"], g["dec"])
    class E:
        pass
    e = E()
    e.x, e.y = int(round(float(x))), int(round(float(y)))
    sp.on_press(e)
    sp.on_release(e)                                            # first click: selects
    sp.on_double(e)                                             # Tk's double-click: fits
    sp.on_release(e)                                            # its release, in the new view: changes nothing
    assert sp.selected is g and not sp.is_whole()


def test_failed_read_keeps_its_message(app, lib):
    sp = _sky(app)
    os.rename(lib, lib + "_away")
    try:
        app.catalogue_page.stale = True
        app.show_page(data_app.PAGES.index("Ingest"))
        sp = _sky(app)
        assert app.status_var.get().startswith("✖") and "is not there" in app.status_var.get()
    finally:
        os.rename(lib + "_away", lib)


def test_seam_field_sizeless_night_and_hidden_pages(app):
    sp = _sky(app)
    cat = app.catalogue_page.cat
    n0 = cat.nights[0]
    import dataclasses
    seam = dataclasses.replace(n0, target="Seam star", key="seamstar", folder="/x/seam", lights_dir="/x/seam/L",
                               fp={"ra": 180.0, "dec": 0.0, "w": 7.0, "h": 5.0, "pa": 0.0, "by": "solve",
                                   "corners": skymap.corners_from(180.0, 0.0, 7.0, 5.0, 0.0)})
    nosize = dataclasses.replace(n0, folder="/x/ns", lights_dir="/x/ns/L", first=None, n_lights=9,
                                 fp=dict(n0.fp, corners=[], w=0.0, h=0.0))
    cat.nights += [seam, nosize]
    sp.fill()
    gs = next(g for g in sp.groups if "seamstar" in g["keys"])
    assert any(k == gs["index"] and sp.canvas.type(i) == "oval" for i, k in sp.items.items())   # still a dot
    g = next(g for g in sp.groups if any(f[3]["nights"][0] is nosize for f in g["items"]))
    sp.select(g)
    sp.fit_selected()
    kinds = sorted(sp.canvas.type(i) for i, k in sp.items.items() if k == g["index"])
    assert "polygon" in kinds and "rectangle" in kinds             # sized nights as fields, the other a mark
    # hide a night, read the library again: still hidden
    f = next(f for f in sp.fields if f["nights"][0].target == "HD219134")
    f["show"] = False
    sp.fill()
    assert not next(x for x in sp.fields if x["nights"][0].target == "HD219134")["show"]
    # out of sight, the page is not drawn
    app.show_page(data_app.PAGES.index("Ingest"))
    sp.redraw(background=True)
    assert sp._dirty


def test_page_fetches_the_faint_stars_once(app, monkeypatch, tmp_path):
    good = b"z" * 2000
    monkeypatch.setattr(skymap, "DEEP_BYTES", len(good))
    monkeypatch.setattr(skymap, "DEEP_SHA256", hashlib.sha256(good).hexdigest())

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    calls = []
    sp = _sky(app)
    sp.opener = lambda req, timeout: calls.append(1) or Resp(good)
    class FakeDeep:
        def __init__(self, p):
            self.p = p

        def near(self, *a):
            return np.zeros(0), np.zeros(0), np.zeros(0)
    monkeypatch.setattr(skymap, "DeepStars", FakeDeep)
    sp.set_view(348.5, 57.1, sp.view.whole_scale() * 300)
    for _ in range(100):
        app.update()
        if sp._deep is not None:
            break
        import time
        time.sleep(0.02)
    assert calls == [1] and isinstance(sp._deep, FakeDeep) and sp.note_var.get() == ""
    assert open(skymap.deep_path(settings.data_dir()), "rb").read() == good
    assert not [n for n in os.listdir(skymap.deep_dir(settings.data_dir())) if n.endswith(".part")]
    sp.set_view(348.5, 57.1, sp.view.whole_scale() * 200)
    assert calls == [1]                                          # once per PC


def test_download_called_off_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(skymap, "DEEP_BYTES", 3 << 20)
    monkeypatch.setattr(skymap, "DEEP_SHA256", "0" * 64)
    cancel = threading.Event()

    class Slow:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            cancel.set()                                         # closing while the second block is on its way
            return b"q" * n
    with pytest.raises(InterruptedError):
        skymap.download_deep(str(tmp_path), cancel=cancel, opener=lambda req, timeout: Slow())
    assert os.listdir(skymap.deep_dir(str(tmp_path))) == []


def test_odd_headers_are_safe():
    t0 = __import__("time").time()
    h = dict(SZ_LYN, A_ORDER=3000, B_ORDER=1e6)
    assert skymap.footprint(h, WHEN)["by"] == "solve" and __import__("time").time() - t0 < 1.0
    huge = {"NAXIS1": 650, "NAXIS2": 500, "RA": 10.0, "DEC": 10.0, "EQUINOX": 2000.0, "SCALE": 400.0}
    fp = skymap.footprint(huge, WHEN)
    assert fp["corners"] == [] and fp["w"] == 0                  # 72 deg across: not believable, placed only
    assert skymap.footprint({"NAXIS1": 1e300, "NAXIS2": 5, "RA": 1.0, "DEC": 1.0}, WHEN) is None
    nina = {"NAXIS1": 2048, "NAXIS2": 2048, "RA": 309.3, "DEC": 53.3, "EQUINOX": 2000.0, "XPIXSZ": 13.5,
            "FOCALLEN": 4250.0, "ROTATOR": 314.99, "SWCREATE": "N.I.N.A. 3.1.2.9001 (x64)"}
    assert skymap.footprint(nina, WHEN)["pa"] == 0.0             # another program's rotator angle is not used
    nan_eq = {"NAXIS1": 100, "NAXIS2": 100, "RA": 10.0, "DEC": 10.0, "EQUINOX": float("nan")}
    assert skymap.footprint(nan_eq, WHEN)["ra"] != 10.0           # an unreadable equinox: treated as of the date
    eq1950 = skymap.footprint({"NAXIS1": 100, "NAXIS2": 100, "RA": 10.0, "DEC": 10.0, "EQUINOX": 1950.0}, WHEN)
    c = SkyCoord(10 * u.deg, 10 * u.deg, frame=FK5(equinox="J1950")).transform_to(FK5(equinox="J2000"))
    assert float(skymap.separation(eq1950["ra"], eq1950["dec"], c.ra.deg, c.dec.deg)) * 3600 < 2


@pytest.mark.parametrize("extra", [{"LONPOLE": 170.0}, {"CRVAL2": 90.0}])
def test_lonpole_matches_astropy(extra):
    h = {k: v for k, v in SZ_LYN.items() if not k.startswith(("A_", "B_"))}
    h.update(CTYPE1="RA---TAN", CTYPE2="DEC--TAN", **extra)
    fp = skymap.footprint(h, WHEN)
    w = astropy_wcs(h)
    ref = w.all_pix2world([[0.5, 0.5], [6248.5, 0.5], [6248.5, 4176.5], [0.5, 4176.5]], 1)
    sep = skymap.separation(ref[:, 0], ref[:, 1], np.array(fp["corners"])[:, 0], np.array(fp["corners"])[:, 1])
    assert sep.max() * 3600 < 0.05


def test_deep_grid_labels_show_seconds():
    assert skymap.ra_words(121.6250, seconds=True) == "8h06m30s"
    assert skymap.ra_words(121.5, seconds=True) == "8h06m"
    assert skymap.ra_words(7.5) == "0h30m" and skymap.ra_words(359.999) == "0h"


def test_open_in_catalog_resets_results(app):
    sp = _sky(app)
    app.catalogue_page.results.set("Reduced")
    sp.select(next(g for g in sp.groups if "gsc0330800462" in g["keys"] or "2massj024812205052548" in g["keys"]))
    sp.open_in_catalog()
    cp = app.catalogue_page
    assert cp.results.get() == "Any" and cp.find.get() in ("GSC 03308-00462", "2MASS J02481220+5052548")
    assert app.status_var.get().startswith("Showing ") and "also filed as" in app.status_var.get()


def test_closing_never_restarts_the_download_and_a_bad_file_is_not_fetched_again(app, monkeypatch):
    good = b"z" * 2000
    monkeypatch.setattr(skymap, "DEEP_BYTES", len(good))
    monkeypatch.setattr(skymap, "DEEP_SHA256", hashlib.sha256(good).hexdigest())

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    calls = []
    sp = _sky(app)
    sp.opener = lambda req, timeout: calls.append(1) or Resp(good)

    def bad(p):
        raise ValueError("another layout")
    monkeypatch.setattr(skymap, "DeepStars", bad)              # passes size and hash, yet cannot be read
    sp.set_view(348.5, 57.1, sp.view.whole_scale() * 300)
    import time
    for _ in range(100):
        app.update()
        time.sleep(0.02)
    assert calls == [1] and sp._deep_state == "failed"         # fetched once, not again and again
    sp._deep_state = ""
    sp.stop()                                                   # closing
    sp.redraw(background=True)
    app.update()
    assert calls == [1] and sp._deep_state == ""                # no new download while closing


def test_old_part_files_are_swept(tmp_path):
    folder = skymap.deep_dir(str(tmp_path))
    os.makedirs(folder)
    old = os.path.join(folder, "sky_deep.bin.999.part")
    new = os.path.join(folder, "sky_deep.bin.998.part")
    for p in (old, new):
        open(p, "wb").write(b"x")
    os.utime(old, (1, 1))
    skymap.sweep_parts(folder)
    assert not os.path.exists(old) and os.path.exists(new)     # another program's fresh download is left alone


def test_edge_crossing_finds_lines_between_their_points():
    ec = data_app.edge_crossing
    # points 30 px apart straddle the label row at 100: the crossing is found between them
    assert ec([70, 130], [10, 40], 100, 0, 200) == pytest.approx(25.0)
    assert ec([70, 90], [10, 40], 100, 0, 200) is None                 # never reaches the row
    assert ec([70, 130], [10, 40], 100, 30, 200) is None                # crosses outside lo..hi
    assert ec([np.nan, 70, 130], [0, 10, 40], 100, 0, 200) == pytest.approx(25.0)
    assert ec([np.inf, 70, 130], [0, 10, 40], 100, 0, 200) == pytest.approx(25.0)
    assert ec([70, 100, 130], [10, 33, 40], 100, 0, 200) == pytest.approx(33.0)   # a point exactly on the row
    assert ec([100, 100], [10, 40], 100, 0, 200) is None                # a flat segment on the row
    # the first crossing is outside lo..hi, the second inside: the second
    assert ec([70, 130, 70], [-50, -40, 60], 100, 0, 200) == pytest.approx(10.0)
    # a seam jump never counts
    assert ec([70, 130], [10, 40], 100, 0, 200, skip=[True]) is None
    assert ec([5], [1], 100, 0, 200) is None


def _bottom_and_left(c, v):
    texts = [i for i in c.find_withtag("grid") if c.type(i) == "text"]
    dec = [i for i in texts if "°" in c.itemcget(i, "text")]               # Dec numbers carry a degree sign
    bottom = sorted(c.coords(i)[0] for i in texts if i not in dec)
    left = [(c.itemcget(i, "text"), c.coords(i)[1]) for i in dec]
    return bottom, left


def _dense_crossings(v, kind_want, at, lo, hi, along_x):
    """How many grid lines of one kind cross a row/column inside lo..hi: traced densely, seam segments left out."""
    n = 0
    for kind, val, pts in skymap.graticule(v):
        if kind != kind_want:
            continue
        if kind == "ra":
            dec = np.linspace(min(p[1] for p in pts), max(p[1] for p in pts), 4001)
            ra = np.full_like(dec, val)
        else:
            ras = np.array([p[0] for p in pts])
            ra = np.interp(np.linspace(0, len(ras) - 1, 4001), np.arange(len(ras)), np.unwrap(np.radians(ras)))
            ra = np.degrees(ra) % 360.0
            dec = np.full_like(ra, val)
        x, y, lon = v.forward(ra, dec)
        a, b = (y, x) if along_x else (x, y)
        ok = np.isfinite(a[:-1]) & np.isfinite(a[1:]) & ((a[:-1] - at) * (a[1:] - at) <= 0) & (a[:-1] != a[1:])
        ok &= ~(np.abs(np.diff(lon)) > math.pi * 0.9)
        if v.zoom <= 1.6:
            ok &= ~(np.abs(np.diff(x)) > v.width * 0.6)
        k = np.nonzero(ok)[0]
        bb = b[k] + (b[k + 1] - b[k]) * (at - a[k]) / (a[k + 1] - a[k])
        n += bool(np.any((bb > lo) & (bb < hi)))
    return n


def test_zoomed_grid_numbers_every_line(app):
    """1.3.0 reshoot: at about 43 deg across on a big window (Cassiopeia), the bottom row skipped 2h15m, 2h and 0h30m:
    the RA lines' points stepped over the narrow label band. Every RA line that reaches the bottom now has its
    number, evenly spaced (counted against a dense trace of each line, not against edge_crossing itself)."""
    sp = _sky(app)
    c = sp.canvas
    v = skymap.View(2400, 1300, 15.0, 54.0, 2400 / 43.0 * 180.0 / math.pi)
    c.delete("all")
    sp._grid(v, c)
    bottom, left = _bottom_and_left(c, v)

    def p(n):
        return data_app.style.px(c, n)

    want = _dense_crossings(v, "ra", v.height - p(14), p(20), v.width - p(20), along_x=True)
    assert want >= 12 and len(bottom) == want                 # the old band test found 2 of 15 here
    gaps = np.diff(bottom)
    assert gaps.max() < 1.3 * np.median(gaps)
    assert len(left) == _dense_crossings(v, "dec", p(12), p(14), v.height - p(24), along_x=False) and len(left) >= 5


@pytest.mark.parametrize("ra0, dec0, zoom", [(0.0, 20.0, 3.0), (15.0, 54.0, 2.0), (180.0, -30.0, 1.5),
                                             (90.0, 0.0, 1.2)])
def test_low_zoom_dec_numbers_are_never_put_on_the_seam(app, ra0, dec0, zoom):
    """Fable S1: at 1.2x-3x a Dec line's jump across the oval's back seam 'crossed' the left column and got a false
    number (-20 deg where the sky is about +20 deg). Every Dec number now sits where its own line meets the edge."""
    sp = _sky(app)
    c = sp.canvas
    whole = skymap.View(1300, 700).whole_scale()
    v = skymap.View(1300, 700, ra0, dec0, whole * zoom)
    c.delete("all")
    sp._grid(v, c)
    _bottom, left = _bottom_and_left(c, v)
    for text, y in left:
        dec_here = float(v.inverse(np.array([data_app.style.px(c, 12)]), np.array([y + data_app.style.px(c, 7)]))[1][0])
        val = next(val for kind, val, _p in skymap.graticule(v) if kind == "dec" and skymap.dec_words(val) == text)
        assert abs(val - dec_here) < 2.0, (text, dec_here)


def _lit(img):
    return int((img.sum(axis=2) > sum(skymap.SKY_RGB) + 30).sum())


def test_stars_are_sized_for_the_screens_scaling():
    """1.3.0 reshoot: on a 4K screen at 150 % the faint stars were single dim pixels. dot = the screen's scaling makes
    every star as big to the eye as at 100 %."""
    v = skymap.View(400, 240, 348.22, 57.1, 400 / 1.7 * 180.0 / math.pi)
    faint = (np.array([348.40]), np.array([57.2]), np.array([11.4]))
    assert _lit(skymap.render(v, None, faint)) == 1                         # the reported symptom: one pixel
    assert _lit(skymap.render(v, None, faint, dot=1.5)) > 1
    both = (np.array([348.22, 348.40]), np.array([57.1, 57.2]), np.array([5.6, 11.4]))
    one = skymap.render(v, None, both)
    assert _lit(skymap.render(v, None, both, dot=1.5)) > _lit(one) * 1.8
    assert np.array_equal(skymap.render(v, None, both, dot=0.5), one)       # never smaller than at 100 %


def test_star_discs_match_the_pixel_by_pixel_drawing():
    """Fable M2: the discs are stamped with array slices; the picture is the same as the old pixel-by-pixel loop's
    (re-done here as the reference), stars at the edges included."""
    v = skymap.View(300, 200, 348.22, 57.1, 300 / 1.7 * 180.0 / math.pi)
    rng = np.random.default_rng(3)
    ra = 348.22 + rng.uniform(-1.2, 1.2, 300)
    dec = 57.1 + rng.uniform(-0.7, 0.7, 300)
    mag = rng.uniform(4.0, 11.5, 300)
    img = skymap.render(v, None, (ra, dec, mag), dot=1.5).astype(np.float32)
    ref = skymap.render(v, None, (ra, dec, mag * 0 + 99), dot=1.5).astype(np.float32)   # the empty sky
    lim = skymap.star_limit(v)
    x, y, _ = v.forward(ra, dec)
    ok = (x >= 0) & (x < 300) & (y >= 0) & (y < 200) & (mag <= lim)
    star = np.array(skymap.STAR_RGB, np.float32)
    for xx, yy, m in zip(x[ok], y[ok], mag[ok]):
        b = np.float32(np.clip(0.4 + (lim - m) / 6.0, 0.4, 1.0))
        r = min(3.5 * 1.5, max(0.0, (0.35 + (lim - m) * 0.32 + 0.3) * 1.5))
        x0, y0 = int(xx), int(yy)
        ref[y0, x0] = np.maximum(ref[y0, x0], star * b)
        if r >= 0.8:
            ri = int(math.ceil(r))
            for dy in range(-ri, ri + 1):
                for dx in range(-ri, ri + 1):
                    if 0 <= y0 + dy < 200 and 0 <= x0 + dx < 300:
                        f = max(0.0, min(1.0, r + 0.5 - math.hypot(dx, dy)))
                        if f > 0:
                            ref[y0 + dy, x0 + dx] = np.maximum(ref[y0 + dy, x0 + dx], star * b * f)
    assert np.abs(img - np.clip(ref, 0, 255).astype(np.uint8)).max() <= 1


def test_a_line_ending_just_short_of_the_edge_keeps_its_number(app):
    """Fable R2: lines that end or turn a few pixels before the label column/row (no real crossing) lost the number
    the old band rule gave them; the band rule is the fallback. 1300x700 on (15, +54) at 3x: the +40 deg line ends at
    x = 15."""
    sp = _sky(app)
    c = sp.canvas
    whole = skymap.View(1300, 700).whole_scale()
    v = skymap.View(1300, 700, 15.0, 54.0, whole * 3.0)
    c.delete("all")
    sp._grid(v, c)
    _bottom, left = _bottom_and_left(c, v)
    assert "+40°" in [t for t, _y in left]
    v = skymap.View(1300, 700, 0.0, 0.0, whole * 1.1)
    c.delete("all")
    sp._grid(v, c)
    _bottom, left = _bottom_and_left(c, v)
    assert sorted(t for t, _y in left) == sorted(["-30°", "+0°", "+30°"])
    # RA lines that bottom out just above the row (meridians curving back up in a tilted view) keep their numbers
    v = skymap.View(2400, 1300, 300.0, -25.0, skymap.View(2400, 1300).whole_scale() * 1.25)
    c.delete("all")
    sp._grid(v, c)
    bottom, _left = _bottom_and_left(c, v)
    assert len(bottom) == 7
    assert data_app.near_edge([5, 30, 20], [100, 200, 300], (6, 60), 14, 676, True) == 300.0
    assert data_app.near_edge([690, 680], [100, 200], (678, 694), 20, 1280, False) == 100.0
    assert data_app.near_edge([100], [10], (6, 60), 14, 676, True) is None
