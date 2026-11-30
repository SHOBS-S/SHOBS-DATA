"""SHOBS-DATA M1 core: scan, sort, Work guess, copy + verify, replacement, deleting originals, logs."""
from __future__ import annotations

import os
import threading
from datetime import date, datetime, timezone

import pytest

import fitsinfo
import ingest
import lookup
import settings
from tests import synth


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    yield


def no_vsx(_name):
    return None


@pytest.fixture
def world(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    counts = synth.ssd(src)
    synth.library(lib)
    return src, lib, counts


def by_label(plan, text):
    return next(g for g in plan.groups if text in g.label)


# ---- names and nights ----------------------------------------------------------------------------------------------
def test_night_noon_to_noon_from_site_longitude():
    # 01:00 UTC 30 Nov at 81.94° W is 19:32 local on the 29th: night of 29 Nov
    assert ingest.night_of(datetime(2026, 11, 30, 1, 0, tzinfo=timezone.utc), -81.94) == date(2026, 11, 29)
    # 09:00 local (14:28 UTC) next morning still belongs to the night of the 29th; 12:30 local starts the 30th
    assert ingest.night_of(datetime(2026, 11, 30, 14, 28, tzinfo=timezone.utc), -81.94) == date(2026, 11, 29)
    assert ingest.night_of(datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc), -81.94) == date(2026, 11, 30)
    # eastern hemisphere (Poland, 23° E): 23:00 UTC on 1 Dec is the night of 1 Dec; 03:00 UTC on 2 Dec too
    assert ingest.night_of(datetime(2026, 12, 1, 23, 0, tzinfo=timezone.utc), 23.0) == date(2026, 12, 1)
    assert ingest.night_of(datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc), 23.0) == date(2026, 12, 1)
    # SITELONG given 0..360 east
    assert ingest.night_of(datetime(2026, 11, 30, 1, 0, tzinfo=timezone.utc), 278.06) == date(2026, 11, 29)


def test_night_names():
    d = date(2026, 11, 29)
    assert ingest.night_name(d) == "29Nov26"
    assert ingest.night_name(d, "both") == "29-30Nov26"
    assert ingest.night_name(date(2026, 11, 30), "both") == "30Nov-1Dec26"
    assert ingest.night_name(date(2026, 12, 31), "both") == "31Dec26-1Jan27"
    assert ingest.night_name(d, "iso") == "2026-11-29"
    assert ingest.night_name(date(2026, 10, 1)) == "1Oct26"
    for n, want in (("29Nov26", d), ("29-30Nov26", d), ("17-18Oct 26", date(2026, 10, 17)),
                    ("30Nov-1Dec26", date(2026, 11, 30)), ("2026-11-29", d), ("15Nov26 MOBS (Joanna)",
                                                                              date(2026, 11, 15))):
        assert ingest.night_from_folder(n) == want, n
    assert ingest.night_from_folder("Lights") is None


def test_safe_and_norm_names():
    assert ingest.safe_name('a<b>:c"d/e\\f|g?h*') == "a_b__c_d_e_f_g_h_"
    assert ingest.safe_name("CON") == "_CON"
    assert ingest.safe_name("name. ") == "name"
    assert ingest.norm_name("HD 219134 b") == ingest.norm_name("HD219134") == "hd219134"
    assert ingest.norm_name("TOI-2046 b") == ingest.norm_name("TOI-2046b")
    assert ingest.norm_name("BL Cam") == "blcam"


def test_work_guess():
    assert lookup.guess_work("WASP-12 b", no_vsx)[0] == "Exoplanet"
    assert lookup.guess_work("HAT-P-32b", no_vsx)[0] == "Exoplanet"
    assert lookup.guess_work("HD 219134 b", no_vsx)[0] == "Exoplanet"
    assert lookup.guess_work("BL Cam", lambda n: True)[0] == "Variables"
    assert lookup.guess_work("NGC7789", lambda n: False)[0] == "Discovery"
    assert lookup.guess_work("GSC 03308-00462", no_vsx) == ("Discovery",
                                                           "VSX did not answer, so this is only a guess")
    # a VSX answer is cached; no answer is not
    assert lookup.guess_work("DY Peg", lambda n: True)[0] == "Variables"
    assert lookup.guess_work("DY Peg", no_vsx)[0] == "Variables"


def test_fits_header_and_verify(tmp_path):
    p = synth.frame(str(tmp_path / "a.fit"), "light", datetime(2026, 11, 30, 1, 0), "X", 10.0, 20.0)
    h = fitsinfo.read_header(p)
    assert h["IMAGETYP"] == "Light" and h["OBJECT"] == "X" and h["NAXIS1"] == 64
    assert fitsinfo.frame_kind(h) == "light"
    data = open(p, "rb").read()
    assert ingest.verify_fits(data) == ""
    assert "cut short" in ingest.verify_fits(data[:-2880])
    assert "END" in ingest.verify_fits(data[:2000])
    assert "not a FITS" in ingest.verify_fits(b"hello" * 1000)
    assert fitsinfo.frame_kind({"IMAGETYP": "Dark Flat"}) == "darkflat"
    assert fitsinfo.frame_kind({}, "Bias_0.1ms_0001.fit") == "bias"


# ---- the scan ------------------------------------------------------------------------------------------------------
def test_scan_sorts_into_existing_folders(world):
    src, lib, c = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = by_label(plan, "HD 219134 b")
    assert hd.work == "Variables" and hd.existing is not None          # matched by position, not the name
    assert hd.folder == os.path.join(lib, "Variables", "HD219134", "29Nov26")
    assert len(hd.frames) == c["lights_hd"] and len(hd.flats) == c["flats"]
    toi = by_label(plan, "TOI-2046 b")
    assert toi.folder == os.path.join(lib, "Exoplanet", "TOI-2046b", "29Nov26")
    dk = next(g for g in plan.groups if g.kind == "darks")
    assert dk.folder == os.path.join(lib, "Darks", "120 Sec") and len(dk.frames) == c["darks"]
    assert any(p.endswith("SHOBS-P masters") for p in dk.old_set) and len(dk.old_set) == 3
    bi = next(g for g in plan.groups if g.kind == "bias")
    assert bi.folder == os.path.join(lib, "Bias") and len(bi.old_set) == 1
    assert {g.label for g in plan.replacements()} == {dk.label, bi.label}
    # the Preview frame and the jpg are not copied
    assert plan.files == c["lights_hd"] + c["lights_toi"] + 2 * c["flats"] + c["darks"] + c["bias"]
    assert plan.unique_files == plan.files - c["flats"]
    assert any("Preview" in n for n in plan.notes)


def test_new_target_and_work_change(world, tmp_path):
    src, lib, _ = world
    synth.frame(os.path.join(src, "Autorun", "Light", "BL Cam", "Light_BL Cam_0001.fit"), "light",
                datetime(2026, 11, 30, 2, 0), "BL Cam", 50.0, 63.0, rotator=120)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: n == "BL Cam")
    bl = by_label(plan, "BL Cam")
    assert bl.existing is None and bl.work == "Variables"
    assert bl.folder == os.path.join(lib, "Variables", "BL Cam", "29Nov26")
    assert not bl.flats                                     # flats are at another camera angle than BL Cam's lights
    plan.set_work(bl, "Discovery")
    assert bl.folder == os.path.join(lib, "Discovery", "BL Cam", "29Nov26")
    hd = by_label(plan, "HD 219134 b")
    plan.set_work(hd, "Exoplanet")                          # leaves the Variables folder: its own under Exoplanet
    assert hd.folder == os.path.join(lib, "Exoplanet", "HD 219134 b", "29Nov26")


def test_existing_night_folder_reused_any_style(world):
    src, lib, _ = world
    os.makedirs(os.path.join(lib, "Variables", "HD219134", "29-30Nov26"))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert by_label(plan, "HD 219134 b").folder.endswith(os.path.join("HD219134", "29-30Nov26"))
    plan2 = ingest.scan(src, lib, style="iso", ask_vsx=no_vsx)
    assert by_label(plan2, "TOI-2046 b").folder.endswith("2026-11-29")


def test_source_inside_library_refused(world):
    _, lib, _ = world
    plan = ingest.scan(os.path.join(lib, "Variables"), lib, ask_vsx=no_vsx)
    assert not plan.groups and plan.notes[0].startswith("✖")


# ---- the run -------------------------------------------------------------------------------------------------------
def test_run_copies_verifies_replaces_and_logs(world):
    src, lib, c = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.failed and not res.cancelled
    assert res.copied == plan.files
    night = os.path.join(lib, "Variables", "HD219134", "29Nov26")
    assert len(os.listdir(os.path.join(night, "Lights"))) == c["lights_hd"]
    assert len(os.listdir(os.path.join(night, "Flats"))) == c["flats"]
    assert os.path.isfile(os.path.join(night, "ingest_log.txt"))
    darks = os.path.join(lib, "Darks", "120 Sec")
    names = sorted(os.listdir(darks))
    assert [n for n in names if n.endswith(".fit")] == sorted(f"Dark_120.0s_{i:04d}.fit" for i in range(3))
    assert "SHOBS-P masters" not in names and ingest.STAGING not in names
    assert any(n.startswith("_Replaced ") for n in names)       # (no Recycle Bin off Windows: set aside here)
    assert len(res.replaced) == 2
    # the originals are untouched, and all of them are safe to delete
    assert os.path.isfile(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    assert len(res.verified_sources) == c["lights_hd"] + c["lights_toi"] + c["flats"] + c["darks"] + c["bias"]
    log = ingest.read_ingest_log()
    assert log[-1]["copied"] == plan.files and log[-1]["failed"] == 0
    # a second run finds every file already there and identical
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan2.replacements()                            # the set there now is this set
    res2 = ingest.run(plan2)
    assert res2.copied == 0 and res2.already == plan2.files and not res2.failed
    # delete the originals
    n, left = ingest.delete_originals(res2.verified_sources, res2.dests)
    assert not left and n == len(res2.verified_sources)
    assert not os.path.exists(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    assert os.path.isfile(os.path.join(src, "Preview", "Preview_0001.fit"))   # never touched


def test_declined_replacement_keeps_old_set(world):
    src, lib, _ = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace=set())
    darks = os.path.join(lib, "Darks", "120 Sec")
    assert sorted(n for n in os.listdir(darks) if n.endswith(".fit")) == ["Dark_old_0000.fit", "Dark_old_0001.fit"]
    assert os.path.isdir(os.path.join(darks, "SHOBS-P masters"))
    dk = next(g for g in plan.groups if g.kind == "darks")
    assert dk.state.startswith("Skipped")
    assert not any("Dark_120" in p for p in res.verified_sources)   # not copied: its originals are not deletable


def test_corrupt_original_fails_and_is_not_deletable(world):
    src, lib, _ = world
    bad = os.path.join(src, "Autorun", "Light", "TOI-2046 b", "Light_TOI-2046 b_60s_0002.fit")
    data = open(bad, "rb").read()
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    open(bad, "wb").write(data[:-3000])                        # cut short after the scan (M2 finds it AT the scan)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert [p for p, _ in res.failed] == [bad]
    assert "cut short" in res.failed[0][1]
    assert bad not in res.verified_sources
    toi = by_label(plan, "TOI-2046 b")
    assert toi.state.startswith("✖")
    assert not os.path.exists(os.path.join(toi.folder, "Lights", os.path.basename(bad)))
    assert not any(n.endswith(".part") for n in os.listdir(os.path.join(toi.folder, "Lights")))


def test_different_file_same_name_not_overwritten(world):
    src, lib, _ = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    toi = by_label(plan, "TOI-2046 b")
    f = toi.frames[0]
    dst = os.path.join(toi.folder, "Lights", os.path.basename(f.path))
    synth.frame(dst, "light", datetime(2026, 1, 1), "other", seed=99)
    before = open(dst, "rb").read()
    res = ingest.run(plan, replace=set())
    assert (f.path, "a different file with this name is already there (left as it is)") in res.failed
    assert open(dst, "rb").read() == before


def test_cancel_leaves_no_part_files(world):
    src, lib, _ = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    stop = threading.Event()
    seen = []

    def step(text):
        seen.append(text)
        if len(seen) == 3:
            stop.set()
    res = ingest.run(plan, step=step, cancel=stop, replace={g.label for g in plan.replacements()})
    assert res.cancelled
    for root, _d, files in os.walk(lib):
        assert not any(f.endswith(".part") for f in files)
        assert ingest.STAGING not in root
    assert os.path.isdir(os.path.join(lib, "Darks", "120 Sec", "SHOBS-P masters"))   # old set untouched


def test_flats_without_lights_go_to_unsorted(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "Flat", "Flat_0001.fit"), "flat", datetime(2026, 11, 30, 1, 0))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [g.kind for g in plan.groups] == ["flats"]
    assert plan.groups[0].folder == os.path.join(lib, "Unsorted", "29Nov26")
    res = ingest.run(plan)
    assert res.copied == 1
    assert os.listdir(os.path.join(lib, "Unsorted", "29Nov26", "Flats")) == ["Flat_0001.fit"]


def test_settings_roundtrip():
    s = settings.load()
    assert s["library"] == "" and s["night_style"] == "start"
    s["library"] = "W:\\"
    assert settings.save(s)
    assert settings.load()["library"] == "W:\\"


def test_morning_flats_go_with_the_next_nights_lights(tmp_path):
    """John's 15Nov26: flats shot at 07:43 on 15 Nov (night of 14 Nov, no lights then), lights that evening. The flats
    carry no SITELONG (ASIAIR writes it on lights only): the night comes from the lights' site, not the computer."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "Light", "L1.fit"), "light", datetime(2026, 11, 16, 0, 55), "HD219134", 348.2,
                57.2, rotator=30)
    for i in range(2):
        p = synth.frame(os.path.join(src, "Flat", f"F{i}.fit"), "flat", datetime(2026, 11, 15, 12, 43), rotator=211)
        from astropy.io import fits
        with fits.open(p, mode="update") as h:
            del h[0].header["SITELONG"]
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [g.kind for g in plan.groups] == ["target"]
    g = plan.groups[0]
    assert g.night == date(2026, 11, 15) and len(g.flats) == 2
    assert "night of 14Nov26" in g.note
    assert all(f.night == date(2026, 11, 14) for f in g.flats)


# ---- the review's findings (Fable, 30 Nov 2026) --------------------------------------------------------------------
def test_failed_dark_set_is_not_offered_for_deletion(world):
    """M1: one new dark cut short: the set is not moved in, so none of its originals may be deleted."""
    src, lib, _ = world
    bad = os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0001.fit")
    data = open(bad, "rb").read()
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    open(bad, "wb").write(data[:-3000])                        # cut short after the scan: the copy fails
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not any("Dark_120" in p for p in res.verified_sources)
    dk = next(g for g in plan.groups if g.kind == "darks")
    assert dk.state.endswith("(old set kept)")
    assert os.path.isdir(os.path.join(lib, "Darks", "120 Sec", "SHOBS-P masters"))


def test_library_inside_source_is_left_out(tmp_path):
    """M2.1: library under the source: its frames are never read as originals."""
    src = str(tmp_path / "Astro")
    lib = os.path.join(src, "Library")
    synth.library(lib)
    synth.frame(os.path.join(src, "Capture", "L.fit"), "light", datetime(2026, 11, 30, 1, 0), "X", 10.0, 10.0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert all(not ingest.inside(f.path, lib) for g in plan.groups for f in g.frames + g.flats)
    assert plan.unique_files == 1 and any("library is inside" in n for n in plan.notes)


def test_source_in_library_any_spelling_refused(world, tmp_path):
    """M2.2 / S10: a link to a library folder is refused; a capture folder elsewhere on the library drive is fine."""
    _, lib, _ = world
    link = str(tmp_path / "link")
    os.symlink(os.path.join(lib, "Variables"), link)
    assert ingest.source_problem(link, lib).startswith("That folder is inside the library")
    os.makedirs(os.path.join(lib, "Incoming"))
    assert ingest.source_problem(os.path.join(lib, "Incoming"), lib) == ""
    assert ingest.source_problem(lib, lib).startswith("That is the library itself")


def test_same_file_is_never_already(tmp_path):
    p = synth.frame(str(tmp_path / "a.fit"), "light", datetime(2026, 11, 30, 1, 0))
    assert ingest.copy_verified(p, p)[0] == "failed"


def test_same_named_old_dark_goes_with_the_old_set(world):
    """M3: an old dark with a new dark's name but other content is replaced into the Recycle Bin, not overwritten."""
    src, lib, _ = world
    old = os.path.join(lib, "Darks", "120 Sec", "Dark_120.0s_0000.fit")
    synth.frame(old, "dark", datetime(2026, 10, 1), exptime=120, seed=77)
    before = open(old, "rb").read()
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    dk = next(g for g in plan.groups if g.kind == "darks")
    assert old in dk.old_set
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    aside = [r for r in os.listdir(os.path.join(lib, "Darks", "120 Sec")) if r.startswith("_Replaced ")]
    assert open(os.path.join(lib, "Darks", "120 Sec", aside[0], "Dark_120.0s_0000.fit"), "rb").read() == before
    assert res.replaced and res.replaced[0][2].endswith(aside[0])


def test_same_set_again_keeps_its_masters(world):
    """S4: the same dark set ingested twice: nothing to replace, SHOBS-P's new masters stay."""
    src, lib, _ = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    ingest.run(plan, replace={g.label for g in plan.replacements()})
    os.makedirs(os.path.join(lib, "Darks", "120 Sec", "SHOBS-P masters"))
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan2.replacements()


def test_unexpected_error_fails_one_file_and_logs(world):
    """M5: a file where a night folder should be: that target's frames fail, the run goes on, the logs are written."""
    src, lib, _ = world
    os.makedirs(os.path.join(lib, "Exoplanet", "TOI-2046b"), exist_ok=True)
    open(os.path.join(lib, "Exoplanet", "TOI-2046b", "29Nov26"), "w").write("in the way")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace=set())
    assert len(res.failed) == 7 and res.files_ok > 0             # 4 TOI lights + 3 flats copies
    assert ingest.read_ingest_log()[-1]["failed"] == 4 + 3      # the flats' other copies (HD) did fine, but an
    #                                                             original counts as failed if any copy failed


def test_bad_naxis_is_a_failure_not_a_crash():
    data = bytearray(b" " * 2880)
    cards = ["SIMPLE  =                    T", "BITPIX  =                   16", "NAXIS   =                    2",
             "NAXIS1  = 'abc'", "NAXIS2  =                    2", "END"]
    for i, c in enumerate(cards):
        data[i * 80:i * 80 + len(c)] = c.encode()
    assert "not a number" in ingest.verify_fits(bytes(data))


def test_astropy_warning_is_not_a_failure(tmp_path):
    """S6: a non-ASCII byte in a header value: copied, verified."""
    p = synth.frame(str(tmp_path / "a.fit"), "light", datetime(2026, 11, 30, 1, 0), "Xx")
    data = bytearray(open(p, "rb").read())
    i = data.index(b"'Xx")
    data[i + 1] = 0xE9
    open(p, "wb").write(bytes(data))
    assert ingest.copy_verified(p, str(tmp_path / "out" / "a.fit")) == ("copied", "")


def test_flats_at_another_angle_get_the_warning(tmp_path):
    """S3: the night's only target is at 120°, its flats at 30°: they go with it, with the ⚠ note."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "L.fit"), "light", datetime(2026, 11, 30, 1, 0), "X", 10.0, 10.0, rotator=120)
    synth.frame(os.path.join(src, "F.fit"), "flat", datetime(2026, 11, 30, 2, 0), rotator=30)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.groups[0].flats and plan.groups[0].note.startswith("⚠ Its flats are at another camera angle")


def test_same_name_twice_keeps_both(tmp_path):
    """S11: two runs both numbering from 0001 for one target and night."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    for run_, seed in (("run1", 1), ("run2", 2)):
        synth.frame(os.path.join(src, run_, "Light_0001.fit"), "light", datetime(2026, 11, 30, 1, seed), "X", 10.0,
                    10.0, seed=seed)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan)
    assert not res.failed and sorted(os.listdir(os.path.join(plan.groups[0].folder, "Lights"))) == [
        "Light_0001 (2).fit", "Light_0001.fit"]


def test_delete_checks_the_copies_and_stops_on_cancel(world):
    """S1 / S12: a copy gone from the library keeps its original; Cancel stops between files."""
    src, lib, _ = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    victim = res.verified_sources[0]
    os.remove(res.dests[victim][0])
    stop = threading.Event()
    calls = []

    def step(t):
        calls.append(t)
        if len(calls) == 2:
            stop.set()
    n, kept = ingest.delete_originals(res.verified_sources, res.dests, step, stop)
    assert os.path.exists(victim)
    assert any(w == "not deleted: stopped" for _p, w in kept) and n < len(res.verified_sources)


def test_safe_name_keeps_extension():
    n = ingest.safe_name("x" * 200 + ".fit")
    assert n.endswith(".fit") and len(n) == 120


def test_sexagesimal_sitelong_and_offset_dates():
    h = {"IMAGETYP": "Light", "DATE-OBS": "2026-11-30T01:00:00+00:00", "SITELONG": "-81 56 24"}
    f = ingest.frame_from_header("x.fit", h, 1)
    assert f.night == date(2026, 11, 29)


# ---- check 2's findings --------------------------------------------------------------------------------------------
def test_partly_moved_in_set_offers_no_originals(world, monkeypatch):
    """S1: moving the new set in stops on its second file: none of that set's originals may be deleted."""
    src, lib, _ = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    real_replace, calls = os.replace, []

    def flaky(a, b):
        if ingest.STAGING in a and not a.endswith(".part") and os.path.basename(a).startswith("Dark_120"):
            calls.append(a)
            if len(calls) == 2:
                raise PermissionError("held open")
        return real_replace(a, b)
    monkeypatch.setattr(ingest.os, "replace", flaky)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    monkeypatch.setattr(ingest.os, "replace", real_replace)
    assert not any("Dark_120" in p for p in res.verified_sources)
    dk = next(g for g in plan.groups if g.kind == "darks")
    assert dk.state.startswith("✖ new set only partly")
    # a later scan + run clears the leftover staging folder (N3)
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    ingest.run(plan2, replace={g.label for g in plan2.replacements()})
    assert ingest.STAGING not in os.listdir(os.path.join(lib, "Darks", "120 Sec"))


def test_ra_hours_string_and_plain_numbers():
    """S3: RA as 'hh mm ss' is hours; plain numeric keys are not read as sexagesimal."""
    ra, dec = fitsinfo.ra_dec({"RA": "05 35 17.3", "DEC": "-05 23 28"})
    assert abs(ra - 83.822) < 0.01 and abs(dec + 5.391) < 0.01
    assert fitsinfo.num({"GAIN": "1 1"}, "GAIN") is None
    assert fitsinfo.longitude({"SITELONG": "-81 56 24"}) == pytest.approx(-81.94)


def test_date_only_is_its_own_night():
    """N6: DATE-OBS with no time files under that date."""
    f = ingest.frame_from_header("x.fit", {"IMAGETYP": "Light", "DATE-OBS": "2026-11-30", "SITELONG": -81.94}, 1)
    assert f.night == date(2026, 11, 30)


def test_same_set_with_renamed_frames_again_replaces_nothing(tmp_path):
    """N2: a dark set holding a '(2)' name, ingested twice: the second scan replaces nothing."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    for run_, seed in (("a", 1), ("b", 2)):
        synth.frame(os.path.join(src, run_, "Dark_0001.fit"), "dark", datetime(2026, 11, 30, 5, seed), exptime=60,
                    seed=seed)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    ingest.run(plan)
    os.makedirs(os.path.join(lib, "Darks", "60 Sec", "SHOBS-P masters"))
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan2.replacements()


def test_plural_wording():
    assert ingest.nof(1, "frame") == "1 frame" and ingest.nof(2, "copy", "copies") == "2 copies"


def test_date_with_time_obs_is_not_date_only():
    """Check 3, S2: DATE-OBS date + TIME-OBS: the time counts (03:15 UTC at 81.94 W is the night of 29 Nov)."""
    f = ingest.frame_from_header("x.fit", {"IMAGETYP": "Light", "DATE-OBS": "2026-11-30", "TIME-OBS": "03:15:22",
                                           "SITELONG": -81.94}, 1)
    assert f.night == date(2026, 11, 29) and not f.date_only


def test_vanished_old_set_wording():
    assert ingest.describe_old_set([]) == "the old set (already gone)"


def test_unreadable_time_obs_keeps_the_date():
    """Check 4, S2: a TIME-OBS that does not read leaves the date-only night, never Undated."""
    for t in ({"UT": 3.256}, {"TIME-OBS": "03 15 22"}, {"UTSTART": "031522"}):
        f = ingest.frame_from_header("x.fit", {"IMAGETYP": "Light", "DATE-OBS": "2026-11-30", **t}, 1)
        assert f.night == date(2026, 11, 30) and f.date_only, t
    f = ingest.frame_from_header("x.fit", {"IMAGETYP": "Light", "DATE-OBS": "2026-11-30", "TIME-OBS": "03:15",
                                           "SITELONG": -81.94}, 1)
    assert f.night == date(2026, 11, 29) and not f.date_only
