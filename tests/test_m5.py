"""SHOBS-DATA M5 (John 3 Dec 2026): the quality check (qc.py) and the flats fix that was going to be 0.4.1."""
import json
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from astropy.io import fits

import ingest
import qc
import settings
from tests import synth

no_vsx = lambda _name: False
no_simbad = lambda _name: None
T0 = datetime(2026, 11, 30, 1, 0, 0)
HD = (348.47, 57.23)


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))


# ---- the flats fix (was 0.4.1) ---------------------------------------------------------------------------------------
def test_unfocused_leftover_flats_never_join_a_night_with_its_own_flats(tmp_path):
    """Real case (2Dec26 ingest): 5 leftover 1Dec26 flats with no FOCUSPOS were offered to both 2Dec26 targets, which
    already had their own focus-matched dawn flats."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    night = datetime(2026, 12, 3, 0, 0)                 # local night of 2 Dec
    for i in range(3):
        synth.frame(os.path.join(src, "L", f"hd_{i}.fit"), "light", night + timedelta(minutes=i), "HD 219134 b", *HD,
                    exptime=0.75, extra={"FOCUSPOS": 6363}, seed=i)
    for i in range(2):
        synth.frame(os.path.join(src, "F", f"own_{i}.fit"), "flat", night + timedelta(hours=9, seconds=i),
                    exptime=0.025, extra={"FOCUSPOS": 6360}, seed=20 + i)
    for i in range(5):                                  # the night before, no lights, no FOCUSPOS
        synth.frame(os.path.join(src, "F", f"left_{i}.fit"), "flat", night - timedelta(hours=14, seconds=-i),
                    exptime=0.0333, seed=40 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = next(g for g in plan.groups if g.kind == "target" and g.label == "HD 219134 b")
    assert sorted(os.path.basename(f.path) for f in hd.flats) == ["own_0.fit", "own_1.fit"]
    loose = [g for g in plan.groups if g.kind == "flats"]
    assert loose and sum(len(g.frames) for g in loose) == 5


def test_unfocused_leftover_flats_still_join_a_night_with_none(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    night = datetime(2026, 12, 3, 0, 0)
    synth.frame(os.path.join(src, "L", "hd.fit"), "light", night, "HD 219134 b", *HD, exptime=0.75,
                extra={"FOCUSPOS": 6363})
    for i in range(2):
        synth.frame(os.path.join(src, "F", f"left_{i}.fit"), "flat", night - timedelta(hours=14, seconds=-i),
                    exptime=0.0333, seed=40 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = next(g for g in plan.groups if g.kind == "target" and g.label == "HD 219134 b")
    assert len(hd.flats) == 2


# ---- synthetic star fields -------------------------------------------------------------------------------------------
RA0, DEC0 = 42.05, 50.88            # field centre
SCALE = 2.0                         # arcsec per pixel
NY, NX = 160, 220


def _stars(n=40, seed=3):
    rng = np.random.default_rng(seed)
    ra = RA0 + (rng.random(n) - 0.5) * NX * SCALE / 3600 / np.cos(np.radians(DEC0)) * 0.85
    dec = DEC0 + (rng.random(n) - 0.5) * NY * SCALE / 3600 * 0.85
    flux = 10 ** rng.uniform(3.6, 5.0, n)
    return ra, dec, flux


def star_frame(path, when, dim=0.0, flip=False, shift=(0.0, 0.0), fwhm=2.5, elong=1.0, target=None, peak_target=None,
               exptime=60.0, sky=800.0, seed=0):
    """A mono frame with a TAN WCS. dim: magnitudes of cloud; flip: the field turned 180° (a meridian flip)."""
    rng = np.random.default_rng(seed)
    ra, dec, flux = _stars()
    if target is not None:
        ra, dec, flux = np.r_[ra, target[0]], np.r_[dec, target[1]], np.r_[flux, target[2]]
    cd = SCALE / 3600
    sgn = -1 if flip else 1
    h = fits.Header()
    h.update({"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRVAL1": RA0 + shift[0], "CRVAL2": DEC0 + shift[1],
              "CRPIX1": NX / 2 + 0.5, "CRPIX2": NY / 2 + 0.5, "CD1_1": -cd * sgn, "CD1_2": 0.0, "CD2_1": 0.0,
              "CD2_2": cd * sgn})
    from astropy.wcs import WCS
    w = WCS(h)
    x, y = w.all_world2pix(ra, dec, 0)
    yy, xx = np.mgrid[0:NY, 0:NX]
    img = np.full((NY, NX), sky, dtype=np.float64)
    sx = fwhm / 2.355 * elong
    sy = fwhm / 2.355
    for xi, yi, fi in zip(x, y, flux * 10 ** (-0.4 * dim)):
        if -5 < xi < NX + 5 and -5 < yi < NY + 5:
            img += fi / (2 * np.pi * sx * sy) * np.exp(-0.5 * (((xx - xi) / sx) ** 2 + ((yy - yi) / sy) ** 2))
    img = rng.poisson(np.clip(img, 0, None)).astype(np.float64)
    img = np.clip(img, 0, 65535).astype(np.uint16)
    for k, v in {"IMAGETYP": "Light", "EXPTIME": exptime, "DATE-OBS": when.strftime("%Y-%m-%dT%H:%M:%S"),
                 "OBJECT": "2MASS J02481220+5052548", "XPIXSZ": 3.76, "FOCALLEN": 388.0, "XBINNING": 1,
                 "INSTRUME": "ZWO ASI2600MC Air", "GAIN": 100, "OFFSET": 50}.items():
        h[k] = v
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fits.PrimaryHDU(img, h).writeto(path, overwrite=True)
    return path


def night(tmp_path, n=40, dims=None, flip_at=None, gap_at=None, target=True, **kw):
    folder = tmp_path / "W" / "Variables" / "S033" / "2Dec26"
    paths = []
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    for i in range(n):
        if gap_at is not None and i == gap_at:
            t += timedelta(minutes=25)
        d = dims(i) if dims else 0.0
        tg = (qc.coords_from_name("2MASS J02481220+5052548") + (3e4,)) if target else None
        paths.append(star_frame(str(folder / "Lights" / f"Light_{i:04d}.fit"), t, dim=d,
                                flip=flip_at is not None and i >= flip_at, target=tg, seed=i, **kw))
        t += timedelta(minutes=2)
    return str(folder), paths


def test_clear_night_is_worth_reducing(tmp_path):
    folder, paths = night(tmp_path)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["verdict"] == qc.OK, r["summary"]
    assert r["n_cloud"] == 0
    assert max(f["starlight_lost_mag"] for f in r["frames"]) < 0.1
    assert dict(r["checks"])["Target on the frame"] == "All 40 frames"


def test_cloud_is_measured_in_magnitudes(tmp_path):
    folder, paths = night(tmp_path, dims=lambda i: 0.8 if 10 <= i < 20 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    lost = [f["starlight_lost_mag"] for f in r["frames"]]
    assert all(abs(v - 0.8) < 0.1 for v in lost[10:20]), lost
    assert all(v < 0.1 for v in lost[:10] + lost[20:])
    assert r["n_cloud"] == 10 and r["verdict"] == qc.MARGINAL      # 25 % > 20 %


def test_mostly_cloud_is_dont_bother(tmp_path):
    folder, paths = night(tmp_path, dims=lambda i: 1.5 if i >= 5 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["verdict"] == qc.BAD and "Not worth reducing" in r["summary"]


def test_limits_come_from_settings(tmp_path):
    folder, paths = night(tmp_path, dims=lambda i: 0.8 if 10 <= i < 20 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {"qc_cloud_mag": 1.0}, ask=no_simbad)
    assert r["n_cloud"] == 0 and r["verdict"] == qc.OK
    r = qc.check(paths, "2MASS J02481220+5052548", {"qc_marginal_pct": 30, "qc_bother_pct": 90}, ask=no_simbad)
    assert r["verdict"] == qc.OK


def test_meridian_flip_is_named_and_does_not_look_like_cloud(tmp_path):
    folder, paths = night(tmp_path, flip_at=20, gap_at=20)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 0, [f["starlight_lost_mag"] for f in r["frames"]]
    assert "the meridian flip" in dict(r["checks"])["Gaps"]
    assert r["gaps"][0]["meridian_flip"] is True


def test_plain_gap_is_a_gap(tmp_path):
    folder, paths = night(tmp_path, gap_at=15)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    g = dict(r["checks"])["Gaps"]
    assert g.startswith("One:") and "meridian" not in g and "(27 min)" in g


def test_target_over_the_linear_limit(tmp_path):
    folder, paths = night(tmp_path)
    r = qc.check(paths, "2MASS J02481220+5052548", {"qc_linear": "typed", "qc_linear_adu": 1000}, ask=no_simbad)
    assert "over the linear limit (1,000, typed in Settings) on 40 frames" in dict(r["checks"])["Target brightness"]
    assert r["verdict"] == qc.BAD                     # no usable frame left


def test_unknown_target_is_not_judged_not_a_failure(tmp_path):
    folder, paths = night(tmp_path, target=False)
    r = qc.check(paths, "Some Star", {}, ask=no_simbad)
    assert dict(r["checks"])["Target on the frame"].startswith("Not judged")
    assert r["verdict"] == qc.OK


def test_simbad_answer_is_cached_with_proper_motion(tmp_path):
    calls = []

    def ask(name):
        calls.append(name)
        return (348.3207, 57.1684, 2075.0, 419.0)
    assert qc.target_position("HD 219134 b", ask=ask)[4] == "SIMBAD"
    assert qc.target_position("HD 219134 b", ask=ask)[4] == "SIMBAD (remembered)"
    assert calls == ["HD 219134"]
    ra, dec = qc.at_epoch((348.3207, 57.1684, 2075.0, 419.0), datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert abs((ra - 348.3207) * np.cos(np.radians(57.17)) * 3600 - 55.0) < 1.0   # ~2″/yr for ~27 yr
    assert qc.target_position("Nowhere", ask=no_simbad) is None


def test_j_names():
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    assert abs(ra - 42.050833) < 1e-5 and abs(dec - 50.881889) < 1e-5
    assert qc.coords_from_name("APASS J024812.2+505255") is not None
    assert qc.coords_from_name("HD 219134") is None
    assert qc.star_name("HD 219134 b") == "HD 219134" and qc.star_name("TOI-2046b") == "TOI-2046"
    assert qc.star_name("BL Cam") == "BL Cam"


def test_short_exposures_do_not_judge_the_sky(tmp_path):
    folder, paths = night(tmp_path, n=25, exptime=0.75)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert dict(r["checks"])["Sky level"].startswith("Not judged")


def test_stretched_stars_are_a_plain_note(tmp_path):
    folder, paths = night(tmp_path, n=25, elong=2.2, fwhm=3.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert "25 frames over 1.5" in dict(r["checks"])["Star shape"]
    assert r["verdict"] == qc.OK and any("Stretched" in n for n in r["notes"])
    assert not any(n.startswith(("⚠", "✖")) for n in r["notes"])


def test_unreadable_frame_is_skipped_and_said(tmp_path):
    folder, paths = night(tmp_path, n=22)
    with open(paths[3], "r+b") as fh:
        fh.truncate(5000)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["skipped"] == [os.path.basename(paths[3])] and r["n_frames"] == 21
    assert "1 could not be read" in dict(r["checks"])["Frames"]


def test_frames_are_never_changed(tmp_path):
    folder, paths = night(tmp_path, n=22)
    before = {p: (os.path.getsize(p), os.path.getmtime(p), open(p, "rb").read()) for p in paths}
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    qc.write(folder, r)
    for p, (s, m, b) in before.items():
        assert os.path.getsize(p) == s and os.path.getmtime(p) == m and open(p, "rb").read() == b
    assert sorted(os.listdir(folder)) == ["Lights", qc.RESULT_NAME]


def test_results_file_round_trip_and_outside_folders(tmp_path):
    folder, paths = night(tmp_path, n=22)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    qc.write(folder, r)
    got = qc.read(folder)
    assert got["verdict"] == r["verdict"] and got["folder"] == folder and len(got["frames"]) == 22
    out = str(tmp_path / "tester")
    os.makedirs(out)
    p = qc.write(out, r, in_library=False)
    assert os.listdir(out) == [] and p.startswith(settings.data_dir())
    assert qc.read(out, in_library=False)["verdict"] == r["verdict"]


def test_damaged_or_newer_results_file(tmp_path):
    f = tmp_path / "n"
    f.mkdir()
    (f / qc.RESULT_NAME).write_text("{not json")
    assert "can't be read" in qc.read(str(f))["problem"]
    (f / qc.RESULT_NAME).write_text(json.dumps({"format": qc.FORMAT, "format_version": 99, "verdict": "ok"}))
    assert "newer" in qc.read(str(f))["problem"]
    assert qc.read(str(tmp_path / "none")) is None


def test_limits_are_checked():
    lim = qc.limits({"qc_cloud_mag": "x", "qc_marginal_pct": 90, "qc_bother_pct": 50, "qc_gap_min": -3,
                     "qc_linear": "elsewhere", "qc_linear_adu": "12,345"})
    assert lim["qc_cloud_mag"] == 0.5 and lim["qc_gap_min"] == 10
    assert (lim["qc_marginal_pct"], lim["qc_bother_pct"]) == (20, 80)      # a nonsense pair: both defaults
    assert lim["qc_linear"] == "flux" and lim["qc_linear_adu"] == 12345


def test_flux_profile_linear_limit(tmp_path):
    import shobs_profile as sp
    folder, paths = night(tmp_path, n=22)
    h = dict(fits.getheader(paths[0]))
    key = sp.setup_key(h)
    doc = {"format": sp.CAMERA_FORMAT, "format_version": 1, "camera_id": key["camera_id"],
           "values": {"linear_limit_adu": sp.record(60931, "ADU", "measured")}}
    path = sp.profile_path("cameras", key["camera_id"])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(sp.dumps(doc))
    v, words = qc.flux_linear_limit(h)
    assert v == 60931 and key["camera_id"] in words
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert "60,931, SHOBS-FLUX profile" in dict(r["checks"])["Target brightness"]


# ---- the window ----------------------------------------------------------------------------------------------------
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


@pytest.fixture
def app(tmp_path, monkeypatch):
    import tkinter as tk
    import data_app
    monkeypatch.setattr(qc, "ask_simbad", no_simbad)
    monkeypatch.setattr(qc.check, "__defaults__", (None, None, no_simbad))
    a = data_app.App(testing=True)
    a.update()
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


def _library_with_nights(tmp_path):
    folder, paths = night(tmp_path, n=22, dims=lambda i: 0.9 if i >= 12 else 0.0)
    lib = str(tmp_path / "W")
    return lib, folder


@needs_display
def test_quality_page_runs_checks_and_shows_the_night(app, tmp_path):
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.refresh_gates()
    assert not app.step_buttons[data_app.QUALITY_PAGE].instate(["disabled"])
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    q = app.quality_page
    assert len(q.items) == 1
    iid = next(iter(q.items))
    assert q.tree.set(iid, "quality") == "Not checked"
    assert q.run_button.instate(["disabled"]) and "Tick" in q.run_why()
    q.toggle([iid])
    assert q.tree.set(iid, "tick") == data_app.TICK_ON and q.run_button.cget("text") == "Run checks (1 night)"
    assert not q.run_button.instate(["disabled"])
    before = sorted(os.listdir(os.path.join(folder, "Lights")))
    q.run_button.invoke()
    assert app.jobs.busy and not q.stop_button.instate(["disabled"])
    assert app.jobs.wait(120)
    assert sorted(os.listdir(os.path.join(folder, "Lights"))) == before
    assert os.path.exists(os.path.join(folder, qc.RESULT_NAME))
    iid = next(iter(q.items))
    assert q.tree.set(iid, "quality") == "✖ Don't bother"                 # 10 of 22 usable < 20
    assert "Don't bother" in q.head.get() and q.checks.get_children()
    app.update()
    assert q.canvas.find_all()                                          # the strips were drawn
    # checked: Run checks greyed for it, Check again works on the selection
    q.toggle([iid])
    assert q.run_button.instate(["disabled"]) and "Check again" in q.run_why()
    q.tree.selection_set([iid])
    assert not q.again_button.instate(["disabled"])
    # Show: Not checked hides it
    q.show.set("Not checked")
    q.fill()
    assert not q.items


@needs_display
def test_settings_qc_limits(app, tmp_path):
    import data_app
    lib = str(tmp_path / "W")
    os.makedirs(lib)
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(data_app.SETTINGS_PAGE)
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    assert sp.qbox.winfo_ismapped() or sp._fbox_shown
    assert sp.save_why() == "Nothing has changed."
    sp.qvars["qc_cloud_mag"].set("0.7")
    assert sp.save_why() == ""
    sp.qvars["qc_bother_pct"].set("10")
    assert "bigger than" in sp.save_why() and sp.save_button.instate(["disabled"]) is not None
    sp.qvars["qc_bother_pct"].set("85")
    sp.qc_linear.set("typed")
    assert "Type the linear limit" in sp.save_why()
    sp.qc_linear_adu.set("40,000")
    assert sp.save_why() == ""
    sp.save()
    got = settings.load()
    assert got["qc_cloud_mag"] == 0.7 and got["qc_bother_pct"] == 85 and got["qc_linear_adu"] == 40000
    assert qc.limits(got)["qc_linear"] == "typed"
    assert not sp.qc_defaults_button.instate(["disabled"])
    sp.qc_defaults()
    assert sp.qvars["qc_cloud_mag"].get() == "0.5" and sp.qc_linear.get() == "flux"


def test_a_sinking_target_is_not_taken_for_cloud(tmp_path):
    """Extinction (0.2 mag per airmass) is put back before the cloud test: frames that dim only as the airmass rises
    from 1.0 to 2.6 are not cloud-hit (without the correction the last frames would lose ~0.32 mag)."""
    folder = tmp_path / "W" / "Variables" / "S" / "2Dec26"
    paths = []
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    for i in range(30):
        x = 1.0 + 1.6 * i / 29
        p = star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(minutes=4 * i),
                       dim=qc.EXTINCTION * (x - 1.0), seed=i)
        with fits.open(p, mode="update") as hd:
            hd[0].header["AIRMASS"] = x
        paths.append(p)
    r = qc.check(paths, "Star", {}, ask=no_simbad)
    assert max(f["starlight_lost_mag"] for f in r["frames"]) < 0.08, [f["starlight_lost_mag"] for f in r["frames"]]
    assert r["frames"][-1]["airmass"] == 2.6


def test_airmass_from_site_and_wcs():
    from astropy.wcs import WCS
    h = {"SITELAT": 35.3, "SITELONG": -81.94}
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [42.05, 50.88]
    w.wcs.crpix = [50, 50]
    w.wcs.cdelt = [-0.001, 0.001]
    x = qc.airmass_of(h, w, (100, 100), datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc))
    assert 2.1 < x < 2.4                                    # altitude ~26°
    assert qc.airmass_of({}, w, (100, 100), datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)) is None
