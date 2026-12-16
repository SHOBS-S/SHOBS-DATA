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
    plan2 = _scan(src, lib)                                    # scanned again: every copy is already there
    chk = next(c[1] for c in _row(plan2, "HD219134").checks if "labeled Flat" in c[1])
    assert chk.endswith("; already in the library, as filed before (OBJECT as it is there).") and "Light_" not in chk
    res = ingest.run(plan2)
    assert res.copied == 0 and not res.failed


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


# ---- Fable review 140 (R1) -----------------------------------------------------------------------------------------
def _run(src, n, t0, ra, dec, pic="sky", exp=0.75, step_min=2.0, dra=0.0, ddec=0.0, sub="Flat", extra=None, seed=0):
    out = []
    for i in range(n):
        f = i / max(1, n - 1)
        out.append(A.asiair(os.path.join(src, sub, f"Flat_{exp * 1000:.1f}ms_{seed + i:04d}.fit"), "Flat",
                            t0 + timedelta(minutes=step_min * i), A.picture(pic, seed + i), exp,
                            ra=ra + dra * f, dec=dec + ddec * f, extra=extra))
    return out


def test_r1_1_an_unsolved_library_light_is_compared_in_j2000_too(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    os.makedirs(os.path.join(lib, "Variables"))
    # the library's light: the mount's position of date for HD 219134 (unsolved, no EQUINOX), as the ASIAIR writes it
    A.asiair(os.path.join(lib, "Variables", "HD219134", "14Dec26", "Lights", "Light_0001.fit"), "Light",
             datetime(2026, 12, 15, 1, 0), A.picture("sky", 1), 0.75, ra=348.6156, dec=57.3165, obj="HD219134",
             site=True)
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 348.6156, 57.3165)
    plan = _scan(src, lib)
    tx = plan.type_fixes[0]
    assert tx.known and tx.filed_as == "HD219134" and tx.on
    assert _row(plan, "HD219134").folder.startswith(os.path.join(lib, "Variables", "HD219134"))


def test_r1_2_a_drifting_run_with_no_known_target_is_one_row(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 120.0, 20.0, dra=0.71, ddec=-0.34)
    plan = _scan(src, lib)
    rows = [g for g in plan.groups if g.kind == "target"]
    assert len(rows) == 1 and rows[0].count("light") == 30 and rows[0].label == plan.type_fixes[0].filed_as


def test_r1_3_two_targets_back_to_back_are_two_runs(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 1, 30)
    _run(src, 15, t0, 348.5166, 57.2494, step_min=2)                                     # HD 219134 for 28 min
    _run(src, 15, t0 + timedelta(minutes=30), 42.5, 51.0, step_min=2, seed=100)          # then S033, same exposure
    plan = _scan(src, lib)
    assert sorted(tx.filed_as for tx in plan.type_fixes) == ["HD219134", "S033"]
    assert _row(plan, "HD219134").count("light") == 15 and _row(plan, "S033").count("light") == 15


def test_r1_4_a_blank_object_card_is_filled_in(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494, extra={"OBJECT": ""})
    plan = _scan(src, lib)
    ingest.run(plan)
    d = os.path.join(lib, "Variables", "HD219134", "15Dec26", "Lights")
    assert fitsinfo.read_header(os.path.join(d, sorted(os.listdir(d))[0]))["OBJECT"] == "HD219134"


def test_r1_6_object_is_the_spelling_the_targets_lights_carry(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    os.makedirs(os.path.join(lib, "Variables"))
    A.asiair(os.path.join(lib, "Variables", "Vega field", "1Dec26", "Lights", "Light_0001.fit"), "Light",
             datetime(2026, 12, 2, 1, 0), A.picture("sky", 1), 1.0, obj="Alpha Lyr", site=True,
             extra={"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRVAL1": 279.2347, "CRVAL2": 38.7837})
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 279.40, 38.82)
    plan = _scan(src, lib)
    assert plan.type_fixes[0].filed_as == "Vega field"
    ingest.run(plan)
    g = _row(plan, "Vega field")
    d = os.path.join(g.folder, "Lights")
    assert fitsinfo.read_header(os.path.join(d, sorted(os.listdir(d))[0]))["OBJECT"] == "Alpha Lyr"


def test_r1_7_a_called_off_scan_keeps_no_fixes(night):
    import threading
    src, lib, _made = night
    ev = threading.Event()

    def step(text):
        if text.startswith("Reading the library") or text.startswith("Guessing"):
            ev.set()
    plan = ingest.scan(src, lib, step=step, ask_vsx=lambda _n: None, cancel=ev)
    assert "Scan called off." in plan.notes
    assert plan.type_fixes == [] and not any("labeled Flat" in n for n in plan.notes)


def test_r1_8_bright_flats_away_from_the_pole_count_as_the_nights_flats(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 1, 30)
    _run(src, 30, t0, 348.5166, 57.2494)
    _run(src, 5, datetime(2026, 12, 16, 12, 0), 200.0, 30.0, pic="flat", exp=2.5, step_min=0.1, sub="Panel", seed=50)
    tx = _scan(src, lib).type_fixes[0]
    assert dict((k, v) for k, v, _w in tx.signs)["exposure"] is True


def test_r1_9_undated_frames_have_no_span_sign(tmp_path):
    from tests import asflat_synth
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    paths = _run(src, 6, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494)
    for p in paths:
        with fits.open(p, mode="update") as hd:
            del hd[0].header["DATE-OBS"]
    plan = _scan(src, lib)
    assert all(dict((k, (v, w)) for k, v, w in tx.signs)["span"] == (None, "no time in the header")
               for tx in plan.type_fixes)


def test_r1_10_and_14_wording_when_the_picture_cannot_confirm_and_for_one_frame(tmp_path, monkeypatch):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494)
    _run(src, 3, datetime(2026, 12, 16, 12, 41), 103.4, 89.0, pic="flat", exp=0.0583, step_min=0.05, sub="Real",
         seed=60)
    monkeypatch.setattr(fitsinfo, "picture_stats", lambda _p, step=4: None)
    plan = _scan(src, lib)
    tx = plan.type_fixes[0]
    assert not tx.on and tx.doubt() == "its picture can't confirm it" and "dark sky" not in tx.why()
    assert any(n.startswith("⚠ 30 frames labeled Flat may be lights of HD219134 (58 min, 0.75 s), but its picture "
                            "can't confirm it") for n in plan.notes)
    monkeypatch.undo()
    src1 = str(tmp_path / "E1")
    _run(src1, 1, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494)
    plan1 = _scan(src1, lib, type_choice={})
    assert any(n.startswith("⚠ 1 frame labeled Flat may be a light of HD219134") and n.endswith("Fixes… to file it as "
                                                                                                "a light.")
               for n in plan1.notes)
    plan1b = _scan(src1, lib, type_choice={plan1.type_fixes[0].paths[0]: True})
    assert any(c[1].startswith("1 frame labeled Flat is filed as a light of HD219134")
               for c in _row(plan1b, "HD219134").checks)


def test_r1_12_creeping_sky_flats_are_one_run_and_read_once(tmp_path, monkeypatch):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    t0 = datetime(2026, 12, 16, 12, 0)
    for i, e in enumerate((1.0, 1.2, 1.4, 1.7, 2.0, 2.4, 2.9, 3.5, 4.2, 5.0)):
        A.asiair(os.path.join(src, f"Flat_{e}s_{i:04d}.fit"), "Flat", t0 + timedelta(minutes=3 * i),
                 A.picture("flat", i), e, ra=200.0, dec=30.0)
    calls = []
    real = fitsinfo.picture_stats
    monkeypatch.setattr(fitsinfo, "picture_stats", lambda p, step=4: calls.append(p) or real(p, step))
    plan = _scan(src, lib)
    assert plan.type_fixes == [] and len(calls) <= 3


def test_r1_13_no_rename_claimed_for_a_name_without_flat_prefix(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    for i in range(30):
        A.asiair(os.path.join(src, f"HD_{i:04d}_flat.fit"), "Flat", datetime(2026, 12, 16, 1, 30) + timedelta(
            minutes=2 * i), A.picture("sky", i), 0.75, ra=348.5166, dec=57.2494)
    plan = _scan(src, lib)
    chk = next(c[1] for c in _row(plan, "HD219134").checks if "labeled Flat" in c[1])
    assert "Light_" not in chk


def test_r1_15_an_object_on_the_frames_is_their_name(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494, extra={"OBJECT": "HD219134"})
    plan = _scan(src, lib)
    assert plan.type_fixes[0].filed_as == "HD219134" and plan.type_fixes[0].known
    assert _row(plan, "HD219134").count("light") == 30


def test_r1_16_one_unit_in_a_set_label():
    fr = [ingest.Frame(path=f"f{i}", size=0, kind="flat", exptime=e, focus=6000.0, night=date(2026, 12, 15))
          for i, e in enumerate((0.0667, 0.09, 0.15))]
    assert ingest.flat_sets(fr)[0].label() == "Flats (focus 6,000, 66.7 ms to 150.0 ms)"


def test_r1_resort_with_a_type_fix_applies_it_once(tmp_path):
    """A cut-name light already in the whole name's folder as shot makes the scan sort a second time (Fable
    D120R4-2): the lights saved as flats are found once, filed once, said once."""
    import shutil
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.night_15dec(src, with_s033=False)
    A.library(lib)
    whole = "2MASS J02481220+5052548"
    cut = whole[:20]
    A.asiair(os.path.join(lib, "Variables", whole, "14Dec26", "Lights", "Light_w_0001.fit"), "Light",
             datetime(2026, 12, 15, 3, 0), A.picture("sky", 9), 180.0, ra=42.05, dec=50.88, obj=whole, site=True)
    p = A.asiair(os.path.join(src, "Plan", "Light", "S", "Light_cut_0001.fit"), "Light",
                 datetime(2026, 12, 16, 3, 16), A.picture("sky", 8), 180.0, ra=42.05, dec=50.88, obj=cut, site=True,
                 focus=6207)
    dest = os.path.join(lib, "Variables", whole, "15Dec26", "Lights")
    os.makedirs(dest)
    shutil.copy2(p, os.path.join(dest, "Light_cut_0001.fit"))
    plan = _scan(src, lib)
    assert plan.kept_as_shot == 1                          # the resort happened
    assert len(plan.type_fixes) == 1 and plan.type_fixes[0].on
    assert sum("labeled Flat" in n for n in plan.notes) == 1
    assert _row(plan, "HD219134").count("light") == 30


@needs_display
def test_r1_5_ingest_history_shows_the_run(app, night):
    import tkinter as tk
    src, lib, _made = night
    ingest.run(_scan(src, lib))
    app.show_history()
    app.update()
    text = app.log_page.detail.get("1.0", tk.END)
    assert "Lights saved as flats 15Dec26: 30 frames labeled Flat, HD219134: filed as lights" in text


# ---- Fable review 140 (R2) -----------------------------------------------------------------------------------------
def test_r2_1_an_unknown_target_run_rescanned_after_its_ingest_is_found_there(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    paths = _run(src, 30, datetime(2026, 12, 16, 1, 30), 120.0, 20.0, dra=0.71, ddec=-0.34)
    res = ingest.run(_scan(src, lib))
    assert res.copied == 30 and not res.failed
    plan2 = _scan(src, lib)
    tx = plan2.type_fixes[0]
    assert tx.known and tx.filed_as.startswith("RA ")         # its own new folder now
    assert not any("OBJECT set to RA" in c[1] for g in plan2.groups for c in g.checks)
    assert any(c[1].endswith("; already in the library, as filed before (OBJECT as it is there).")
               for g in plan2.groups for c in g.checks)
    res2 = ingest.run(plan2)
    assert res2.copied == 0 and res2.already == 30 and not res2.failed
    assert set(paths) <= set(res2.verified_sources)


def test_r2_1b_a_renamed_target_folder_still_finds_its_copies(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494)
    ingest.run(_scan(src, lib))
    # the target's own lights now spell it another way: the copies already say HD219134
    old = os.path.join(lib, "Variables", "HD219134", "14Dec26", "Lights", "Light_HD219134_0.75s_0001.fit")
    with fits.open(old, mode="update") as hd:
        hd[0].header["OBJECT"] = "HD 219134"
    plan = _scan(src, lib)
    chk = next(c[1] for c in _row(plan, "HD219134").checks if "labeled Flat" in c[1])
    assert "OBJECT set to" not in chk and "already in the library" in chk
    res = ingest.run(plan)
    assert res.copied == 0 and res.already == 30 and not res.failed


def test_r2_2_the_row_goes_where_the_fix_said(tmp_path):
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    os.makedirs(os.path.join(lib, "Variables"))
    # A: a solved library light at J2000 120/+20; the run's mount position 120/+20 OF DATE is 0.37° from it
    A.asiair(os.path.join(lib, "Variables", "Other", "1Dec26", "Lights", "Light_0001.fit"), "Light",
             datetime(2026, 12, 2, 1, 0), A.picture("sky", 1), 1.0, obj="Other", site=True,
             extra={"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRVAL1": 120.0, "CRVAL2": 20.0})
    _run(src, 30, datetime(2026, 12, 16, 1, 30), 120.0, 20.0)
    plan = _scan(src, lib)
    tx = plan.type_fixes[0]
    g = next(g for g in plan.groups if g.kind == "target")
    assert not tx.known and not g.folder.startswith(os.path.join(lib, "Variables", "Other"))
    # B: frames with their own OBJECT, drifting away from HD219134: filed where the fix says
    src2, lib2 = str(tmp_path / "E2"), str(tmp_path / "W2")
    A.library(lib2)
    _run(src2, 30, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494, dra=0.71, ddec=-0.34,
         extra={"OBJECT": "FlatField"})
    plan2 = _scan(src2, lib2)
    tx2 = plan2.type_fixes[0]
    g2 = next(g for g in plan2.groups if g.kind == "target")
    assert tx2.known and tx2.filed_as == "HD219134"
    assert g2.folder.startswith(os.path.join(lib2, "Variables", "HD219134"))


@needs_display
def test_r2_4_ingest_history_says_a_light_for_one_frame(app, tmp_path):
    import tkinter as tk
    src, lib = str(tmp_path / "E"), str(tmp_path / "W")
    A.library(lib)
    p = _run(src, 1, datetime(2026, 12, 16, 1, 30), 348.5166, 57.2494)
    ingest.run(_scan(src, lib, type_choice={p[0]: True}))
    app.show_history()
    app.update()
    assert "1 frame labeled Flat, HD219134: filed as a light" in app.log_page.detail.get("1.0", tk.END)
