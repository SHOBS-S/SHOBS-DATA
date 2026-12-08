"""SHOBS-DATA 1.1.0: the four-app Fable review's DATA findings (DATA-1 to DATA-16) and the cross-app ones that land on
DATA. Each test names its finding."""
from __future__ import annotations

import os
import shutil

import pytest

import ingest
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
    synth.ssd(src)
    synth.library(lib)
    return src, lib


# ---- DATA-1: a scan made without the library, or a library changed between Scan and Copy ----------------------------
def test_data1_no_scan_while_the_library_is_away(world, tmp_path):
    src, lib = world
    away = str(tmp_path / "W_unplugged")
    plan = ingest.scan(src, away, ask_vsx=no_vsx)
    assert not plan.groups and plan.notes and plan.notes[0].startswith("✖ The library")
    assert "cannot be reached" in plan.notes[0]


def test_data1_the_drive_back_after_the_scan_copies_nothing(world, tmp_path):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    before = sorted(os.listdir(os.path.join(lib, "Darks", "120 Sec")))
    hidden = lib + "_away"
    os.rename(lib, hidden)                       # the drive goes away after the scan …
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert res.stale and "cannot be reached" in res.stale and res.copied == 0
    os.rename(hidden, lib)                       # … and comes back: still nothing from the old plan
    assert sorted(os.listdir(os.path.join(lib, "Darks", "120 Sec"))) == before


def test_data1_a_dark_set_changed_since_the_scan_stops_the_copy(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    synth.frame(os.path.join(lib, "Darks", "120 Sec", "Dark_hand_0009.fit"), "dark",
                synth.datetime(2026, 10, 7, 3, 0), exptime=120, seed=77)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert res.stale and "Darks" in res.stale and res.copied == 0
    assert not os.path.exists(os.path.join(lib, "Variables", "HD219134", "29Nov26"))
    assert ingest.LIBRARY_CHANGED.split("(")[0] in res.stale


def test_data1_a_new_target_folder_since_the_scan_stops_the_copy(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    os.makedirs(os.path.join(lib, "Exoplanet", "HD 219134 b"))
    res = ingest.run(plan)
    assert res.stale and "Exoplanet" in res.stale and res.copied == 0


def test_data1_an_unchanged_library_copies_as_before(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.stale and res.copied == plan.files


# ---- DATA-2: a set at another gain / offset / binning / temperature is never replaced unasked ------------------------
def _darks_at(lib, gain, temp, n=3):
    d = os.path.join(lib, "Darks", "120 Sec")
    shutil.rmtree(d, ignore_errors=True)
    for i in range(n):
        synth.frame(os.path.join(d, f"Dark_lib_{i:04d}.fit"), "dark", synth.datetime(2026, 10, 6, 15, 0), exptime=120,
                    gain=gain, temp=temp, seed=60 + i)


def test_data2_other_gain_is_asked(world):
    src, lib = world
    _darks_at(lib, gain=0, temp=-10)            # the SSD's darks are gain 100
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.old_set and "gain 100" in g.setup_change and "gain 0" in g.setup_change
    assert not ingest.replaces_quietly(g)


def test_data2_same_setup_bigger_set_still_replaces_quietly(world):
    src, lib = world
    _darks_at(lib, gain=100, temp=-10, n=2)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.old_set and not g.setup_change and ingest.replaces_quietly(g)


# ---- DATA-3: Windows: "Add a folder…" knows a folder inside the library --------------------------------------------
@pytest.mark.parametrize("lib", ["W:\\", "W:\\Astro", "w:/astro/"])
def test_data3_inside_the_library_on_windows(monkeypatch, lib):
    import ntpath
    import catalogue
    monkeypatch.setattr(os, "sep", "\\")
    monkeypatch.setattr(os.path, "normpath", ntpath.normpath)
    child = "W:\\Astro\\Variables\\HD219134\\29Nov26" if "stro" in lib.lower() else "W:\\Variables\\HD219134\\29Nov26"
    assert catalogue.path_inside(child, lib)
    assert not catalogue.path_inside("D:\\Capture\\29Nov26", lib)
    assert not catalogue.path_inside("W:\\Astronomy\\x", "W:\\Astro")


def test_data3_the_app_uses_the_slash_rule():
    import inspect
    import data_app
    src = inspect.getsource(data_app.QualityPage.add_folder)
    assert "path_inside" in src and "os.sep" not in src


# ---- DATA-4: a library night with its frames loose in the night folder -----------------------------------------------
def test_data4_loose_darks_and_flats_are_not_lights(tmp_path):
    import qc
    night = tmp_path / "W" / "Variables" / "BL Cam" / "2026-11-08"
    t = synth.datetime(2026, 11, 9, 2, 0)
    for i in range(3):
        synth.frame(str(night / f"Light_{i:04d}.fit"), "light", t, "BL Cam", 50.0, 60.0, seed=i)
    synth.frame(str(night / "Dark_120s_0001.fit"), "dark", t, exptime=120, seed=9)
    synth.frame(str(night / "Flat_0001.fit"), "flat", t, exptime=1, seed=8)
    got = qc.light_files([str(night)], by_header=False)
    assert sorted(os.path.basename(p) for p in got) == [f"Light_{i:04d}.fit" for i in range(3)]
    lights = night / "Lights"
    lights.mkdir()
    shutil.copy(str(night / "Light_0000.fit"), str(lights / "Dark_named_light.fit"))
    assert len(qc.light_files([str(lights)], by_header=False)) == 1     # a Lights folder: every file, by place


# ---- DATA-5: before an original is deleted, its copy and the original are read again --------------------------------
def test_data5_a_copy_changed_on_disk_keeps_its_original(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert res.copy_sums and set(res.orig_sums) >= set(res.verified_sources)
    victim = res.verified_sources[0]
    copy = res.dests[victim][0]
    with open(copy, "r+b") as fh:                # same size, one byte different: what a bad drive write looks like
        fh.seek(-1, 2)
        b = fh.read(1)
        fh.seek(-1, 2)
        fh.write(bytes([b[0] ^ 1]))
    n, kept = ingest.delete_originals(res.verified_sources, res.dests, sizes=res.sizes,
                                      copy_sums=res.copy_sums, orig_sums=res.orig_sums)
    assert (victim, ingest.REREAD_COPY) in kept and os.path.exists(victim)
    assert n == len(set(res.verified_sources)) - 1
    import data_app
    assert data_app.delete_words(n, kept).count("✖") == 1


def test_data5_an_original_reading_differently_is_kept(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    victim = res.verified_sources[-1]
    res.orig_sums[victim] = "0" * 64              # as if the first read of the original had been wrong
    n, kept = ingest.delete_originals(res.verified_sources, res.dests, sizes=res.sizes,
                                      copy_sums=res.copy_sums, orig_sums=res.orig_sums)
    assert kept == [(victim, ingest.REREAD_ORIG)] and os.path.exists(victim)


def test_data5_fixed_and_staged_copies_carry_their_proof(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    for p in res.verified_sources:
        for c in res.dests[p]:
            assert os.path.exists(c) and res.copy_sums.get(c) == ingest.sha256_file(c)
            assert "_staging" not in c


# ---- DATA-8: a name already used by a different file in the night folder ---------------------------------------------
def test_data8_a_taken_name_gets_name_2_and_a_rerun_finds_both(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if "HD" in g.label and g.kind == "target")
    f = g.frames[0]
    there = os.path.join(g.folder, "Lights", g.names[f.path])
    synth.frame(there, "light", synth.datetime(2026, 11, 30, 4, 0), "HD 219134 b", 348.47, 57.23, exptime=0.75,
                seed=99)                                    # another exposure, same name, same size
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if "HD" in g.label and g.kind == "target")
    assert g.names[f.path].endswith(" (2).fit")
    assert any("different file already there" in n for n in plan.notes)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.failed and f.path in res.verified_sources
    again = ingest.scan(src, lib, ask_vsx=no_vsx)            # the next ingest finds it as already there, (2) and all
    g2 = next(g for g in again.groups if "HD" in g.label and g.kind == "target")
    assert g2.names[f.path] == g.names[f.path]
    res2 = ingest.run(again)
    assert res2.copied == 0 and not res2.failed


# ---- DATA-9: other top folders are named, not silently left out -----------------------------------------------------
def test_data9_other_top_folders_are_named(tmp_path):
    import catalogue
    lib = str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Comets", "C2026 A1", "29Nov26", "Lights", "L_0001.fit"), "light",
                synth.datetime(2026, 11, 30, 2, 0), "C/2026 A1", 10.0, 20.0)
    os.makedirs(os.path.join(lib, "$RECYCLE.BIN"))
    cat = catalogue.read(lib)
    assert ("Comets", catalogue.OTHER_TOP) in cat.unread
    assert not any(rel.startswith("$") or rel in ("Darks", "Bias") for rel, _w in cat.unread)


# ---- DATA-10: the site's clock near the date line; SITELONG 0 with SITELAT 0 is "not set" --------------------------
def test_data10a_a_utc_offset_overrides_the_longitude(monkeypatch):
    from datetime import date, datetime, timezone
    samoa = -171.8
    evening = datetime(2026, 6, 10, 7, 0, tzinfo=timezone.utc)     # 20:00 on 10 June in Samoa (UTC+13)
    assert ingest.night_of(evening, samoa) == date(2026, 6, 9)     # by the sun: a day early
    monkeypatch.setitem(ingest.SITE, "utc_offset", 13.0)
    assert ingest.night_of(evening, samoa) == date(2026, 6, 10)
    assert ingest.night_of(datetime(2026, 6, 10, 13, 0, tzinfo=timezone.utc), samoa) == date(2026, 6, 10)  # 02:00


@pytest.mark.parametrize("text,value", [("", None), ("13", 13.0), ("+5.75", 5.75), ("-9.5", -9.5), ("15", None),
                                        ("5.2", None), ("x", None), ("+14", 14.0), ("-12", -12.0)])
def test_data10a_the_offset_box(text, value):
    import settings
    assert settings.utc_offset(text) == value


def test_data10c_zero_longitude_with_zero_latitude_is_not_set():
    import fitsinfo
    assert fitsinfo.longitude({"SITELONG": 0.0, "SITELAT": 0.0}) is None
    assert fitsinfo.longitude({"SITELONG": 0.0, "SITELAT": 51.48}) == 0.0          # Greenwich is a real place
    assert fitsinfo.longitude({"SITELONG": -81.94, "SITELAT": 35.3}) == -81.94


# ---- DATA-11: the night-name setting holds outside Ingest too --------------------------------------------------------
def test_data11_iso_names_everywhere(monkeypatch, tmp_path):
    from datetime import date
    import catalogue
    import ledger
    monkeypatch.setitem(ingest.SITE, "night_style", "iso")
    assert ingest.night_name(date(2026, 11, 29)) == "2026-11-29"
    assert ingest.night_name(date(2026, 11, 29), "start") == "29Nov26"         # an explicit style still wins
    assert ledger.date_words("2026-12-01") == "2026-12-01"
    assert catalogue.parse_day(ingest.day_name(date(2026, 12, 1))) == date(2026, 12, 1)
    monkeypatch.setitem(ingest.SITE, "night_style", "both")
    assert ingest.day_name(date(2026, 12, 1)) == "1Dec26"                      # a date, not a night: one day


def test_data11_the_app_takes_the_style_from_settings(tmp_path, monkeypatch):
    import settings
    import data_app
    settings.save({"library": "", "night_style": "iso"})
    try:
        a = data_app.App(testing=True)
    except Exception:
        pytest.skip("no display")
    try:
        assert ingest.SITE["night_style"] == "iso"
    finally:
        a.destroy()


# ---- DATA-13: every failed file is shown, not only the first twelve ---------------------------------------------------
def test_data13_failed_files_window_lists_every_one():
    import data_app
    try:
        a = data_app.App(testing=True)
    except Exception:
        pytest.skip("no display")
    try:
        p = a.ingest_page
        p.result = ingest.Result(failed=[(f"/ssd/Light_{i:04d}.fit", "checksum") for i in range(20)])
        p.show_failed()
        title, lines = a.list_windows[-1]
        assert title == "Failed files" and len(lines) == 20
        src = open(data_app.__file__, encoding="utf-8").read()
        assert "more (all in {settings.log_path()})" not in src and "see {settings.log_path()})" not in src
    finally:
        a.destroy()


# ---- DATA-14: the Ingest history is written whole or not at all, and the right entry is marked ------------------------
def test_data14_note_deleted_marks_its_own_entry_and_keeps_every_line(tmp_path):
    import json
    import settings
    path = settings.ingest_log_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = [{"when": "2026-12-07 20:00:00", "source": "E:\\", "deleted_originals": 0},
            {"when": "2026-12-07 20:05:00", "source": "F:\\", "deleted_originals": 0}]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(rows[0]) + "\n" + "{not json\n" + json.dumps(rows[1]) + "\n")
    ingest.note_deleted(7, "2026-12-07 20:00:00", "E:\\")       # another window's newer ingest is F:
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    assert lines[1] == "{not json"
    assert json.loads(lines[0])["deleted_originals"] == 7 and json.loads(lines[2])["deleted_originals"] == 0
    assert not [n for n in os.listdir(os.path.dirname(path)) if n.startswith(".tmp_")]


# ---- X-10: a newer or damaged SHOBS-FLUX profile is not "no profile" -------------------------------------------------
def test_x10_newer_and_damaged_profiles_are_named():
    import qc
    import shobs_profile as sp
    h = {"INSTRUME": "ZWO ASI2600MC Air", "GAIN": 100, "OFFSET": 50, "XBINNING": 1}
    cam = sp.setup_key(h)["camera_id"]
    assert qc.flux_camera_profile(cam) == (None, "none")
    assert "has no camera profile" in qc.flux_linear_limit(h)[1]
    path = sp.profile_path("cameras", cam)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('{"format": "shobs-camera-profile", "format_version": 99}')
    assert qc.flux_camera_profile(cam)[1] == "newer"
    assert "newer SHOBS-FLUX" in qc.flux_linear_limit(h)[1]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("{half written")
    assert qc.flux_camera_profile(cam)[1] == "damaged"
    assert "damaged" in qc.flux_linear_limit(h)[1]


# ---- DATA-16 / X-7: the release zip carries what the self-test needs, and refuses a zip that would not work ----------
def test_data16_release_gate():
    import subprocess
    import sys as _sys
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _sys.path.insert(0, os.path.join(here, "tools"))
    try:
        import make_release_zip as mz
    finally:
        _sys.path.pop(0)
    names = [n for n in (mz.git_files(here) or []) if mz.wanted(n)]
    if not names:
        pytest.skip("not a git checkout")
    assert "tests/synth.py" in names and "shared_manifest.json" in names and "docs/manual/README.md" not in names
    assert mz.gate(here, names) == []
    gone = [n for n in names if n not in ("tests/synth.py", "shared_check.py")]
    problems = mz.gate(here, gone)
    assert any("tests/synth.py" in p for p in problems) and any("shared_check.py" in p for p in problems)
    assert mz.is_app_file("tests/test_x.py") and mz.is_app_file("shared_manifest.json")
    assert not mz.is_app_file("docs/manual/x.md")


# ---- Fable review R1 of the 1.1.0 build -------------------------------------------------------------------------------
def test_r1_1_a_touched_header_is_the_same_exposure_not_name_2(world):
    from astropy.io import fits
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    g = next(g for g in plan.groups if "HD" in g.label and g.kind == "target")
    f = g.frames[0]
    there = os.path.join(g.folder, "Lights", g.names[f.path])
    with fits.open(there, mode="update") as hd:           # a plate solver adds a card to the library copy
        hd[0].header["PLTSOLVD"] = True
    again = ingest.scan(src, lib, ask_vsx=no_vsx)
    g2 = next(g for g in again.groups if "HD" in g.label and g.kind == "target")
    assert g2.names[f.path] == g.names[f.path]             # not "(2)": the same exposure is never filed twice
    res2 = ingest.run(again)
    assert f.path not in res2.verified_sources and any(p == f.path for p, _w in res2.failed)


def test_r1_3_hidden_files_notes_masters_and_unticked_sets_do_not_stop_a_copy(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    d = os.path.join(lib, "Darks", "120 Sec")
    open(os.path.join(d, ".DS_Store"), "wb").close()
    open(os.path.join(d, "SHOBS-P masters", "master_bias.fits"), "wb").close()
    open(os.path.join(lib, "Darks", "notes.txt"), "w").close()
    assert ingest.library_changed(plan) == ""
    open(os.path.join(lib, "Bias", "my note.txt"), "w").close()
    b = next(g for g in plan.groups if g.kind == "bias")
    synth.frame(os.path.join(lib, "Bias", "Bias_hand_0009.fit"), "bias", synth.datetime(2026, 10, 7, 3, 0),
                exptime=0.0001, seed=71)
    assert "Bias" in ingest.library_changed(plan)
    b.on = False                                           # an unticked set is not copied: not asked
    b.frames = []
    assert ingest.library_changed(plan) == ""


def test_r1_4_the_site_clock_is_for_this_sites_frames_only(monkeypatch):
    from datetime import date, datetime, timezone
    monkeypatch.setitem(ingest.SITE, "utc_offset", 10.0)
    arizona = -110.88
    t = datetime(2026, 6, 10, 4, 0, tzinfo=timezone.utc)   # 21:00 on 9 June in Arizona
    assert ingest.night_of(t, arizona) == date(2026, 6, 9)
    monkeypatch.setitem(ingest.SITE, "utc_offset", 13.0)
    assert ingest._at_this_site(-171.8) and not ingest._at_this_site(arizona) and ingest._at_this_site(None)


def test_r1_5_another_camera_is_asked(world):
    src, lib = world
    d = os.path.join(lib, "Darks", "120 Sec")
    shutil.rmtree(d)
    for i in range(3):
        synth.frame(os.path.join(d, f"Dark_lib_{i:04d}.fit"), "dark", synth.datetime(2026, 10, 6, 15, 0),
                    exptime=120, seed=60 + i, shape=(40, 50), extra={"INSTRUME": "QHY600M"})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.setup_change and "QHY600M" in g.setup_change and not ingest.replaces_quietly(g)


def test_r1_10_note_deleted_keeps_an_unusual_line(tmp_path):
    import json
    import settings
    path = settings.ingest_log_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    odd = {"when": "w1", "source": "E:\\a\u2028b", "deleted_originals": 0}
    mine = {"when": "w2", "source": "F:\\", "deleted_originals": 0}
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(odd, ensure_ascii=False) + "\n" + json.dumps(mine) + "\n")
    ingest.note_deleted(3, "w2", "F:\\")
    got = ingest.read_ingest_log()
    assert got[0] == odd and got[1]["deleted_originals"] == 3


def test_r1_12_release_day_gate(monkeypatch):
    import sys as _sys
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _sys.path.insert(0, os.path.join(here, "tools"))
    try:
        import make_release_zip as mz
    finally:
        _sys.path.pop(0)
    out = mz.release_day(here)
    assert out == [] or "date-released" in out[0]


def test_r1_13_a_plan_without_its_library_snapshot_is_not_copied(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    plan.library_seen = {}
    res = ingest.run(plan)
    assert res.stale and res.copied == 0


def test_r2_1_a_name_fixed_light_touched_later_is_not_filed_twice(world, monkeypatch):
    from astropy.io import fits
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if "HD" in g.label and g.kind == "target")
    f = g.frames[0]
    f.new_obj, f.shot_as, f.kind = "HD 219134", "HD 219134 b", "light"   # as a name fix leaves it
    there = os.path.join(g.folder, "Lights", g.names[f.path])
    os.makedirs(os.path.dirname(there), exist_ok=True)
    shutil.copy(f.path, there)
    with fits.open(there, mode="update") as hd:
        hd[0].header["OBJECT"] = "HD 219134"
        hd[0].header["PLTSOLVD"] = True
    assert not ingest._taken_by_another(g, f, "Lights", g.names[f.path])


# ---- 1.1.0 reshoot nit: the State column never promises a replacement the question may not make --------------------
def _state(g):
    import types
    import data_app
    page = types.SimpleNamespace(is_on=lambda *_a: True, running=False, result=None)
    return data_app.IngestPage.state_words(page, g)


@pytest.mark.parametrize("gain,n,want", [(0, 3, "Asks before replacing"),       # other settings
                                         (100, 40, "Asks before replacing"),    # smaller than the library's set
                                         (100, 2, "Replaces the old set")])     # same setup, at least as many
def test_reshoot_state_says_when_a_set_is_asked_about(world, gain, n, want):
    src, lib = world
    _darks_at(lib, gain=gain, temp=-10, n=n)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.old_frames == n
    assert _state(g) == want
    assert (want == "Replaces the old set") == ingest.replaces_quietly(g)


def test_reshoot_question_names_only_what_differs(world):
    src, lib = world
    _darks_at(lib, gain=0, temp=-10)            # only the gain differs from the SSD's darks
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.setup_change == "gain 100 in the new set; gain 0 in the library's"
    _darks_at(lib, gain=0, temp=-20)            # gain and set-point both
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.setup_change == "gain 100, -10 °C in the new set; gain 0, -20 °C in the library's"


# ---- Fable review of the reshoot nits (RS-1 to RS-6) -------------------------------------------------------------
def _darks_with(lib, n=3, **extra):
    d = os.path.join(lib, "Darks", "120 Sec")
    shutil.rmtree(d, ignore_errors=True)
    for i in range(n):
        synth.frame(os.path.join(d, f"Dark_lib_{i:04d}.fit"), "dark", synth.datetime(2026, 10, 6, 15, 0),
                    exptime=120, seed=60 + i, extra=extra or None)


def _darks_group(src, lib):
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    return next(g for g in plan.groups if g.kind == "darks")


def test_rs1_binning_is_said_on_both_sides(world):
    src, lib = world
    _darks_with(lib, XBINNING=2, YBINNING=2)
    g = _darks_group(src, lib)
    assert g.setup_change == "bin 1 in the new set; bin 2 in the library's"


def test_rs6_temperature_only_and_within_the_note(world):
    src, lib = world
    _darks_at(lib, gain=100, temp=-20)
    assert _darks_group(src, lib).setup_change == "-10 °C in the new set; -20 °C in the library's"
    _darks_at(lib, gain=100, temp=-11)                # within DARK_TEMP_NOTE: the same setup
    assert _darks_group(src, lib).setup_change == ""


def test_rs6_frame_size_names_the_cameras(world):
    src, lib = world
    d = os.path.join(lib, "Darks", "120 Sec")
    shutil.rmtree(d)
    for i in range(3):
        synth.frame(os.path.join(d, f"Dark_lib_{i:04d}.fit"), "dark", synth.datetime(2026, 10, 6, 15, 0),
                    exptime=120, seed=60 + i, shape=(40, 50), extra={"INSTRUME": "QHY600M"})
    ch = _darks_group(src, lib).setup_change
    assert ch.endswith("QHY600M, 50×40 in the library's") and "gain" not in ch


def test_rs6_bias_state_says_when_it_asks(world):
    src, lib = world
    b = os.path.join(lib, "Bias")
    shutil.rmtree(b, ignore_errors=True)
    for i in range(40):                               # a bigger library set: the new one is smaller, so asked
        synth.frame(os.path.join(b, f"Bias_lib_{i:04d}.fit"), "bias", synth.datetime(2026, 10, 6, 15, 0),
                    exptime=0.0001, seed=200 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "bias")
    assert g.old_frames == 40 and _state(g) == "Asks before replacing" and not ingest.replaces_quietly(g)


def test_rs3_the_question_goes_by_the_count_the_table_showed(world):
    src, lib = world
    _darks_at(lib, gain=100, temp=-10, n=2)           # replaces quietly at scan time
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert _state(g) == "Replaces the old set" and ingest.replaces_quietly(g)
    for i in range(2, 40):                            # the library set grows after the scan …
        synth.frame(os.path.join(lib, "Darks", "120 Sec", f"Dark_lib_{i:04d}.fit"), "dark",
                    synth.datetime(2026, 10, 6, 15, 0), exptime=120, seed=60 + i)
    assert ingest.replaces_quietly(g)                 # … the table and the question still agree, and the copy
    res = ingest.run(plan, replace={x.label for x in plan.replacements()})   # stops on the changed library
    assert res.stale and res.copied == 0


def _toggle_says(rows, ticked=()):
    """QualityPage.toggle on rows that may not tick: what the status line says, and what got ticked."""
    import types
    import data_app
    QP = data_app.QualityPage
    said = []
    page = types.SimpleNamespace(groups={}, items={f"i{k}": r for k, r in enumerate(rows)}, ticked=set(ticked),
                                 PENDING=QP.PENDING, kept=QP.kept,
                                 app=types.SimpleNamespace(jobs=types.SimpleNamespace(busy=False),
                                                           set_status=said.append))
    page.runnable = lambda r: QP.runnable(page, r)
    page.tree = types.SimpleNamespace(set=lambda *_a: None)
    page.group_of = lambda _i: None
    page._sync_head = lambda: None
    page.app.refresh_gates = lambda: None
    QP.toggle(page, list(page.items))
    return said, page.ticked


CHECKED = {"folder": "a", "result": {"verdict": "ok"}}
NEWER = {"folder": "b", "result": {"problem": "its results file was written by a newer SHOBS-DATA"}}


def test_rs2_the_reason_comes_from_every_row():
    import data_app
    pend = {"folder": "c", "result": data_app.QualityPage.PENDING}
    assert "Checked already" in _toggle_says([CHECKED])[0][0]
    assert "Those nights are checked already" in _toggle_says([CHECKED, dict(CHECKED, folder="a2")])[0][0]
    assert "newer SHOBS-DATA" in _toggle_says([NEWER])[0][0]
    two_newer = _toggle_says([NEWER, dict(NEWER, folder="b2")])[0][0]
    assert two_newer.startswith("Their results files") and "Check again" not in two_newer
    mixed = _toggle_says([CHECKED, NEWER])[0][0]
    assert "Check again" in mixed and "newer SHOBS-DATA" in mixed
    assert "Still reading" in _toggle_says([CHECKED, pend])[0][0]
    for said, ticked in (_toggle_says([CHECKED]), _toggle_says([NEWER])):
        assert not ticked


def test_rs6_a_ticked_night_checked_since_can_still_be_unticked():
    said, ticked = _toggle_says([CHECKED], ticked={"a"})
    assert not said and "a" not in ticked
