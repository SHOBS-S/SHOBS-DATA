"""1.4.0 (#7): lights the ASIAIR saved as flats (Flat mode) are found by four signs and filed as lights; flat sets
split where their exposure jumps. The case is the real night of 15-16 Dec 2026 (HD219134, camera stick E:\\ASIAIR)."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta

import numpy as np
import pytest
from astropy.io import fits

import fitsinfo
import ingest
from tests import asflat_synth as A


@pytest.fixture
def night(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    made = A.night_15dec(src)
    A.library(lib)
    return src, lib, made


def _scan(src, lib, **kw):
    return ingest.scan(src, lib, ask_vsx=lambda _n: None, **kw)


def _row(plan, label):
    return next(g for g in plan.groups if g.kind == "target" and g.label == label)


# ---- the real case ---------------------------------------------------------------------------------------------------
def test_15dec_night_lights_saved_as_flats_are_filed_as_hd219134_lights(night):
    src, lib, made = night
    plan = _scan(src, lib)
    assert len(plan.type_fixes) == 1
    tx = plan.type_fixes[0]
    assert tx.on and tx.agree and tx.known and tx.filed_as == "HD219134" and tx.n == 30
    assert [k for k, v, _w in tx.signs if v] == ["span", "picture", "pointing", "exposure"]
    hd = _row(plan, "HD219134")
    assert hd.night == date(2026, 12, 15)                    # 01:27 UTC with no SITELONG: the 15 Dec night
    assert hd.folder == os.path.join(lib, "Variables", "HD219134", "15Dec26")
    assert hd.count("light") == 30 and {f.path for f in hd.frames} == set(made["hd"])
    assert {round(f.exptime, 4) for f in hd.flats} == {0.0583}   # its own dawn flats, by focus 6332
    assert any(c[0] == "30 lights shot as flats" for c in hd.checks)
    s033 = _row(plan, "S033")
    assert {round(f.exptime, 4) for f in s033.flats} == {0.0667}
    assert not [g for g in plan.groups if g.kind == "flats"]  # nothing left for Unsorted
    note = next(n for n in plan.notes if "labeled Flat" in n)
    assert note.startswith("30 frames labeled Flat look like lights of HD219134 (1.6 h of dark sky with stars, "
                           "0.75 s): filed as lights")


def test_15dec_copy_sets_imagetyp_origtype_object_and_light_name(night):
    src, lib, made = night
    plan = _scan(src, lib)
    res = ingest.run(plan)
    assert not res.failed
    lights = os.path.join(lib, "Variables", "HD219134", "15Dec26", "Lights")
    names = sorted(os.listdir(lights))
    assert len(names) == 30 and all(n.startswith("Light_750.0ms_") for n in names)
    for n in names[:3]:
        orig = os.path.join(src, "Autorun", "Flat", "Flat_" + n[len("Light_"):])
        h = fitsinfo.read_header(os.path.join(lights, n))
        assert h["IMAGETYP"] == "Light" and h["ORIGTYPE"] == "Flat" and h["OBJECT"] == "HD219134"
        assert "ORIGOBJ" not in h
        assert fitsinfo.read_header(orig)["IMAGETYP"] == "Flat" and "OBJECT" not in fitsinfo.read_header(orig)
        assert np.array_equal(fits.getdata(os.path.join(lights, n)), fits.getdata(orig))
    assert sorted(os.listdir(os.path.join(lib, "Variables", "HD219134", "15Dec26", "Flats")))[0].startswith(
        "Flat_58.3ms")
    log = open(os.path.join(lib, "Variables", "HD219134", "15Dec26", "ingest_log.txt"), encoding="utf-8").read()
    assert "labeled Flat as shot, Flat_750.0ms_" in log and "IMAGETYP set to Light, ORIGTYPE kept" in log
    entry = ingest.read_ingest_log()[-1]
    assert entry["type_fixes"][0]["frames"] == 30 and entry["type_fixes"][0]["on"]
    # proven copies: the originals can be offered for deleting (their copies read back as proven)
    assert set(made["hd"]) <= set(res.verified_sources)


def test_a_second_scan_finds_the_copies_already_there(night):
    src, lib, _made = night
    ingest.run(_scan(src, lib))
    res = ingest.run(_scan(src, lib))
    assert not res.failed and res.copied == 0 and res.already >= 30


def test_unticked_run_stays_flats_and_its_set_splits_by_exposure(night):
    src, lib, made = night
    plan = _scan(src, lib, type_choice={made["hd"][0]: False})
    tx = plan.type_fixes[0]
    assert not tx.on and tx.agree
    assert not any(c[0].endswith("shot as flats") for g in plan.groups for c in g.checks)
    groups = [g for g in plan.groups if g.kind == "target"]
    sets = [(g.label, st.label(), len(st.frames)) for g in groups for st in ingest.flat_sets(g.flats)]
    # 1.3.0 made one '225 flats' set of 58.3 ms and 750 ms at focus 6,332: now two sets
    assert any("58.3 ms" in s and n == 5 for _l, s, n in sets)
    assert any("0.75 s" in s and n == 30 for _l, s, n in sets)
    assert not any("may be lights" in n for n in plan.notes)   # every sign agreed: an untick is no ⚠
    assert any(n.endswith("but stay flats as unticked in Fixes….") for n in plan.notes)


# ---- the signs ------------------------------------------------------------------------------------------------------
def test_real_flats_are_never_offered(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 12, 41)
    for i in range(40):                                       # even a long run of bright flats at the pole
        A.asiair(os.path.join(src, f"Flat_1.0s_{i:04d}.fit"), "Flat", t0 + timedelta(minutes=i), A.picture("flat", i),
                 1.0, ra=103.4, dec=89.0)
    for i in range(10):                                       # and bright flats away from the pole (a panel)
        A.asiair(os.path.join(src, f"Flat_2.0s_{i:04d}.fit"), "Flat", t0 + timedelta(seconds=5 * i),
                 A.picture("flat", 60 + i), 2.0, ra=200.0, dec=20.0)
    plan = _scan(src, lib)
    assert plan.type_fixes == []


def test_short_run_offered_unticked_with_a_warning_then_ticked(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 1, 30)
    paths = [A.asiair(os.path.join(src, "Flat", f"Flat_750.0ms_{i:04d}.fit"), "Flat", t0 + timedelta(seconds=40 * i),
                      A.picture("sky", i), 0.75, ra=348.52, dec=57.25) for i in range(8)]   # 5 minutes only
    plan = _scan(src, lib)
    tx = plan.type_fixes[0]
    assert not tx.on and not tx.agree
    assert dict((k, v) for k, v, _w in tx.signs) == {"span": False, "picture": True, "pointing": True,
                                                      "exposure": None}
    assert any(n.startswith("⚠ 8 frames labeled Flat may be lights of HD219134") for n in plan.notes)
    assert not [g for g in plan.groups if g.kind == "target"]
    plan2 = _scan(src, lib, type_choice={paths[0]: True})
    assert plan2.type_fixes[0].on
    assert _row(plan2, "HD219134").count("light") == 8


def test_dark_frames_with_no_stars_only_when_every_other_sign_says_lights(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 1, 30)
    for i in range(30):                                       # clouded: dark, no stars; 58 min, at a target
        A.asiair(os.path.join(src, f"Flat_750.0ms_{i:04d}.fit"), "Flat", t0 + timedelta(minutes=2 * i),
                 A.picture("dark", i), 0.75, ra=348.52, dec=57.25)
    for i in range(5):
        A.asiair(os.path.join(src, f"Flat_58.3ms_{i:04d}.fit"), "Flat", datetime(2026, 12, 16, 12, 41, i),
                 A.picture("flat", 50 + i), 0.0583, ra=103.4, dec=89.0)
    plan = _scan(src, lib)
    tx = plan.type_fixes[0]
    assert not tx.on and not tx.agree and dict((k, v) for k, v, _w in tx.signs)["picture"] is None
    assert "dark sky (no stars seen)" in tx.why()
    # the same frames shot in a few minutes (the span says flats): not offered at all
    src2 = str(tmp_path / "E2")
    for i in range(30):
        A.asiair(os.path.join(src2, f"Flat_750.0ms_{i:04d}.fit"), "Flat", t0 + timedelta(seconds=5 * i),
                 A.picture("dark", i), 0.75, ra=348.52, dec=57.25)
    assert _scan(src2, lib).type_fixes == []


def test_no_known_target_files_by_pointing_and_adds_no_object(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 1, 30)
    for i in range(30):
        A.asiair(os.path.join(src, f"Flat_750.0ms_{i:04d}.fit"), "Flat", t0 + timedelta(minutes=2 * i),
                 A.picture("sky", i), 0.75, ra=120.0, dec=20.0)
    plan = _scan(src, lib)
    tx = plan.type_fixes[0]
    assert tx.on and not tx.known and tx.filed_as.startswith("RA ")
    assert any("(no known target there)" in n for n in plan.notes)
    ingest.run(plan)
    g = next(g for g in plan.groups if g.kind == "target")
    one = os.path.join(g.folder, "Lights", sorted(os.listdir(os.path.join(g.folder, "Lights")))[0])
    h = fitsinfo.read_header(one)
    assert h["IMAGETYP"] == "Light" and h["ORIGTYPE"] == "Flat" and "OBJECT" not in h


def test_checksum_frame_keeps_its_header_but_gets_the_light_name(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.night_15dec(src, checksum=True)
    A.library(lib)
    plan = _scan(src, lib)
    hd = _row(plan, "HD219134")
    assert any("1 with a CHECKSUM card keeps the header as shot" in c[1] for c in hd.checks)
    ingest.run(plan)
    lights = os.path.join(lib, "Variables", "HD219134", "15Dec26", "Lights")
    first = sorted(os.listdir(lights))[0]
    assert first.startswith("Light_") and fitsinfo.read_header(os.path.join(lights, first))["IMAGETYP"] == "Flat"


def test_source_lights_name_a_target_the_library_does_not_have(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    os.makedirs(os.path.join(lib, "Variables"))
    t0 = datetime(2026, 12, 16, 1, 0)
    A.asiair(os.path.join(src, "Light", "Light_NewStar_0001.fit"), "Light", t0, A.picture("sky", 1), 60.0,
             ra=120.0, dec=20.0, obj="NewStar", site=True)
    for i in range(30):
        A.asiair(os.path.join(src, "Flat", f"Flat_750.0ms_{i:04d}.fit"), "Flat", t0 + timedelta(minutes=2 * i + 5),
                 A.picture("sky", i), 0.75, ra=120.0, dec=20.0)
    plan = _scan(src, lib)
    assert plan.type_fixes[0].filed_as == "NewStar" and plan.type_fixes[0].known
    g = _row(plan, "NewStar")
    assert g.count("light") == 31


def test_precession_brings_the_asiair_mount_position_back_to_j2000():
    f = ingest.Frame(path="x", size=0, kind="flat", ra=348.516555, dec=57.249397,
                     when=datetime(2026, 12, 16, 1, 27, 21))
    ra, dec = ingest._j2000(f)
    assert ingest.sep_deg(ra, dec, A.HD_RA, A.HD_DEC) < 0.1 < ingest.sep_deg(f.ra, f.dec, A.HD_RA, A.HD_DEC)
    f.solved = True
    assert ingest._j2000(f) == (f.ra, f.dec)
    f.solved, f.equinox = False, 2000.0
    assert ingest._j2000(f) == (f.ra, f.dec)


def test_night_from_the_site_clock_setting():
    ingest.SITE.update(utc_offset=-5.0)
    assert ingest.night_of(datetime(2026, 12, 16, 1, 27), None) == date(2026, 12, 15)


# ---- flat sets by exposure ------------------------------------------------------------------------------------------
def test_sky_flats_creeping_up_stay_one_set_a_jump_splits():
    def fl(exp, i):
        return ingest.Frame(path=f"f{exp}_{i}", size=0, kind="flat", exptime=exp, focus=6332.0,
                            night=date(2026, 12, 15))
    creep = [fl(e, i) for i, e in enumerate((1.0, 1.3, 1.8, 2.4, 3.3, 4.5, 6.0))]
    assert len(ingest.flat_sets(creep)) == 1
    jump = [fl(0.0583, i) for i in range(5)] + [fl(0.75, i) for i in range(5)]
    sets = ingest.flat_sets(jump)
    assert [len(s.frames) for s in sets] == [5, 5] and sets[0].key != sets[1].key
    assert sets[0].label() == "Flats (focus 6,332, 58.3 ms)"


# ---- the header card ------------------------------------------------------------------------------------------------
def test_set_type_keeps_pixels_and_other_cards_and_adds_a_block_when_full(tmp_path):
    p = str(tmp_path / "f.fit")
    h = fits.Header()
    h["IMAGETYP"] = "Flat"
    for i in range(30):                                      # fill the first header block to its last card
        h[f"PAD{i:03d}"] = i
    fits.PrimaryHDU(np.arange(12, dtype=np.int16).reshape(3, 4), h).writeto(p)
    data = open(p, "rb").read()
    _h0, hlen = fitsinfo.parse_header_bytes(data)
    out = fitsinfo.set_type(data, "Light", "Flat", "HD219134")
    h1, hlen1 = fitsinfo.parse_header_bytes(out)
    assert h1["IMAGETYP"] == "Light" and h1["ORIGTYPE"] == "Flat" and h1["OBJECT"] == "HD219134"
    assert out[hlen1:] == data[hlen:] and len(out) % 2880 == 0
    again = fitsinfo.set_type(out, "Light", "Light", "Other")  # ORIGTYPE and OBJECT already there: kept
    h2, _ = fitsinfo.parse_header_bytes(again)
    assert h2["ORIGTYPE"] == "Flat" and h2["OBJECT"] == "HD219134"


def test_picture_stats_of_unsigned_16_bit(tmp_path):
    p = A.asiair(str(tmp_path / "x.fit"), "Flat", datetime(2026, 12, 16), A.picture("sky", 3), 0.75)
    st = fitsinfo.picture_stats(p)
    assert st["full"] == 65535 and 480 < st["median"] < 530 and st["top"] - st["median"] > 15 * st["noise"]
    p2 = A.asiair(str(tmp_path / "y.fit"), "Flat", datetime(2026, 12, 16), A.picture("flat", 3), 0.06)
    st2 = fitsinfo.picture_stats(p2)
    assert st2["median"] > 0.25 * st2["full"]


# ---- the window ------------------------------------------------------------------------------------------------------
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


@pytest.fixture
def app(tmp_path, monkeypatch):
    import tkinter as tk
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


@needs_display
def test_fixes_window_round_trip(app, night):
    import data_app
    import settings
    src, lib, made = night
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.probe.now(lib)
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    assert "Fixes: 30 frames" in app.status_var.get()
    rows = {ip.tree.set(i, "target"): i for i in ip.tree.get_children()}
    hd = next(v for k, v in rows.items() if k.startswith("HD219134"))
    assert "30 lights shot as flats" in ip.tree.set(hd, "checks")
    app.refresh_gates()
    assert ip.fixes_button.cget("text") == "Fixes…" and not ip.fixes_button.instate(["disabled"])
    dlg = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)
    assert dlg.win.title() == "Fixes" and len(dlg.type_vars) == 1 and dlg.vars == []
    dlg.type_vars[0][0].set(False)
    dlg.ok()
    assert app.jobs.wait(30)
    assert ip.type_choice == {made["hd"][0]: False} and not ip.plan.type_fixes[0].on
    assert not any(g.label == "HD219134" and g.count("light") for g in ip.plan.groups)
    dlg = data_app.NameFixDialog(app, ip.plan, ip.fixes_chosen)   # and back on
    dlg.type_vars[0][0].set(True)
    dlg.ok()
    assert app.jobs.wait(30)
    assert ip.plan.type_fixes[0].on
    ip.scan()                                                      # a fresh scan forgets the choice
    assert app.jobs.wait(30)
    assert ip.type_choice == {}
