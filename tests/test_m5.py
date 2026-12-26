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
    assert g.startswith("One:") and "meridian" not in g and "(26 min)" in g      # end of one to start of next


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
    assert qc.target_position("HD 219134 b", ask=ask)[0][4] == "SIMBAD"
    assert qc.target_position("HD 219134 b", ask=ask)[0][4] == "SIMBAD (remembered)"
    assert calls == ["HD 219134"]
    ra, dec = qc.at_epoch((348.3207, 57.1684, 2075.0, 419.0), datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert abs((ra - 348.3207) * np.cos(np.radians(57.17)) * 3600 - 55.0) < 1.0   # ~2″/yr for ~27 yr
    pos, why = qc.target_position("Nowhere", ask=no_simbad)
    assert pos is None and "did not answer" in why
    pos, why = qc.target_position("Nowhere", ask=lambda _n: qc.NOT_KNOWN)
    assert pos is None and "does not know" in why


def test_j_names():
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    assert abs(ra - 42.050833) < 1e-5 and abs(dec - 50.881889) < 1e-5
    assert qc.coords_from_name("APASS J024812.2+505255") is not None
    assert qc.coords_from_name("HD 219134") is None
    assert qc.star_name("HD 219134 b") == "HD 219134" and qc.star_name("TOI-2046b") == "TOI-2046"
    assert qc.star_name("BL Cam") == "BL Cam"
    assert qc.star_name("TOI-3462.01") == "TOI-3462" and qc.star_name("NGC 7000 d") == "NGC 7000 d"
    assert qc.coords_from_name("2MASS J02486020+5052548") is None             # 60 seconds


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


def test_most_frames_unreadable_is_not_checked(tmp_path):
    folder, paths = night(tmp_path, n=22)
    for p in paths[:12]:
        with open(p, "r+b") as fh:
            fh.truncate(5000)
    with pytest.raises(qc.NotChecked):
        qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    with pytest.raises(qc.NotChecked):
        qc.check([], "x", {}, ask=no_simbad)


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
    assert v == 60931 and "ZWO ASI2600MC" in words and key["camera_id"] not in words
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert "60,931, SHOBS-FLUX's profile of" in dict(r["checks"])["Target brightness"]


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
    assert q.tree.set(iid, "quality") == "Marginal"     # 10 of 22 cloud-hit (1.1.0: plain words; minimum 3)
    assert "Marginal" in q.head.get() and q.checks.get_children()
    app.update()
    assert q.canvas.find_all()                                          # the strips were drawn
    # checked: Run checks greyed for it, Check again works on the selection
    q.toggle([iid])                      # 1.1.0 (reshoot nit): a checked night's box never ticks, and says why
    assert q.tree.set(iid, "tick") == data_app.TICK_OFF and q.items[iid]["folder"] not in q.ticked
    assert "Check again" in app.status_var.get() and q.run_button.instate(["disabled"])
    q.tree.selection_set([iid])
    assert not q.again_button.instate(["disabled"])
    # Show: Not checked keeps the night just checked listed until Refresh (John 4 Dec), then hides it
    q.show.set("Not checked")
    q.fill()
    assert app.jobs.wait(30)
    assert len(q.items) == 1
    q.refresh_list()
    assert app.jobs.wait(30)
    app.update()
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
    h = {"SITELAT": 35.3, "SITELONG": -81.94}
    when = datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)
    x = qc.airmass_of(h, (42.05, 50.88), when)
    assert 2.1 < x < 2.4                                    # altitude ~26°
    assert abs(qc.airmass_of({"SITELAT": "35 18 10", "SITELONG": -81.94}, (42.05, 50.88), when) - x) < 0.01
    assert qc.airmass_of({}, (42.05, 50.88), when) is None


# ---- the review's cases (Fable, 3 Dec 2026) -------------------------------------------------------------------------
def test_review_m1_starless_frames_are_cloud_not_clear(tmp_path):
    folder, paths = night(tmp_path, n=50, dims=lambda i: 12.0 if i >= 20 else 0.0)   # the last 30: no stars at all
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["verdict"] == qc.MARGINAL and r["n_cloud"] == 30, (r["summary"], r["n_cloud"])   # 60 %, 20 usable
    assert "Clear" not in r["summary"]
    assert "too few stars to measure" in dict(r["checks"])["Clouds"]
    folder2, paths2 = night(tmp_path / "b", n=25, dims=lambda i: 12.0)               # every frame starless
    r = qc.check(paths2, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["verdict"] == qc.BAD and r["summary"].startswith("No stars on any frame")


def test_review_m2_a_whole_flipped_pointing_under_cloud_shows(tmp_path):
    folder, paths = night(tmp_path, n=50, flip_at=25, gap_at=25, dims=lambda i: 1.5 if i >= 25 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    lost = [f["starlight_lost_mag"] for f in r["frames"]]
    assert all(v is not None and abs(v - 1.5) < 0.15 for v in lost[25:]), lost[25:]
    assert r["n_cloud"] == 25 and r["verdict"] == qc.MARGINAL


def test_review_m3_a_shorter_exposure_is_not_cloud(tmp_path):
    folder = tmp_path / "W" / "Variables" / "S" / "2Dec26"
    paths = []
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    for i in range(40):
        exp = 60.0 if i < 20 else 30.0
        paths.append(star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(minutes=2 * i),
                                dim=0.0 if i < 20 else 0.7526, exptime=exp, seed=i))       # half the light in 30 s
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 0 and r["verdict"] == qc.OK, [f["starlight_lost_mag"] for f in r["frames"]]


def test_review_m3_another_filter_is_its_own_pointing(tmp_path):
    folder, paths = night(tmp_path, n=40, dims=lambda i: 1.2 if i % 2 else 0.0)        # B is 1.2 mag fainter than V
    for i, p in enumerate(paths):
        with fits.open(p, mode="update") as hd:
            hd[0].header["FILTER"] = "B" if i % 2 else "V"
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 0, [f["starlight_lost_mag"] for f in r["frames"]]


def test_review_s3_s4_no_neighbour_and_no_hot_pixel_as_the_target(tmp_path):
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    folder = tmp_path / "W" / "Variables" / "S" / "2Dec26"
    paths = []
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    for i in range(25):
        p = star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(minutes=2 * i), seed=i,
                       target=(ra + 40 / 3600 / np.cos(np.radians(dec)), dec, 3e6))          # a bright star 40″ away
        paths.append(p)
    r = qc.check(paths, "2MASS J02481220+5052548", {"qc_linear": "typed", "qc_linear_adu": 30000}, ask=no_simbad)
    assert "Not judged: the target was not found" in dict(r["checks"])["Target brightness"]
    assert r["verdict"] == qc.OK
    # a hot pixel inside the target's own pixels does not make its peak
    p = star_frame(str(tmp_path / "hp.fit"), t, target=(ra, dec, 3e4))
    with fits.open(p, mode="update") as hd:
        w = __import__("astropy.wcs", fromlist=["WCS"]).WCS(hd[0].header)
        x, y = w.all_world2pix(ra, dec, 0)
        hd[0].data[int(round(float(y))), int(round(float(x)))] = 65535
    f = qc.measure_frame(p)
    on, peak = qc.find_target(f, (ra, dec))
    assert on and peak < 30000, peak


def test_review_s5_a_place_far_from_the_frames_is_not_believed_nor_cached(tmp_path):
    folder, paths = night(tmp_path, n=22, target=False)
    r = qc.check(paths, "Some Star", {}, ask=lambda _n: (180.0, -30.0, 0.0, 0.0))
    assert "from where these frames point" in dict(r["checks"])["Target on the frame"]
    assert r["verdict"] == qc.OK
    assert "some star" not in qc._target_cache()


def test_review_s6_back_to_back_long_exposures_have_no_gaps(tmp_path):
    folder = tmp_path / "W" / "Variables" / "S" / "2Dec26"
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    paths = [star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(seconds=905 * i), exptime=900.0,
                        seed=i) for i in range(22)]
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert dict(r["checks"])["Gaps"] == "None over 10 min"


def test_review_s7_outside_folders_take_lights_only(tmp_path):
    folder, paths = night(tmp_path, n=3)
    lights = os.path.dirname(paths[0])
    synth.frame(os.path.join(lights, "Dark_0001.fit"), "dark", T0, exptime=60)
    synth.frame(os.path.join(lights, "Flat_0001.fit"), "flat", T0, exptime=0.01)
    with open(os.path.join(lights, "._Light_0000.fit"), "wb") as fh:
        fh.write(b"\x00\x05\x16\x07 apple double")
    assert sorted(os.path.basename(p) for p in qc.light_files([lights])) == sorted(
        os.path.basename(p) for p in paths)


def test_review_s12_dark_flats_alone_are_not_own_flats(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    night0 = datetime(2026, 12, 3, 0, 0)
    synth.frame(os.path.join(src, "L", "hd.fit"), "light", night0, "HD 219134 b", *HD, exptime=0.75,
                extra={"FOCUSPOS": 6363})
    synth.frame(os.path.join(src, "F", "df.fit"), "darkflat", night0 + timedelta(hours=9), exptime=0.025)
    for i in range(2):
        synth.frame(os.path.join(src, "F", f"left_{i}.fit"), "flat", night0 - timedelta(hours=14, seconds=-i),
                    exptime=0.0333, seed=40 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = next(g for g in plan.groups if g.kind == "target" and g.label == "HD 219134 b")
    assert sorted(os.path.basename(f.path) for f in hd.flats) == ["df.fit", "left_0.fit", "left_1.fit"]


def test_review_n4_nan_is_written_as_null(tmp_path):
    p = qc.write(str(tmp_path), {"verdict": "ok", "x": float("nan"), "y": [float("inf")]})
    text = open(p).read()
    assert "NaN" not in text and "Infinity" not in text


@needs_display
def test_review_window_cases(app, tmp_path):
    import shutil
    import time as _time
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.refresh_gates()
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    q = app.quality_page
    iid = next(iter(q.items))
    # S2: a results file from a newer SHOBS-DATA is never written over
    with open(os.path.join(folder, qc.RESULT_NAME), "w") as fh:
        json.dump({"format": qc.FORMAT, "format_version": 9, "verdict": "ok"}, fh)
    q.fill()
    assert app.jobs.wait(30)
    iid = next(iter(q.items))
    q.toggle([iid])                      # 1.1.0 (reshoot nit): its box does not tick; the status says why
    assert q.run_button.instate(["disabled"]) and "newer SHOBS-DATA" in app.status_var.get()
    q.tree.selection_set([iid])
    assert "newer SHOBS-DATA" in q.again_why()
    os.remove(os.path.join(folder, qc.RESULT_NAME))
    q.fill()
    assert app.jobs.wait(30)
    q.toggle([next(iter(q.items))])      # not checked now: its box ticks
    # S8: a tick hidden by Show says so
    q.show.set("Checked")
    q.fill()
    assert app.jobs.wait(30)
    assert "hidden" in q.run_why()
    q.show.set("All nights")
    q.fill()
    assert app.jobs.wait(30)
    # check it, then S10: the heading colour of an unchecked row is the plain one
    q.run_button.invoke()
    assert app.jobs.wait(120)
    # M4: a frame dated years off does not hang the drawing
    res = qc.read(folder)
    res["frames"][0]["time"] = "2000-01-01T00:00:00Z"
    q.result = res
    t0 = _time.time()
    q.draw()
    assert _time.time() - t0 < 2 and len(q.canvas.find_all()) < 3000
    # S1: the Lights folder gone: Check again greyed with the reason, the old result kept
    shutil.move(os.path.join(folder, "Lights"), os.path.join(folder, "Lights_away"))
    q.fill()
    assert app.jobs.wait(30)
    iid = next(iter(q.items))
    q.tree.selection_set([iid])
    assert "not there" in q.again_why()
    assert qc.read(folder)["verdict"]
    shutil.move(os.path.join(folder, "Lights_away"), os.path.join(folder, "Lights"))
    # N1: an added folder can be taken off the list
    out = tmp_path / "tester" / "Lights"
    star_frame(str(out / "a.fit"), datetime(2026, 12, 3, tzinfo=timezone.utc))
    app.prefs["qc_outside"] = [str(tmp_path / "tester")]
    q.fill()
    assert app.jobs.wait(30)
    oid = next(i for i, r in q.items.items() if not r["library"])
    q.tree.selection_set([oid])
    assert q.remove_why() == ""
    app.update()
    assert not q.remove_button.instate(["disabled"])             # the buttons follow the selection by themselves
    q.remove_button.invoke()
    assert app.jobs.wait(30)
    assert not any(not r["library"] for r in q.items.values()) and app.prefs["qc_outside"] == []
    q.tree.selection_set([next(iter(q.items))])
    assert "Select a folder you added" in q.remove_why()


@needs_display
def test_review_s9_nan_in_a_box_greys_save(app, tmp_path):
    lib = str(tmp_path / "W")
    os.makedirs(lib)
    app.prefs["library"] = lib
    settings.save(app.prefs)
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    for bad in ("nan", "inf", "1e999"):
        sp.qvars["qc_min_usable"].set(bad)
        assert sp.save_why() == "Each quality-check box needs a number."
    sp.qvars["qc_min_usable"].set("20")
    sp.qvars["qc_cloud_mag"].set("0.5004")
    sp.save()
    assert sp.save_why() == "Nothing has changed."                     # N11: kept as it is stored
    sp.qvars["qc_marginal_pct"].set("150")
    assert sp.save_why() == "The Marginal share box must be 1 to 99."


# ---- check 2's cases (Fable, 3 Dec 2026) ----------------------------------------------------------------------------
def test_check2_s1_a_short_clear_night_is_not_called_cloudy(tmp_path):
    folder, paths = night(tmp_path, n=10)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["verdict"] == qc.OK, r["summary"]          # 1.1.0 (DATA-12): a short clear run is worth reducing
    assert "Cloud" not in r["summary"]
    r = qc.check(paths, "2MASS J02481220+5052548", {"qc_min_usable": 20}, ask=no_simbad)
    assert r["verdict"] == qc.BAD and r["summary"].startswith("A short run: 10 frames"), r["summary"]


def test_data12_three_frames_for_an_aavso_point_are_enough(tmp_path):
    folder, paths = night(tmp_path, n=3)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["verdict"] == qc.OK and qc.VERDICT_WORDS[r["verdict"]] == "Worth reducing", r["summary"]


def test_data12_an_old_saved_minimum_of_20_goes_once(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path))
    settings.save({"qc_min_usable": 20})
    p = settings.load()
    assert "qc_min_usable" not in p and qc.limits(p)["qc_min_usable"] == 3
    p["qc_min_usable"] = 20                           # typed again after 1.1.0: kept
    settings.save(p)
    assert settings.load()["qc_min_usable"] == 20


def test_s11_verdict_words_are_plain_and_target_trouble_keeps_its_warning():
    assert qc.VERDICT_WORDS == {qc.OK: "Worth reducing", qc.MARGINAL: "Marginal", qc.BAD: "Not worth reducing"}
    assert not any(c in w for w in qc.VERDICT_WORDS.values() for c in "✔⚠✖")
    src = open(qc.__file__, encoding="utf-8").read()
    assert 'notes.append(f"⚠ The target is off the frame' in src and \
        'notes.append(f"⚠ The target is at or over the linear limit' in src


def test_check2_s2_no_wcs_night_with_a_flip(tmp_path):
    folder, paths = night(tmp_path, n=30, flip_at=12, gap_at=12)
    for p in paths:
        with fits.open(p, mode="update") as hd:
            for k in ("CTYPE1", "CTYPE2"):
                del hd[0].header[k]
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["matched_by"] == "pixels" and r["n_cloud"] == 0, [f["starlight_lost_mag"] for f in r["frames"]]
    assert r["verdict"] == qc.OK


def test_check2_s3_a_night_mostly_without_wcs_is_matched_by_pixels(tmp_path):
    folder, paths = night(tmp_path, n=30, dims=lambda i: 1.5 if 10 <= i < 20 else 0.0)
    for p in paths[4:]:
        with fits.open(p, mode="update") as hd:
            for k in ("CTYPE1", "CTYPE2"):
                del hd[0].header[k]
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["matched_by"] == "pixels" and r["n_cloud"] == 10 and r["verdict"] == qc.MARGINAL


def test_check2_s4_another_field_is_not_cloud(tmp_path):
    folder, paths = night(tmp_path, n=20)
    global RA0
    keep = RA0
    try:
        RA0 = keep + 2.0                                    # a second field, 2° away
        f2, p2 = night(tmp_path / "other", n=20)
    finally:
        RA0 = keep
    for p in p2:                                            # shot two hours later
        with fits.open(p, mode="update") as hd:
            t = datetime.fromisoformat(hd[0].header["DATE-OBS"]) + timedelta(hours=2)
            hd[0].header["DATE-OBS"] = t.strftime("%Y-%m-%dT%H:%M:%S")
    r = qc.check(paths + p2, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 0, [f["starlight_lost_mag"] for f in r["frames"]]
    assert any("another field" in n for n in r["notes"])


def test_check2_s5_interleaved_filters_still_see_thin_cloud(tmp_path):
    folder, paths = night(tmp_path, n=40, dims=lambda i: (1.2 if i % 2 else 0.0) + (0.45 if i >= 20 else 0.0))
    for i, p in enumerate(paths):
        with fits.open(p, mode="update") as hd:
            hd[0].header["FILTER"] = "B" if i % 2 else "V"
    r = qc.check(paths, "2MASS J02481220+5052548", {"qc_cloud_mag": 0.3}, ask=no_simbad)
    lost = [f["starlight_lost_mag"] for f in r["frames"]]
    assert r["n_cloud"] == 20 and all(abs(v - 0.45) < 0.1 for v in lost[20:]), lost


def test_check2_s6_the_flip_step_is_said(tmp_path):
    folder, paths = night(tmp_path, n=50, flip_at=25, gap_at=25, dims=lambda i: 0.48 if i >= 25 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)          # John's 2Dec26 step
    assert r["n_cloud"] == 0
    assert any("stepped down 0.48 mag at the meridian flip" in n and "not cloud" in n for n in r["notes"]), r["notes"]
    assert r["steps"][0]["counted_as_cloud"] is False
    folder, paths = night(tmp_path / "b", n=50, flip_at=25, gap_at=25, dims=lambda i: 0.9 if i >= 25 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 25 and r["steps"][0]["counted_as_cloud"] is True


def test_check2_s7_a_sharp_star_keeps_its_peak(tmp_path):
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    p = star_frame(str(tmp_path / "sharp.fit"), datetime(2026, 12, 3, tzinfo=timezone.utc), fwhm=1.6,
                   target=(ra, dec, 3e5))
    true = float(fits.getdata(p).max())
    on, peak = qc.find_target(qc.measure_frame(p), (ra, dec))
    assert on and peak >= 0.97 * true, (peak, true)


def test_check2_s11_cloud_after_a_recentre_is_said(tmp_path):
    folder = tmp_path / "W" / "Variables" / "S" / "2Dec26"
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    paths = [star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(minutes=2 * i), seed=i,
                        shift=(0.0, 0.0) if i < 25 else (0.0, 2.4 / 60), dim=0.0 if i < 25 else 0.6)
             for i in range(50)]
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert any("recentered" in n and "can't be told" in n for n in r["notes"]), r["notes"]
    paths = [star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(minutes=2 * i), seed=i,
                        shift=(0.0, 0.0) if i < 25 else (0.0, 2.4 / 60), dim=0.0 if i < 25 else 1.5)
             for i in range(50)]
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 25 and any("counted as cloud" in n for n in r["notes"])


def test_check2_s12_good_own_flats_plus_a_wrong_focus_set(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    night0 = datetime(2026, 12, 3, 0, 0)
    synth.frame(os.path.join(src, "L", "hd.fit"), "light", night0, "HD 219134 b", *HD, exptime=0.75,
                extra={"FOCUSPOS": 6363})
    for i, fp in enumerate((6360, 6361, 9000)):
        synth.frame(os.path.join(src, "F", f"own_{i}.fit"), "flat", night0 + timedelta(hours=9, seconds=i),
                    exptime=0.025, extra={"FOCUSPOS": fp}, seed=20 + i)
    for i in range(2):
        synth.frame(os.path.join(src, "F", f"left_{i}.fit"), "flat", night0 - timedelta(hours=14, seconds=-i),
                    exptime=0.0333, seed=40 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = next(g for g in plan.groups if g.kind == "target" and g.label == "HD 219134 b")
    assert not any(os.path.basename(f.path).startswith("left") for f in hd.flats)


@needs_display
def test_check2_s8_s10_ask_before_deleting_and_missing_folders(app, tmp_path):
    import shutil
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    app.prefs["library"] = lib
    out = tmp_path / "tester"
    star_frame(str(out / "Lights" / "a.fit"), datetime(2026, 12, 3, tzinfo=timezone.utc))
    app.prefs["qc_outside"] = [str(out)]
    settings.save(app.prefs)
    app.refresh_gates()
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    q = app.quality_page
    oid = next(i for i, r in q.items.items() if not r["library"])
    q.toggle([oid])
    q.run_button.invoke()
    assert app.jobs.wait(60)
    store = qc.outside_store(str(out))
    assert os.path.exists(store) and os.listdir(str(out)) == ["Lights"]
    # S8: asked; Cancel changes nothing, "keep" keeps the file
    oid = next(i for i, r in q.items.items() if not r["library"])
    q.tree.selection_set([oid])
    app.update()
    app.answers = ["cancel"]
    q.remove_button.invoke()
    assert app.jobs.wait(30)
    assert app.prefs["qc_outside"] == [str(out)] and os.path.exists(store)
    app.answers = ["keep"]
    q.remove_button.invoke()
    assert app.jobs.wait(30)
    assert app.prefs["qc_outside"] == [] and os.path.exists(store)
    # S10: a ticked night whose folder is gone greys Run checks with the reason
    lid = next(iter(q.items))
    q.toggle([lid])
    shutil.move(os.path.join(folder, "Lights"), os.path.join(folder, "Away"))
    app.probe.now(os.path.join(folder, "Lights"))
    assert app.jobs.wait(30)
    app.refresh_gates()
    assert q.run_button.instate(["disabled"]) and "not there any more" in q.run_why()


# ---- check 3's cases (Fable, 3 Dec 2026) ----------------------------------------------------------------------------
def test_check3_s1_a_hot_pixel_on_a_broad_star_is_not_its_peak(tmp_path):
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    for fwhm in (3.0, 7.0):                                     # seeing-wide and defocused-wide
        p = star_frame(str(tmp_path / f"hp{fwhm}.fit"), datetime(2026, 12, 3, tzinfo=timezone.utc), fwhm=fwhm,
                       target=(ra, dec, 3e5))
        true = float(fits.getdata(p).max())
        with fits.open(p, mode="update") as hd:
            from astropy.wcs import WCS
            x, y = WCS(hd[0].header).all_world2pix(ra, dec, 0)
            x, y = int(round(float(x))), int(round(float(y)))
            hd[0].data[y, x + 1] = 65535
            hd[0].data[y, x + 2] = 65535                        # two side by side
        on, peak = qc.find_target(qc.measure_frame(p), (ra, dec))
        assert on and abs(peak - true) < 0.25 * true, (fwhm, peak, true)


def test_check3_s2_the_main_field_is_the_reference(tmp_path):
    folder, paths = night(tmp_path, n=34, dims=lambda i: 1.0 if 20 <= i < 28 else 0.0)
    global RA0
    keep = RA0
    try:
        RA0 = keep + 2.0
        f2, p2 = night(tmp_path / "miss", n=6)                  # six mis-pointed frames, richer in stars
    finally:
        RA0 = keep
    for p in p2:
        with fits.open(p, mode="update") as hd:
            t = datetime.fromisoformat(hd[0].header["DATE-OBS"]) - timedelta(hours=1)
            hd[0].header["DATE-OBS"] = t.strftime("%Y-%m-%dT%H:%M:%S")
    r = qc.check(p2 + paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 8, [(f["starlight_lost_mag"], f["not_measured"]) for f in r["frames"]]


def _no_wcs(paths):
    for p in paths:
        with fits.open(p, mode="update") as hd:
            for k in ("CTYPE1", "CTYPE2"):
                del hd[0].header[k]


def test_check3_s3_a_no_wcs_flip_is_a_flip(tmp_path):
    folder, paths = night(tmp_path, n=40, flip_at=20, gap_at=20, dims=lambda i: 0.9 if i >= 20 else 0.0)
    _no_wcs(paths)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 20 and any("meridian flip" in n and "counted as cloud" in n for n in r["notes"]), \
        r["notes"]


def test_check3_s4_pixel_night_with_a_few_solved_frames_keeps_the_flip(tmp_path):
    folder, paths = night(tmp_path, n=40, flip_at=20, gap_at=20, dims=lambda i: 0.55 if i >= 20 else 0.0)
    _no_wcs(paths[2:18] + paths[22:38])                        # 8 of 40 solved
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["matched_by"] == "pixels" and r["n_cloud"] == 0, [f["starlight_lost_mag"] for f in r["frames"]]


def test_check3_s5_each_step_against_the_pointing_before(tmp_path):
    folder = tmp_path / "W" / "Variables" / "S" / "2Dec26"
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    paths = []
    for i in range(60):
        flip = i >= 20
        shift = (0.0, 2.4 / 60) if i >= 40 else (0.0, 0.0)
        dim = 0.0 if i < 20 else 0.48 if i < 40 else 0.48 + 0.6
        gap = timedelta(minutes=25) if i >= 20 else timedelta(0)
        paths.append(star_frame(str(folder / "Lights" / f"L_{i:04d}.fit"), t + timedelta(minutes=2 * i) + gap,
                                flip=flip, shift=shift, dim=dim, seed=i))
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 0, (r["notes"], r["steps"])
    assert len(r["steps"]) == 2 and not any(s["counted_as_cloud"] for s in r["steps"])


def test_check3_n1_missing_exptime_on_some_frames(tmp_path):
    folder, paths = night(tmp_path, n=24)
    for p in paths[::3]:
        with fits.open(p, mode="update") as hd:
            del hd[0].header["EXPTIME"]
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert r["n_cloud"] == 0 and any("no exposure time" in n for n in r["notes"])


def test_check3_n2_n3_flip_notes(tmp_path):
    folder, paths = night(tmp_path, n=40, flip_at=20, gap_at=20, dims=lambda i: 0.3 if i < 20 else 0.0)
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    assert any(n.startswith("Before the meridian flip") for n in r["notes"]), r["notes"]
    folder, paths = night(tmp_path / "f", n=40, flip_at=20, gap_at=20,
                          dims=lambda i: (1.2 if i % 2 else 0.0) + (0.4 if i >= 20 else 0.0))
    for i, p in enumerate(paths):
        with fits.open(p, mode="update") as hd:
            hd[0].header["FILTER"] = "B" if i % 2 else "V"
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    flips = [n for n in r["notes"] if "meridian flip" in n]
    assert len(flips) == 1 and " in B" in flips[0] and " in V" in flips[0], flips


def test_check3_n8_a_misshapen_results_file(tmp_path):
    f = tmp_path / "n"
    f.mkdir()
    (f / qc.RESULT_NAME).write_text(json.dumps({"format": qc.FORMAT, "format_version": 1, "verdict": "ok",
                                                "checks": "oops", "frames": []}))
    assert qc.read(str(f))["problem"] == "its results file can't be read"


def test_shots_no_wcs_target_line_stays_short_and_notes_carry_the_rest(tmp_path):
    """1.0.0 shots: the 'Target on the frame' cell of a no-WCS night was cut off by its column (21.2′ WASP-43 MOBS
    night); the cell now stays short and points to the Notes, which keep the whole story."""
    folder, paths = night(tmp_path, n=20)
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    for p in paths:
        with fits.open(p, mode="update") as hd:
            for k in ("CTYPE1", "CTYPE2", "CRVAL1", "CRVAL2"):
                del hd[0].header[k]
            hd[0].header["RA"] = ra
            hd[0].header["DEC"] = dec + 2.5 / 60          # 2.5′ off: past 0.8 of the 2.7′ half-height, inside the corner
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    cell = dict(r["checks"])["Target on the frame"]
    assert cell == "Not judged: no sky position (WCS); the headers point 2.5′ from 2MASS J02481220+5052548, near the " \
                   "frame's edge: see Notes", cell
    assert len(cell) < 125                            # a long J-name; WASP-43 comes to ~100
    assert any("near or past the frames' edge" in n and "not proof of where the frames landed" in n
               for n in r["notes"]), r["notes"]


def test_shots_axis_numbers_are_plain():
    import data_app
    assert data_app.axis_num(65535.0) == "65,535" and data_app.axis_num(60931.4) == "60,931"
    assert data_app.axis_num(578.6) == "578.6" and data_app.axis_num(1.668) == "1.668" and data_app.axis_num(0) == "0"


@needs_display
def test_shots_each_night_shows_its_verdict_as_soon_as_it_is_saved(app, tmp_path, monkeypatch):
    """1.0.0 shots: during a 3-night run the finished nights still read 'Not checked' until the whole run ended."""
    import shutil
    import threading
    import time
    lib, folder = _library_with_nights(tmp_path)
    shutil.copytree(folder, os.path.join(lib, "Variables", "S034", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    import data_app
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    q = app.quality_page
    assert len(q.items) == 2
    gate, calls, real = threading.Event(), [], qc.check

    def slow(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            gate.wait(30)                             # the second night waits until the test has looked
        return real(*a, **k)
    monkeypatch.setattr(qc, "check", slow)
    q.toggle(list(q.items))
    q.run_button.invoke()
    t0, seen = time.time(), []
    while time.time() - t0 < 60:
        app.update()
        seen = [q.tree.set(i, "quality") for i in q.items]
        if any(w != "Not checked" for w in seen):
            break
        time.sleep(0.05)
    assert app.jobs.busy, "the run should still be going"
    assert sorted(seen) == ["Marginal", "Not checked"], seen
    first = next(i for i in q.items if q.tree.set(i, "quality") != "Not checked")
    q.tree.selection_set([first])
    app.update()
    assert "Marginal" in q.head.get()                      # the right side has the new answer while it runs
    gate.set()
    assert app.jobs.wait(120)
    app.update()
    assert [q.tree.set(i, "quality") for i in q.items] == ["Marginal"] * 2
    assert app.status_var.get().startswith("Checked 2 nights."), app.status_var.get()   # not wiped by the re-read


@needs_display
def test_fable_n3_a_night_selected_before_the_run_refreshes_live(app, tmp_path, monkeypatch):
    """Fable 1.0.0 N3: the live-refresh test leaned on auto-selection; here the night is selected by hand BEFORE Run
    checks and its details change by themselves when its check is saved, with no click."""
    import shutil
    import threading
    import time
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    shutil.copytree(folder, os.path.join(lib, "Variables", "S034", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    q = app.quality_page
    gate, calls, real, first_folder = threading.Event(), [], qc.check, []

    def slow(paths, *a, **k):
        calls.append(1)
        if len(calls) == 1:
            first_folder.append(os.path.dirname(os.path.dirname(paths[0])))
        if len(calls) == 2:
            gate.wait(30)
        return real(paths, *a, **k)
    monkeypatch.setattr(qc, "check", slow)
    q.toggle(list(q.items))
    # select the row of the night that will be checked first: every row is checked in list order
    pick = list(q.items)[0]
    q.tree.selection_set([pick])
    app.update()
    assert "Marginal" not in q.head.get()
    q.run_button.invoke()
    t0 = time.time()
    while time.time() - t0 < 60 and q.tree.set(pick, "quality") == "Not checked":
        app.update()
        time.sleep(0.05)
    assert first_folder and os.path.normpath(first_folder[0]) == os.path.normpath(q.items[pick]["folder"])
    assert q.tree.selection() == (pick,)                       # never re-selected by the test
    assert "Marginal" in q.head.get(), q.head.get()
    gate.set()
    assert app.jobs.wait(120)


def test_fable_n4_off_frame_cell_stays_short_too(tmp_path):
    """Fable 1.0.0 N4: the off-frame variant of the no-WCS cell, untested until now."""
    folder, paths = night(tmp_path, n=20)
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    for p in paths:
        with fits.open(p, mode="update") as hd:
            for k in ("CTYPE1", "CTYPE2", "CRVAL1", "CRVAL2"):
                del hd[0].header[k]
            hd[0].header["RA"] = ra
            hd[0].header["DEC"] = dec + 21.2 / 60         # as the WASP-43 MOBS night: well past the corner
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    cell = dict(r["checks"])["Target on the frame"]
    assert cell.endswith("21.2′ from 2MASS J02481220+5052548, beyond the frame: see Notes"), cell
    assert any("may be off the frames" in n and "not proof of where the frames landed" in n for n in r["notes"])
    assert sum("not proof of where the frames landed" in n for n in r["notes"]) == 1     # one caveat, not two


def test_fable_s3_a_close_pointing_keeps_its_caveat(tmp_path):
    """Fable 1.0.0 S3: with the pointing well inside the frame there was no note, so '0.4′ from X' read as proof."""
    folder, paths = night(tmp_path, n=20)
    ra, dec = qc.coords_from_name("2MASS J02481220+5052548")
    for p in paths:
        with fits.open(p, mode="update") as hd:
            for k in ("CTYPE1", "CTYPE2", "CRVAL1", "CRVAL2"):
                del hd[0].header[k]
            hd[0].header["RA"] = ra
            hd[0].header["DEC"] = dec + 0.4 / 60
    r = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    cell = dict(r["checks"])["Target on the frame"]
    assert cell == "Not judged: no sky position (WCS); the headers point 0.4′ from 2MASS J02481220+5052548", cell
    caveat = [n for n in r["notes"] if "not proof of where the frames landed" in n]
    assert len(caveat) == 1 and "can't be checked" in caveat[0] and "0.4′" in caveat[0], r["notes"]


@needs_display
def test_fable_n4_s2_the_no_wcs_cell_fits_and_the_list_gives_room_on_a_small_screen(app):
    """Fable 1.0.0 N4: measure the cell against the laid-out Result column (not a character count) at a 3/4 window
    of John's screen; S2: on a 1366x768 laptop the night list gives up room so Result is no sliver."""
    import tkinter.font as tkfont
    import data_app
    import style
    app.show_page(data_app.QUALITY_PAGE)
    q = app.quality_page
    body = tkfont.Font(q.checks, font=style.font(10))
    cell = ("Not judged: no sky position (WCS); the headers point 21.2′ from WASP-43, beyond the frame: see Notes")
    app.geometry(f"{style.px(app, 2600)}x{style.px(app, 900)}")
    for _ in range(4):
        app.update()
    natural = int(q.tree.column("night", "width"))                  # its width on a big window
    app.geometry(f"{style.px(app, 1700)}x{style.px(app, 800)}")      # well under John's window (2884 px at 150 %)
    for _ in range(4):
        app.update()
    assert int(q.checks.column("result", "width")) >= body.measure(cell), (q.checks.column("result", "width"),
                                                                           body.measure(cell))
    assert int(q.tree.column("night", "width")) == natural           # a big window: the list is unchanged
    app.geometry(f"{style.px(app, 1120)}x{style.px(app, 688)}")       # the window on a 1366x768 laptop (_place_window)
    for _ in range(4):
        app.update()
    assert int(q.tree.column("night", "width")) < natural
    assert int(q.checks.column("result", "width")) >= style.px(app, 250)          # was ~190 before


@needs_display
def test_fable_check2_the_quality_page_starts_right_on_a_small_screen(tmp_path, monkeypatch):
    """Fable check 2 M1, M2, S-b: opened straight onto a 1366x768 laptop's window (no wide-then-narrow), the list's
    columns fit its pane, its up-down bar shows, Run checks is on screen and the checks table fits its pane."""
    import tkinter as tk
    import data_app
    import style
    monkeypatch.setattr(qc, "ask_simbad", no_simbad)
    lib, folder = _library_with_nights(tmp_path)
    settings.save({**settings.DEFAULTS, "library": lib})
    a = data_app.App(testing=True)
    try:
        a.geometry(f"{style.px(a, 1120)}x{style.px(a, 688)}")    # before the first layout
        a.show_page(data_app.QUALITY_PAGE)
        assert a.jobs.wait(60)
        for _ in range(4):
            a.update()
        q = a.quality_page
        assert q.tree.xview() == (0.0, 1.0), q.tree.xview()
        q.tree.selection_set([list(q.items)[0]])
        for _ in range(4):
            a.update()
        assert q.checks.winfo_ismapped(), "a selected night shows its checks table"
        assert q.checks.xview() == (0.0, 1.0), (q.checks.xview(), q.checks.winfo_width())
        assert q._list_sb.winfo_ismapped()
        assert q.run_button.winfo_viewable()
        assert int(q.tree.column("night", "width")) < style.px(a, 300)
    finally:
        try:
            a.destroy()
        except tk.TclError:
            pass


@needs_display
def test_john_the_check_heading_ticks_every_night_shown(app, tmp_path):
    """John 4 Dec (1.0.0): clicking the Check heading ticks every night the Show filter shows, and again unticks
    them; nights the filter hides keep their ticks; the heading's box says which."""
    import shutil
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    for k in range(3):
        shutil.copytree(folder, os.path.join(lib, "Variables", f"S1{k}", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    app.update()
    q = app.quality_page
    assert len(q.items) == 4
    assert q.tree.heading("tick", "text") == f"{data_app.TICK_OFF} Check"
    q.tick_all()
    assert [q.tree.set(i, "tick") for i in q.items] == [data_app.TICK_ON] * 4
    assert q.tree.heading("tick", "text") == f"{data_app.TICK_ON} Check"
    assert "4 nights" in str(q.run_button.cget("text"))
    q.toggle([list(q.items)[1]])                                   # one unticked: the box is empty again
    assert q.tree.heading("tick", "text") == f"{data_app.TICK_OFF} Check"
    q.tick_all()                                                   # not all ticked: ticks them all
    assert all(r["folder"] in q.ticked for r in q.items.values())
    q.tick_all()                                                   # all ticked: unticks them all
    assert not q.ticked and q.tree.heading("tick", "text") == f"{data_app.TICK_OFF} Check"
    # a night the Show filter hides keeps its tick
    rows = list(q.items.values())
    done_night, hidden = rows[0]["folder"], rows[1]["folder"]
    q._results[qc.result_path(done_night, True)] = {"verdict": "ok", "checks": [], "frames": []}
    q.ticked.add(hidden)
    q.show.set("Checked")
    q.fill(load=False)
    assert [r["folder"] for r in q.items.values()] == [done_night]
    q.tick_all()                                                   # nothing shown waits to be checked
    assert q.ticked == {hidden} and "waiting to be checked" in app.status_var.get()
    # the heading is wide enough for its box and word
    import style
    assert int(q.tree.column("tick", "width")) >= style.heading_width(q.tree, f"{data_app.TICK_ON} Check")


@needs_display
def test_john_a_night_just_checked_stays_listed_until_refresh(app, tmp_path):
    """John 4 Dec (1.0.0): with Show = Not checked, a night vanished the moment its verdict came in, so its results
    never showed. It now stays listed and selected, with its results, until Refresh."""
    import shutil
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    shutil.copytree(folder, os.path.join(lib, "Variables", "S034", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    app.update()
    q = app.quality_page
    q.show.set("Not checked")
    q.fill(load=False)
    assert len(q.items) == 2
    first = list(q.items)[0]
    want = q.items[first]["folder"]
    q.toggle([first])
    q.run_button.invoke()
    assert app.jobs.wait(120)
    app.update()
    shown = {r["folder"]: i for i, r in q.items.items()}
    assert want in shown, "the night just checked is still listed"
    assert q.tree.selection() == (shown[want],)
    assert q.tree.set(shown[want], "quality") != "Not checked"
    words = qc.VERDICT_WORDS[q.items[shown[want]]["result"]["verdict"]]
    assert words in q.head.get(), (words, q.head.get())     # the right side has its answer
    q.show.set("Not checked")                                     # changing Show keeps it too (until Refresh)
    q.fill(load=False)
    assert want in [r["folder"] for r in q.items.values()]
    assert str(q.refresh_button.cget("text")) == "Refresh" and not q.refresh_button.instate(["disabled"])
    q.refresh_button.invoke()
    assert app.jobs.wait(60)
    app.update()
    assert want not in [r["folder"] for r in q.items.values()]   # Refresh: Show applies again
    assert len(q.items) == 1


@needs_display
def test_check4_the_heading_is_clicked_ticks_only_unchecked_nights_and_guards_a_job(app, tmp_path):
    """Fable check 4: click the heading for real (event), tick only nights Run checks can take, say why a click
    during a job does nothing, Ctrl+A selects every row, and no night is picked for you (John 4 Dec)."""
    import shutil
    import threading
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    for k in range(2):
        shutil.copytree(folder, os.path.join(lib, "Variables", f"S1{k}", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    import style
    app.geometry(f"{style.px(app, 1400)}x{style.px(app, 800)}")
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    for _ in range(3):
        app.update()
    q = app.quality_page
    assert q.tree.selection() == () and q.head.get() == ""            # nothing picked for you
    checked = list(q.items.values())[0]["folder"]
    q._results[qc.result_path(checked, True)] = {"verdict": "ok", "checks": [], "frames": [], "summary": "x"}
    q.fill(load=False)

    def click_heading():
        x = int(q.tree.column("#0", "width")) + 8          # 1.1.0 (issue #2): past the open/close arrow column
        q.tree.event_generate("<ButtonPress-1>", x=x, y=8)
        q.tree.event_generate("<ButtonRelease-1>", x=x, y=8)
        app.update()
    click_heading()
    assert checked not in q.ticked and len(q.ticked) == 2              # the checked night is never ticked
    assert q.tree.heading("tick", "text").startswith(data_app.TICK_ON)
    assert "2 nights" in str(q.run_button.cget("text"))
    click_heading()
    assert not q.ticked
    gate = threading.Event()
    app.jobs.run(lambda step, cancel: gate.wait(10), lambda r, e: None, "Something")
    click_heading()
    assert not q.ticked and app.status_var.get() == "Wait for the running job to finish."
    gate.set()
    assert app.jobs.wait(20)
    q.tree.focus_force()
    app.update()
    q.tree.event_generate("<Control-a>", when="now")
    app.update()
    assert set(q.tree.selection()) == set(q.items)
    q.show.set("Checked")
    q.fill(load=False)
    click_heading()
    assert not q.ticked and "waiting to be checked" in app.status_var.get()


@needs_display
def test_check5_refresh_keep_and_layout(app, tmp_path, monkeypatch):
    """Fable check 5: Refresh on an unreachable library leaves no stale night; 'Reading the library…' never stays;
    Take off the list forgets a kept night; the two buttons drop under Show on a narrow page and come back; a press
    on the heading let go over a row ticks nothing; the tick column keeps its width; 'still reading' reasons."""
    import shutil
    import style
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    shutil.copytree(folder, os.path.join(lib, "Variables", "S034", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.geometry(f"{style.px(app, 2400)}x{style.px(app, 900)}")
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    for _ in range(3):
        app.update()
    q = app.quality_page
    # layout: buttons on the Show row when wide, under it when narrow, back again
    assert q._extra.winfo_manager() == "pack" and str(q._extra.pack_info()["in"]) == str(q._top)
    app.geometry(f"{style.px(app, 1120)}x{style.px(app, 688)}")
    for _ in range(4):
        app.update()
    assert str(q._extra.pack_info()["in"]) == str(q._left) and q.run_button.winfo_viewable()
    assert q.tree.xview() == (0.0, 1.0)
    app.geometry(f"{style.px(app, 2400)}x{style.px(app, 900)}")
    for _ in range(4):
        app.update()
    assert str(q._extra.pack_info()["in"]) == str(q._top) and q.tree.xview() == (0.0, 1.0)
    # the tick column can't be dragged narrower than its heading
    assert int(q.tree.column("tick", "minwidth")) >= style.heading_width(q.tree, f"{data_app.TICK_ON} Check")
    # a press on the heading let go over a row is not a row click
    first = list(q.items)[0]
    x0, y0, _w, h = q.tree.bbox(first, "#1")
    q.tree.event_generate("<ButtonPress-1>", x=8, y=8)
    assert q._press_region == "heading"                          # check 6 N4: the press binding records it
    q.tree.event_generate("<ButtonRelease-1>", x=x0 + 5, y=y0 + h // 2)
    app.update()
    # (ttk may run the heading's tick-all on that release) the row is never toggled on top of it: all alike
    marks = {q.tree.set(i, "tick") for i in q.items}
    assert len(marks) == 1, marks
    q.ticked.clear()
    q.fill(load=False)
    # a kept night taken off the list is forgotten; Refresh on a missing library leaves nothing stale
    q.show.set("Not checked")
    q.fill(load=False)
    first = list(q.items)[0]
    q.toggle([first])
    want = q.items[first]["folder"]
    q.run_button.invoke()
    assert app.jobs.wait(120)
    app.update()
    assert want in q._keep and want in [r["folder"] for r in q.items.values()]
    q.refresh_list()
    assert app.jobs.wait(60)
    app.update()
    assert "Reading" not in app.status_var.get()                 # the read's own ✖, or nothing: never a stale line
    assert want not in [r["folder"] for r in q.items.values()]
    q._keep.add(want)
    q.fill(load=False)
    assert want in [r["folder"] for r in q.items.values()]       # check 6 S2: listed (kept) before the failed read
    import catalogue

    def unreadable(*_a, **_k):                                   # check 6 S2: a read that really fails
        raise catalogue.NotThere("The library drive is not there")
    with monkeypatch.context() as m:
        m.setattr(data_app.catalogue, "read", unreadable)
        q.refresh_list()
        assert app.jobs.wait(60)
        app.update()
    assert want not in [r["folder"] for r in q.items.values()] and "✖" in app.status_var.get()
    # 'still reading': a pending row gives that reason, from the heading and from Run checks
    q.refresh_list()
    assert app.jobs.wait(60)
    app.update()
    q.show.set("All nights")
    q.fill(load=False)
    i0 = list(q.items)[0]
    q.items[i0]["result"] = q.PENDING
    q.ticked = {q.items[i0]["folder"]}
    assert "Still reading" in q.run_why()
    for i, r in q.items.items():
        r["result"] = q.PENDING
    q.tick_all()
    assert "Still reading" in app.status_var.get()



@needs_display
def test_check6_failed_read_house_style_and_take_off(app, tmp_path, monkeypatch):
    """Fable check 6: S1 an added folder never sticks on 'Reading…' when the library can't be read; S3 Take off
    the list forgets a kept night, and only the Quality list's headings darken when pressed; N1 kept nights
    follow the list."""
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    app.prefs["library"] = lib
    out = tmp_path / "tester" / "Lights"
    star_frame(str(out / "a.fit"), datetime(2026, 12, 3, tzinfo=timezone.utc))
    tester = str(tmp_path / "tester")
    app.prefs["qc_outside"] = [tester]
    settings.save(app.prefs)
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    for _ in range(3):
        app.update()
    q = app.quality_page
    # S3: take off the list forgets a kept night
    q.show.set("All nights")
    q.fill(load=False)
    q._keep.add(tester)
    oid = next(i for i, r in q.items.items() if r["folder"] == tester)
    q.tree.selection_set([oid])
    app.update()
    q.remove_button.invoke()
    assert app.jobs.wait(30)
    assert tester not in q._keep and app.prefs["qc_outside"] == []
    # N1: a kept night not on the list any more is forgotten at the next fill
    q._keep.add(str(tmp_path / "nowhere"))
    q.fill(load=False)
    assert str(tmp_path / "nowhere") not in q._keep
    # S1: the library can't be read, a folder just added (its results never read): after Refresh its row is
    # read, never left 'Reading…'
    import catalogue
    out2 = tmp_path / "tester2" / "Lights"
    star_frame(str(out2 / "a.fit"), datetime(2026, 12, 3, tzinfo=timezone.utc))
    app.prefs["qc_outside"] = [str(tmp_path / "tester2")]
    settings.save(app.prefs)

    def unreadable(*_a, **_k):
        raise catalogue.NotThere("The library drive is not there")
    with monkeypatch.context() as m:
        m.setattr(data_app.catalogue, "read", unreadable)
        q.refresh_list()
        for _ in range(4):
            assert app.jobs.wait(60)
            app.update()
    row = next(i for i, r in q.items.items() if r["folder"] == str(tmp_path / "tester2"))
    assert q.tree.set(row, "quality") != "Reading…"
    assert "✖" in app.status_var.get()
    # S3: house style: the Quality list's heading darkens when pressed; ordinary list headings do not
    from tkinter import ttk
    st = ttk.Style(app)
    lum = lambda c: sum(int(str(c)[i:i + 2], 16) for i in (1, 3, 5))
    tick = {" ".join(str(x) for x in it[:-1]): str(it[-1]) for it in st.map("Tick.Treeview.Heading", "background")}
    plain = {" ".join(str(x) for x in it[:-1]): str(it[-1]) for it in st.map("Treeview.Heading", "background")}
    pressed = next(v for k, v in tick.items() if "pressed" in k)
    hover = next(v for k, v in tick.items() if "active" in k)
    assert lum(pressed) < lum(hover)
    assert not any("pressed" in k for k in plain)
    assert str(q.tree.cget("style")) == "Tick.Treeview"


# ---- 1.1.0: SHOBS-DATA issue #2, Group by Night / Target on the Quality page ---------------------------------------
@needs_display
def test_issue2_group_by_night_and_target_and_tick_a_heading(app, tmp_path):
    import shutil
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    shutil.copytree(folder, os.path.join(lib, "Variables", "S034", "2Dec26"))       # a second target, same night
    later = os.path.join(lib, "Variables", "S033", "5Dec26")                      # the first target, a second night
    shutil.copytree(folder, later)
    for name in os.listdir(os.path.join(later, "Lights")):
        with fits.open(os.path.join(later, "Lights", name), mode="update") as hd:
            hd[0].header["DATE-OBS"] = hd[0].header["DATE-OBS"].replace("2026-12-03", "2026-12-06")
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    app.update()
    q = app.quality_page
    assert q.group.get() == "night" and len(q.items) == 3
    heads = [q.tree.set(g, "night") for g in q.groups]
    assert heads == ["5Dec26 · 1 target", "2Dec26 · 2 targets"], heads          # newest night first
    two = next(g for g in q.groups if len(q.groups[g]) == 2)
    assert sorted(q.tree.set(i, "night") for i in q.groups[two]) == ["S033", "S034"]
    q.toggle_group(two)                                                        # the heading's box ticks both
    assert {q.items[i]["folder"] for i in q.groups[two]} <= q.ticked and q.tree.set(two, "tick") == data_app.TICK_ON
    q.toggle([two])                                                            # Space on a heading: unticks them
    assert not q.ticked and q.tree.set(two, "tick") == data_app.TICK_OFF
    q.tree.selection_set([two])
    app.update()
    assert q.head.get() == "2Dec26 · 2 targets" and "2 not checked" in q.summary.get()
    q.group.set("target")
    q.group_changed()
    assert settings.load()["qc_group"] == "target"                             # remembered
    heads = sorted(q.tree.set(g, "night") for g in q.groups)
    assert heads == ["S033 · 2 nights", "S034 · 1 night"], heads
    s033 = next(g for g in q.groups if q.tree.set(g, "night").startswith("S033"))
    assert sorted(q.tree.set(i, "night") for i in q.groups[s033]) == ["2Dec26", "5Dec26"]


@needs_display
def test_r1_11_headings_keep_open_state_selection_and_tick_only_unchecked(app, tmp_path):
    import shutil
    import data_app
    lib, folder = _library_with_nights(tmp_path)
    shutil.copytree(folder, os.path.join(lib, "Variables", "S034", "2Dec26"))
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.show_page(data_app.QUALITY_PAGE)
    assert app.jobs.wait(60)
    app.update()
    q = app.quality_page
    g = next(iter(q.groups))
    kids = q.groups[g]
    checked = q.items[kids[0]]["folder"]
    q._results[qc.result_path(checked, True)] = {"verdict": "ok", "checks": [], "frames": [], "summary": "x"}
    q.fill(load=False)
    g = next(iter(q.groups))
    q.tree.item(g, open=False)
    q.tree.selection_set([g] + [q.groups[g][1]])
    q.on_space()
    assert checked not in q.ticked and len(q.ticked) == 1          # the checked night is never ticked
    q.tree.selection_set([g])
    q.fill(load=False)
    g = next(iter(q.groups))
    assert not q.tree.item(g, "open") and q.tree.selection() == (g,)
    q.show.set("Not checked")
    q.fill(load=False)
    g = next(iter(q.groups))
    assert q.tree.set(g, "night").endswith("2 targets") and q.tree.set(g, "quality") == "1 of 2 checked"


@needs_display
def test_r1_2_saving_a_night_style_names_nights_by_it_at_once(app, tmp_path):
    import data_app
    import ingest
    lib = tmp_path / "W"
    lib.mkdir()
    app.prefs["library"] = str(lib)
    settings.save(app.prefs)
    sp = app.settings_page
    sp.library.set(str(lib))
    sp.night_style.set("iso")
    app.probe.now(str(lib))
    app.update()
    sp.save()
    assert ingest.SITE["night_style"] == "iso" and app.prefs["night_style"] == "iso"


@needs_display
def test_only_a_drift_past_the_limit_is_shaded(app):
    """John, 26 Dec ("what does the highlighted band on the QC plot mean?"): a drift under the limit was shaded too, and
    the legend did not name the shading."""
    import data_app
    app.show_page(data_app.QUALITY_PAGE)
    q = app.quality_page
    frames = [{"time": f"2026-12-26T01:{i:02d}:00Z", "field_px": [i * 5.0, 0.0], "sky": 500.0} for i in range(40)]
    for over in (False, True):
        q.result = {"frames": frames, "limits": qc.limits({}), "gaps": [],
                    "field": {"drifts": [{"px": 120.0, "from_index": 14, "to_index": 39, "over": over}]}}
        q.draw()
        c = q.canvas
        shaded = [i for i in c.find_all() if c.type(i) == "rectangle" and c.itemcget(i, "fill") == data_app.DRIFT_BG]
        named = [i for i in c.find_all() if c.type(i) == "text" and "drifting past the limit" in c.itemcget(i, "text")]
        assert (len(shaded), len(named)) == ((2, 1) if over else (0, 0))      # the band and its legend box
    frames[20]["cloud"] = True                                  # a cloud mark is drawn over the band, never under it
    q.draw()
    ids = {f: [i for i in c.find_all() if c.type(i) == "rectangle" and c.itemcget(i, "fill") == f]
           for f in (data_app.DRIFT_BG, "#f6dfb8")}
    band = ids[data_app.DRIFT_BG][0]
    inside = [i for i in ids["#f6dfb8"] if c.coords(band)[1] <= c.coords(i)[1] and c.coords(i)[3] <= c.coords(band)[3]
              and c.coords(band)[0] < c.coords(i)[0] < c.coords(band)[2]]
    assert inside and min(inside) > band
    q.result["field"]["drifts"][0]["to_index"] = 400            # no such frame: no band, and no legend entry for one
    q.draw()
    assert not [i for i in c.find_all() if c.type(i) == "rectangle" and c.itemcget(i, "fill") == data_app.DRIFT_BG]
