"""SHOBS-DATA M2 ("fix", John 30 Nov 2026): lights filed by pointing with OBJECT fixed in the library copy, flats by
focus, the dark check, frames cut short on the source and pre-calibrated frames."""
import os
from datetime import datetime, timedelta

import pytest
from astropy.io import fits

import fitsinfo
import ingest
from tests import synth

no_vsx = lambda _name: False
T0 = datetime(2026, 11, 30, 1, 0, 0)
HD = (348.47, 57.23)
TOI = (21.07, 74.12)


@pytest.fixture
def world(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    return src, lib


def autorun(src, n=3, obj="HD 219134 b", where=TOI, start=T0 + timedelta(minutes=10), exptime=0.75):
    """ASIAIR Autorun: lights of a new target still named for the last one."""
    out = []
    for i in range(n):
        out.append(synth.frame(os.path.join(src, "Autorun", "Light", obj, f"Light_{obj}_late_{i:04d}.fit"), "light",
                               start + timedelta(seconds=60 * i), obj, where[0], where[1], exptime=exptime,
                               seed=200 + i))
    return out


def group(plan, label):
    return next(g for g in plan.groups if g.kind == "target" and g.label == label)


# ---- the header fix --------------------------------------------------------------------------------------------------
def test_set_object_keeps_pixels_and_origobj(tmp_path):
    p = synth.frame(str(tmp_path / "a.fit"), "light", T0, "HD 219134 b", *HD)
    data = open(p, "rb").read()
    out = fitsinfo.set_object(data, "TOI-2046 b", "HD 219134 b")
    h, hlen = fitsinfo.parse_header_bytes(out)
    _h0, hlen0 = fitsinfo.parse_header_bytes(data)
    assert h["OBJECT"] == "TOI-2046 b" and h["ORIGOBJ"] == "HD 219134 b"
    assert out[hlen:] == data[hlen0:]
    assert len(out) % 2880 == 0
    assert ingest.verify_fits(out) == ""
    again = fitsinfo.set_object(out, "Other", "TOI-2046 b")          # an ORIGOBJ there keeps the first name
    assert fitsinfo.parse_header_bytes(again)[0]["ORIGOBJ"] == "HD 219134 b"
    with fits.open(p) as a:
        import io
        with fits.open(io.BytesIO(out)) as b:
            assert (a[0].data == b[0].data).all()


def test_set_object_full_header_block_grows_by_one(tmp_path):
    p = str(tmp_path / "full.fit")
    h = fits.Header()
    h["IMAGETYP"] = "Light"
    h["OBJECT"] = "X"
    i = 0
    while len(fits.PrimaryHDU(None, h).header) < 35:   # 35 cards + END = one full 2880-byte block
        h[f"PAD{i}"] = i
        i += 1
    fits.PrimaryHDU(None, h).writeto(p)
    data = open(p, "rb").read()
    assert len(data) == 2880
    out = fitsinfo.set_object(data, "Y", "X")
    hh, hlen = fitsinfo.parse_header_bytes(out)
    assert hh["OBJECT"] == "Y" and hh["ORIGOBJ"] == "X" and hlen == 5760


def test_card_quotes():
    card = fitsinfo._card("OBJECT", "O'Brien's star")
    assert len(card) == 80
    assert fitsinfo._value(card.decode()[10:]) == "O'Brien's star"


# ---- lights filed by pointing ----------------------------------------------------------------------------------------
def test_autorun_lights_filed_with_the_target_they_point_at(world):
    src, lib = world
    late = autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len(plan.fixes) == 1
    fx = plan.fixes[0]
    assert fx.shot_as == "HD 219134 b" and fx.filed_as == "TOI-2046 b" and fx.new_obj == "TOI-2046 b" and fx.on
    assert fx.to_deg is not None and fx.to_deg < 0.25 and fx.off_deg > 10
    toi = group(plan, "TOI-2046 b")
    hd = group(plan, "HD 219134 b")
    assert {f.path for f in toi.frames} >= set(late)
    assert not {f.path for f in hd.frames} & set(late)
    assert any("3 names fixed" == c[0] for c in toi.all_checks())
    assert any("Name fixes" in n for n in plan.notes)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.failed
    copy = os.path.join(toi.folder, "Lights", os.path.basename(late[0]))
    h = fitsinfo.read_header(copy)
    assert h["OBJECT"] == "TOI-2046 b" and h["ORIGOBJ"] == "HD 219134 b"
    assert fitsinfo.read_header(late[0])["OBJECT"] == "HD 219134 b"        # the original is never changed
    log = open(os.path.join(toi.folder, "ingest_log.txt"), encoding="utf-8").read()
    assert "OBJECT was 'HD 219134 b'" in log
    entry = ingest.read_ingest_log()[-1]
    assert entry["name_fixes"][0]["filed_as"] == "TOI-2046 b"
    # the fixed copies are proven, so their originals may go (sizes: a fixed copy is not the original's size)
    assert set(late) <= set(res.verified_sources)
    n, kept = ingest.delete_originals(late, res.dests, sizes=res.sizes)
    assert n == 3 and not kept


def test_fixed_copy_is_already_there_on_a_second_ingest(world):
    src, lib = world
    autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    ingest.run(plan, replace={g.label for g in plan.replacements()})
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    res2 = ingest.run(plan2, replace=set())
    assert not res2.failed
    assert res2.already >= 3


def test_untick_keeps_the_name(world):
    src, lib = world
    late = autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names={late[0]})
    assert len(plan.fixes) == 1 and not plan.fixes[0].on
    assert set(late) <= {f.path for f in group(plan, "HD 219134 b").frames}
    assert all(not f.new_obj for f in group(plan, "HD 219134 b").frames)


def test_pointing_at_nothing_known_stays_under_its_name_with_a_warning(world):
    """A carried name at a place with no known target: not moved (a mosaic or second field looks the same), a ⚠."""
    src, lib = world
    late = autorun(src, where=(83.63, 22.01))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    hd = group(plan, "HD 219134 b")
    assert set(late) <= {f.path for f in hd.frames}
    assert any(c[0] == "⚠ lights at another place" for c in hd.checks)


def test_whole_night_misnamed_uses_the_library_position(tmp_path):
    """No majority on the night to go by: the library's target of that name says where the name points."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    late = autorun(src, n=4, obj="HD 219134 b", where=TOI)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len(plan.fixes) == 1
    assert plan.fixes[0].filed_as == "TOI-2046b" and plan.fixes[0].new_obj == "TOI-2046b"
    row = next(g for g in plan.groups if g.kind == "target")
    assert row.existing is not None and row.existing.name == "TOI-2046b"
    assert {f.path for f in row.frames} == set(late)


def test_small_dither_is_not_a_fix(world):
    src, lib = world
    autorun(src, where=(HD[0] + 0.2, HD[1] + 0.1))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


# ---- flats by focus --------------------------------------------------------------------------------------------------
def test_flats_split_by_focus(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    for i in range(3):
        synth.frame(os.path.join(src, "L", f"hd_{i}.fit"), "light", T0 + timedelta(minutes=i), "HD 219134 b", *HD,
                    exptime=0.75, extra={"FOCUSPOS": 3125 + i * 5}, seed=i)
        synth.frame(os.path.join(src, "L", f"toi_{i}.fit"), "light", T0 - timedelta(hours=2, minutes=-i),
                    "TOI-2046 b", *TOI, exptime=60, extra={"FOCUSPOS": 3000 + i * 5}, seed=10 + i)
    for i in range(2):
        synth.frame(os.path.join(src, "F", f"flat_def_{i}.fit"), "flat", T0 + timedelta(hours=4, seconds=i),
                    exptime=0.001, extra={"FOCUSPOS": 3130}, seed=20 + i)
        synth.frame(os.path.join(src, "F", f"flat_foc_{i}.fit"), "flat", T0 + timedelta(hours=4, seconds=10 + i),
                    exptime=0.001, extra={"FOCUSPOS": 2995}, seed=30 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, flat_focus=100)
    hd, toi = group(plan, "HD 219134 b"), group(plan, "TOI-2046 b")
    assert sorted(os.path.basename(f.path) for f in hd.flats) == ["flat_def_0.fit", "flat_def_1.fit"]
    assert sorted(os.path.basename(f.path) for f in toi.flats) == ["flat_foc_0.fit", "flat_foc_1.fit"]
    assert any("focus 3,130" in n and "focus 2,995" in n and "within 100 steps" in n for n in plan.notes)


def test_flats_at_another_focus_are_flagged(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(src, "L", "hd.fit"), "light", T0, "HD 219134 b", *HD, exptime=0.75,
                extra={"FOCUSPOS": 3125})
    synth.frame(os.path.join(src, "F", "flat.fit"), "flat", T0 + timedelta(hours=4), exptime=0.001,
                extra={"FOCUSPOS": 2900})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, flat_focus=100)
    hd = group(plan, "HD 219134 b")
    assert len(hd.flats) == 1 and "another focus" in hd.note and hd.note.startswith("⚠")


def test_dawn_flats_at_another_focus_are_held_back_and_said(tmp_path):
    """Real case (MP UMa / AA LMi, 15 Nov 2026): dawn flats at focus 6,303 (the defocused HD 219134 setting) and the
    next night's in-focus lights at 6,181: not joined, kept in Unsorted, and both rows say why."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(src, "F", "flat.fit"), "flat", datetime(2026, 11, 15, 12, 40), exptime=0.0167,
                rotator=211, extra={"FOCUSPOS": 6303})
    synth.frame(os.path.join(src, "L", "mp.fit"), "light", datetime(2026, 11, 16, 9, 38), "MP UMa", 166.0, 60.0,
                exptime=120, rotator=30, extra={"FOCUSPOS": 6181})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, flat_focus=100)
    mp = group(plan, "MP UMa")
    loose = next(g for g in plan.groups if g.kind == "flats")
    assert not mp.flats
    assert [c[0] for c in mp.checks][0] == "flats at another focus"
    assert "no flats" not in [c[0] for c in mp.checks]
    assert "6,303" in loose.note and "6,181" in loose.note and "MP UMa" in loose.note, loose.note
    # within ±100 steps the same dawn flats join as in M1
    synth.frame(os.path.join(src, "F", "flat.fit"), "flat", datetime(2026, 11, 15, 12, 40), exptime=0.0167,
                rotator=211, extra={"FOCUSPOS": 6250})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, flat_focus=100)
    assert len(group(plan, "MP UMa").flats) == 1


def test_no_flats_is_a_plain_note(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD, exptime=120)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [c[0] for c in group(plan, "HD 219134 b").all_checks()] == ["no flats", "✔ 120 s darks"]


# ---- the dark check --------------------------------------------------------------------------------------------------
def test_dark_check(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)                                 # Darks\120 Sec and Bias: gain 100, -10 °C
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD, exptime=120)
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=0.75)
    synth.frame(os.path.join(src, "c.fit"), "light", T0, "WASP-12 b", 97.64, 29.67, exptime=120, gain=0)
    synth.frame(os.path.join(src, "d.fit"), "light", T0, "Qatar-1 b", 303.38, 65.16, exptime=120, temp=-5)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    short = {g.label: [c[0] for c in g.all_checks()] for g in plan.groups if g.kind == "target"}
    short = {k: [x for x in v if x != "no flats"] for k, v in short.items()}
    assert short["HD 219134 b"] == ["✔ 120 s darks"]
    assert short["TOI-2046 b"] == ["✔ bias + 120 s darks"]       # SHOBS-P scales: no ⚠ every short-exposure night
    assert short["WASP-12 b"] == ["⚠ no darks to calibrate"]
    assert short["Qatar-1 b"] == ["darks 5 °C off"]
    assert any("no darks at gain 0" in c[1] for c in group(plan, "WASP-12 b").all_checks())


def test_dark_check_needs_bias_to_scale(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    os.remove(os.path.join(lib, "Bias", "Bias_old_0001.fit"))
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=180)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = group(plan, "TOI-2046 b")
    assert [c[0] for c in g.all_checks()] == ["no flats", "⚠ no darks to calibrate"] and "no bias" in g.all_checks()[1][1]


def test_dark_check_no_darks_at_all(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=180)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert "no darks in the library" in group(plan, "TOI-2046 b").all_checks()[1][1]


def test_dark_check_uses_the_new_set(world):
    src, lib = world                                    # the SSD has 120 s darks; its lights are 0.75 s and 60 s
    synth.frame(os.path.join(src, "x.fit"), "light", T0, "Qatar-1 b", 303.38, 65.16, exptime=120)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert any("with the new 120 s darks" in c[1] for c in group(plan, "Qatar-1 b").all_checks())


# ---- bad source files ------------------------------------------------------------------------------------------------
def test_cut_short_on_the_source_stays_there(world):
    src, lib = world
    bad = os.path.join(src, "Autorun", "Light", "TOI-2046 b", "Light_TOI-2046 b_60s_0002.fit")
    data = open(bad, "rb").read()
    open(bad, "wb").write(data[:-3000])
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [p for p, _w in plan.cut_short] == [bad]
    assert not any(f.path == bad for g in plan.groups for f in g.frames + g.flats)
    assert any(n.startswith("⚠ 1 file is cut short on the source") for n in plan.notes)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert bad not in res.verified_sources
    assert any(bad in x for x in ingest.read_ingest_log()[-1]["left_on_source"])


def test_header_cut_short_too(world):
    src, lib = world
    bad = os.path.join(src, "Autorun", "Light", "TOI-2046 b", "Light_TOI-2046 b_60s_0003.fit")
    data = open(bad, "rb").read()
    open(bad, "wb").write(data[:400])
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [p for p, _w in plan.cut_short] == [bad]


def test_precalibrated_frames_go_to_unsorted(world):
    src, lib = world
    pc = synth.frame(os.path.join(src, "Processed", "cal_0001.fit"), "light", T0, "HD 219134 b", *HD,
                     exptime=0.75, extra={"CALSTAT": "BDF"})
    hist = synth.frame(os.path.join(src, "Processed", "cal_0002.fit"), "light", T0, "HD 219134 b", *HD,
                       exptime=0.75, extra={"HISTORY": "Calibrated with master dark"})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = next(x for x in plan.groups if x.kind == "precal")
    assert {f.path for f in g.frames} == {pc, hist}
    assert g.folder == os.path.join(lib, "Unsorted", "29Nov26", "Pre-calibrated")
    assert not any(f.path in (pc, hist) for x in plan.groups if x.kind == "target" for f in x.frames)
    res = ingest.run(plan, replace={x.label for x in plan.replacements()})
    assert not res.failed
    assert os.path.exists(os.path.join(g.folder, "cal_0001.fit"))


def test_dot_75_sec_folder_is_the_0_75_s_darks(tmp_path):
    """John's W:\\Darks\\.75 Sec: read as 0.75 s (new 0.75 s darks go there, not to a second '0.75 Sec')."""
    assert ingest._exp_of_folder(".75 Sec") == 0.75 and ingest._exp_of_folder("0.75 sec") == 0.75
    assert ingest._exp_of_folder("120 Sec") == 120 and ingest._exp_of_folder("5. s") == 5
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Darks", ".75 Sec", "Dark_old.fit"), "dark", T0, exptime=0.75)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD, exptime=0.75)
    synth.frame(os.path.join(src, "d.fit"), "dark", T0, exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    dk = next(g for g in plan.groups if g.kind == "darks")
    assert dk.folder == os.path.join(lib, "Darks", ".75 Sec")


# ---- review findings (Fable, 30 Nov 2026) ----------------------------------------------------------------------------
def _lights(src, name, where, n, start, seed=500, exptime=60, sub=None, extra=None):
    return [synth.frame(os.path.join(src, sub or name, f"{name}_{seed + i}.fit"), "light",
                        start + timedelta(minutes=i), name, where[0], where[1], exptime=exptime, seed=seed + i,
                        extra=extra) for i in range(n)]


def test_review_m1_comet_with_old_library_position_stays_put(tmp_path):
    """A comet's library folder points where it was last month: tonight's correctly named lights stay under it."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Discovery", "C2025 A6", "20Oct26", "Lights", "old.fit"), "light",
                datetime(2026, 10, 21, 3), "C2025 A6", 200.0, 30.0)
    tonight = _lights(src, "C2025 A6", (205.0, 31.0), 8, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    g = group(plan, "C2025 A6")
    assert {f.path for f in g.frames} == set(tonight) and "C2025 A6" in g.folder


def test_review_m1_wrong_first_light_in_library_folder_does_not_move_a_good_night(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    # the folder's first light is someone else's with RA in hours: its stored position is far off
    synth.frame(os.path.join(lib, "Exoplanet", "TOI-2046b", "15Nov26 MOBS", "Lights", "a.fit"), "light",
                datetime(2026, 11, 16, 3), "TOI-2046b", 1.4, 74.12)
    tonight = _lights(src, "TOI-2046 b", TOI, 8, T0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    assert {f.path for f in group(plan, "TOI-2046 b").frames} == set(tonight)


def test_review_s1_misnamed_majority_moves_not_the_real_minority(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    real = _lights(src, "StdStar", (100.0, 20.0), 3, T0, seed=10)
    wrong = _lights(src, "StdStar", (150.0, 40.0), 8, T0 + timedelta(hours=1), seed=20, sub="StdStar2")
    _lights(src, "WASP-99", (150.0, 40.0), 5, T0 + timedelta(hours=2), seed=40)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "StdStar").frames} == set(real)
    assert set(wrong) <= {f.path for f in group(plan, "WASP-99").frames}
    assert len(plan.fixes) == 1 and plan.fixes[0].filed_as == "WASP-99"


def test_review_s3_lights_without_object_are_not_a_target_to_rename_to(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "StdStar", (100.0, 20.0), 6, T0, seed=10)
    moved = _lights(src, "StdStar", (150.0, 40.0), 3, T0 + timedelta(minutes=10), seed=20, sub="x")
    for i in range(3):                                   # lights with no OBJECT at the same place
        synth.frame(os.path.join(src, "noname", f"n{i}.fit"), "light", T0 + timedelta(minutes=20 + i), "",
                    150.0, 40.0, seed=60 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    assert set(moved) <= {f.path for f in group(plan, "StdStar").frames}


def test_review_s4_one_radius_for_fix_and_library_folder(tmp_path):
    """A group 0.27° from a library target: the fix and the folder agree (both the library target)."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    _lights(src, "HD 219134 b", HD, 6, T0, seed=10, exptime=0.75)
    _lights(src, "HD 219134 b", (TOI[0], TOI[1] + 0.27), 3, T0 + timedelta(hours=1), seed=20, sub="x",
            exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    fx = plan.fixes[0]
    assert fx.filed_as == "TOI-2046b" and fx.new_obj == "TOI-2046b"
    row = group(plan, "TOI-2046b")
    assert row.existing is not None and row.existing.name == "TOI-2046b"


def test_review_s5_origobj_is_the_frames_own_spelling(world):
    src, lib = world
    late = autorun(src, obj="HD219134b")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    toi = group(plan, "TOI-2046 b")
    ingest.run(plan, replace={g.label for g in plan.replacements()})
    h = fitsinfo.read_header(os.path.join(toi.folder, "Lights", os.path.basename(late[0])))
    assert h["ORIGOBJ"] == "HD219134b"


def test_review_s6_next_day_flats_in_two_focus_sets_each_find_their_lights(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    _lights(src, "HD 219134 b", HD, 3, T0, seed=10, exptime=0.75, extra={"FOCUSPOS": 12000})
    _lights(src, "TOI-2046 b", TOI, 3, T0 + timedelta(hours=1), seed=20, extra={"FOCUSPOS": 10000})
    day = datetime(2026, 11, 30, 19, 0)                  # next afternoon local: the night of 30 Nov, no lights
    for i in range(3):
        synth.frame(os.path.join(src, "F", f"d{i}.fit"), "flat", day + timedelta(seconds=i), exptime=0.01,
                    extra={"FOCUSPOS": 12010}, seed=70 + i)
        synth.frame(os.path.join(src, "F", f"f{i}.fit"), "flat", day + timedelta(seconds=10 + i), exptime=0.01,
                    extra={"FOCUSPOS": 10005}, seed=80 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert sorted(os.path.basename(f.path) for f in group(plan, "HD 219134 b").flats) == ["d0.fit", "d1.fit", "d2.fit"]
    assert sorted(os.path.basename(f.path) for f in group(plan, "TOI-2046 b").flats) == ["f0.fit", "f1.fit", "f2.fit"]
    assert not any(g.kind == "flats" for g in plan.groups)
    note = next(n for n in plan.notes if n.startswith("Flats of"))
    assert "3 flats at focus 10,005 and 3 flats at focus 12,010" in note


def test_review_s7_cut_short_only_source_is_logged(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    p = synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD)
    data = open(p, "rb").read()
    open(p, "wb").write(data[:-3000])
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not plan.groups and plan.cut_short
    ingest.log_scan_only(plan)
    assert p in ingest.read_ingest_log()[-1]["left_on_source"][0]


def test_review_s8_dark_check_redone_when_the_new_set_is_kept_out(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Darks", "60 Sec", "old.fit"), "dark", T0, exptime=60, gain=300)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=60, gain=100)
    synth.frame(os.path.join(src, "d.fit"), "dark", T0, exptime=60, gain=100)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = group(plan, "TOI-2046 b")
    assert [c[0] for c in g.dark_checks] == ["✔ 60 s darks"]
    ingest.run(plan, replace=set())                      # "Keep the old sets": the new 60 s set is not copied
    assert [c[0] for c in g.dark_checks] == ["⚠ no darks to calibrate"]
    log = open(os.path.join(g.folder, "ingest_log.txt"), encoding="utf-8").read()
    assert "Nothing to calibrate" in log


def test_review_s8_mixed_gain_set_judged_by_its_matching_frames(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=60, gain=100)
    synth.frame(os.path.join(src, "d0.fit"), "dark", T0, exptime=60, gain=300, seed=1)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [c[0] for c in group(plan, "TOI-2046 b").dark_checks] == ["⚠ no darks to calibrate"]
    synth.frame(os.path.join(src, "d1.fit"), "dark", T0, exptime=60, gain=100, seed=2)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [c[0] for c in group(plan, "TOI-2046 b").dark_checks] == ["✔ 60 s darks"]


def test_review_s9_history_that_is_not_calibration_stays_raw():
    for line in ("Uncalibrated frame from ASIAIR", "Astrometric calibration by ASTAP", "not calibrated",
                 "Photometric calibration (zero point) 21.3", "WCS added by plate solving"):
        assert fitsinfo.precalibrated({"HISTORY": line + "\n"}) == "", line
    for line in ("ImageCalibration: dark subtracted", "Flat fielded with master flat", "Calibrated with master dark"):
        assert fitsinfo.precalibrated({"HISTORY": line + "\n"}), line
    assert fitsinfo.precalibrated({"IMAGETYP": "Master Dark"})
    assert fitsinfo.precalibrated({"IMAGETYP": "Light Frame"}) == ""


def test_review_s10_checksum_frames_keep_their_object_and_stay_byte_identical(world):
    src, lib = world
    late = autorun(src)
    for p in late:                                       # another program wrote CHECKSUM/DATASUM
        with fits.open(p, mode="update") as h:
            h[0].add_checksum()
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    toi = group(plan, "TOI-2046 b")
    assert set(late) <= {f.path for f in toi.frames}
    assert all(not f.new_obj for f in toi.frames if f.path in late)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    copy = os.path.join(toi.folder, "Lights", os.path.basename(late[0]))
    assert open(copy, "rb").read() == open(late[0], "rb").read() and not res.failed


def test_review_s10_fixed_header_changes_only_object_and_origobj(world):
    src, lib = world
    late = autorun(src)
    out, _sum = ingest.fixed_bytes(late[0], "TOI-2046 b", "HD 219134 b")
    a = [c for c in fitsinfo.header_cards(open(late[0], "rb").read()) if not c.startswith("OBJECT")]
    b = [c for c in fitsinfo.header_cards(out) if not c.startswith(("OBJECT", "ORIGOBJ"))]
    assert a == b


def test_review_n1_pointing_rows_keep_their_sign(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "", 100.0, 20.0)
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "", 100.0, -20.0)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len([g for g in plan.groups if g.kind == "target"]) == 2


def test_review_n2_card_edges():
    card = fitsinfo._card("OBJECT", "'" * 40)
    assert len(card) == 80 and fitsinfo._value(card.decode()[10:]) == "'" * 33
    assert fitsinfo._card("OBJECT", "Ångström").decode().startswith("OBJECT  = '?ngstr")


def test_review_n2_continue_cards_go_with_the_old_name(tmp_path):
    p = str(tmp_path / "long.fit")
    h = fits.Header()
    h["IMAGETYP"] = "Light"
    h["OBJECT"] = "L" * 100                             # astropy writes CONTINUE cards
    fits.PrimaryHDU(None, h).writeto(p)
    out = fitsinfo.set_object(open(p, "rb").read(), "Short", "L" * 100)
    import io
    with fits.open(io.BytesIO(out)) as hd:
        assert hd[0].header["OBJECT"] == "Short"


def test_review_n9_old_copy_under_the_wrong_name_is_flagged(world):
    src, lib = world
    late = autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(late))   # as 0.1.0 would: by name
    ingest.run(plan, replace={g.label for g in plan.replacements()})
    plan2 = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert any(n.startswith("⚠ 3 lights now filed by their pointing are already in") for n in plan2.notes)


def test_review_n10_lights_without_exptime_say_so(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    p = synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD)
    with fits.open(p, mode="update") as h:
        del h[0].header["EXPTIME"]
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [c[0] for c in group(plan, "HD 219134 b").dark_checks] == ["darks not checked"]


def test_review_ra_wrap_and_pole_are_one_place(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    for i, ra in enumerate((359.95, 0.05, 359.9, 0.1, 359.97)):
        synth.frame(os.path.join(src, f"w{i}.fit"), "light", T0 + timedelta(minutes=i), "Wrap", ra, 10.0, seed=i)
    for i, ra in enumerate((0, 90, 180, 270)):
        synth.frame(os.path.join(src, f"p{i}.fit"), "light", T0 + timedelta(minutes=i), "Polaris", ra, 89.9,
                    seed=20 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_review_grown_copy_without_sizes_is_kept(world):
    """Fail-safe: a fixed copy is bigger than its original; without the proven sizes the original is kept."""
    src, lib = world
    p = os.path.join(src, "Autorun", "Light", "HD 219134 b", "Light_HD 219134 b_0.75s_0000.fit")
    grown = str(world[1]) + "/grown.fit"
    open(grown, "wb").write(open(p, "rb").read() + b" " * 2880)
    n, kept = ingest.delete_originals([p], {p: [grown]})
    assert n == 0 and kept and os.path.exists(p)


# ---- recheck findings (Fable check 2, 30 Nov 2026) -------------------------------------------------------------------
@pytest.mark.parametrize("lib_name", ["C2025 A6", "AAA first"])
def test_check2_m1_stale_library_and_misnamed_group_do_not_swap_rows(tmp_path, lib_name):
    """Comet folder at last month's place, and tonight's Autorun group of it still named StdStar: the comet's own
    lights stay with the comet, only the mis-named group moves (folder read order both ways)."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    if lib_name == "AAA first":
        synth.frame(os.path.join(lib, "Discovery", "AAA", "1Nov26", "Lights", "a.fit"), "light",
                    datetime(2026, 11, 2, 3), "AAA", 10.0, 10.0)
    synth.frame(os.path.join(lib, "Discovery", "C2025 A6", "20Oct26", "Lights", "old.fit"), "light",
                datetime(2026, 10, 21, 3), "C2025 A6", 200.0, 30.0)
    std = _lights(src, "StdStar", (100.0, 20.0), 8, T0, seed=10)
    wrong = _lights(src, "StdStar", (205.0, 27.0), 3, T0 + timedelta(hours=1), seed=30, sub="x")
    comet = _lights(src, "C2025 A6", (205.0, 27.0), 8, T0 + timedelta(hours=1, minutes=5), seed=50)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "StdStar").frames} == set(std)
    assert {f.path for f in group(plan, "C2025 A6").frames} == set(comet) | set(wrong)
    assert all(f.new_obj == "" for f in group(plan, "C2025 A6").frames if f.path in comet)


def test_check2_m1_wrong_first_light_folder_and_misnamed_group(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Exoplanet", "WASP-99", "1Nov26", "Lights", "a.fit"), "light",
                datetime(2026, 11, 2, 3), "WASP-99", 10.0, 40.0)      # RA in hours: 150° stored as 10
    std = _lights(src, "StdStar", (100.0, 20.0), 8, T0, seed=10)
    wrong = _lights(src, "StdStar", (150.0, 40.0), 3, T0 + timedelta(hours=1), seed=30, sub="x")
    good = _lights(src, "WASP-99", (150.0, 40.0), 8, T0 + timedelta(hours=1, minutes=5), seed=50)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "StdStar").frames} == set(std)
    assert {f.path for f in group(plan, "WASP-99").frames} == set(good) | set(wrong)


def test_check2_s1_folder_first_light_with_another_name_does_not_poison(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    # TOI-2046b's folder: its first light (sorted first) was a mis-named frame filed by hand: OBJECT 'HD 219134 b'
    synth.frame(os.path.join(lib, "Exoplanet", "TOI-2046b", "01Oct26", "Lights", "a.fit"), "light",
                datetime(2026, 10, 2, 3), "HD 219134 b", *TOI)
    import shutil
    shutil.rmtree(os.path.join(lib, "Exoplanet", "TOI-2046b", "14-15Oct26"))
    _lights(src, "StdStar", (100.0, 20.0), 6, T0, seed=10)
    moved = _lights(src, "StdStar", TOI, 3, T0 + timedelta(hours=1), seed=30, sub="x")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    fx = plan.fixes[0]
    assert fx.filed_as == "TOI-2046b" and fx.new_obj == "TOI-2046b"
    hd = _lights(src, "HD 219134 b", HD, 4, T0 + timedelta(hours=2), seed=60, exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "HD 219134 b").frames} == set(hd)
    assert set(moved) <= {f.path for f in group(plan, "TOI-2046b").frames}


def test_check2_s2_a_name_carried_across_sessions_needs_the_library(tmp_path):
    """Night 2 starts under the name night 1 ended with. Without the library to say where that name is, nothing
    can tell a carried name from a real target (a comet moves), so it is left as named."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "HD 219134 b", HD, 4, T0, seed=10, exptime=0.75)
    later = T0 + timedelta(days=1)
    _lights(src, "HD 219134 b", TOI, 3, later, seed=30, sub="x", exptime=0.75)
    toi = _lights(src, "TOI-2046 b", TOI, 6, later + timedelta(minutes=5), seed=50)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    assert all(not f.new_obj for g in plan.groups for f in g.frames if f.path in toi)


def test_check2_s2_two_names_one_place_with_no_evidence_are_left(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "Alpha", (150.0, 40.0), 3, T0, seed=10)
    _lights(src, "Beta", (150.0, 40.0), 6, T0 + timedelta(minutes=5), seed=30)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_check2_s3_no_dark_recheck_after_a_cancel(tmp_path):
    import threading
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=60)
    synth.frame(os.path.join(src, "d.fit"), "dark", T0, exptime=60)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = group(plan, "TOI-2046 b")
    cancel = threading.Event()
    cancel.set()
    res = ingest.run(plan, cancel=cancel)
    assert res.cancelled and [c[0] for c in g.dark_checks] == ["✔ 60 s darks"]


def test_check2_s4_wide_mosaic_is_one_place(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    for i in range(6):
        synth.frame(os.path.join(src, f"m{i}.fit"), "light", T0 + timedelta(minutes=i), "M31 mosaic",
                    10.0 + 0.4 * i, 41.0, seed=i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_check2_n1_old_copy_must_be_the_same_frame(world):
    src, lib = world
    late = autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = group(plan, "HD 219134 b")
    os.makedirs(os.path.join(hd.folder, "Lights"), exist_ok=True)
    with open(os.path.join(hd.folder, "Lights", os.path.basename(late[0])), "wb") as fh:
        fh.write(b"something else entirely")             # same name, different file: not flagged
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert not any("already in" in n for n in plan.notes)


def test_check2_n2_dawn_flats_in_small_focus_steps_each_find_their_lights(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    _lights(src, "TOI-2046 b", TOI, 3, T0, seed=10, extra={"FOCUSPOS": 10000})
    day = datetime(2026, 11, 30, 19, 0)
    for i, foc in enumerate((10000, 10090, 10180, 10270)):
        synth.frame(os.path.join(src, "F", f"f{i}.fit"), "flat", day + timedelta(seconds=i), exptime=0.01,
                    extra={"FOCUSPOS": foc}, seed=70 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, flat_focus=100)
    assert sorted(os.path.basename(f.path) for f in group(plan, "TOI-2046 b").flats) == ["f0.fit", "f1.fit"]
    loose = next(g for g in plan.groups if g.kind == "flats")
    assert sorted(os.path.basename(f.path) for f in loose.frames) == ["f2.fit", "f3.fit"]
    assert "2 flats at focus" in loose.note


def test_check2_n3_history_recall():
    assert fitsinfo.precalibrated({"HISTORY": "Dark subtracted, flat fielded; WCS solved\n"})
    assert fitsinfo.precalibrated({"HISTORY": "Dark corrected with master_dark.fits\n"})
    assert fitsinfo.precalibrated({"HISTORY": "Bias corrected with bias.fits\n"})
    assert fitsinfo.precalibrated({"HISTORY": "Astrometrically calibrated (WCS)\n"}) == ""


def test_check2_n4_cut_short_only_scan_logged_once(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    p = synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD)
    data = open(p, "rb").read()
    open(p, "wb").write(data[:-3000])
    before = len(ingest.read_ingest_log())
    for _ in range(3):
        ingest.log_scan_only(ingest.scan(src, lib, ask_vsx=no_vsx))
    assert len(ingest.read_ingest_log()) == before + 1


def test_check2_n6_long_names_are_not_rewritten(world):
    src, lib = world
    long = "HD 219134 b " + "x" * 70
    _lights(src, long, (100.0, 20.0), 5, T0 + timedelta(minutes=4), seed=90, exptime=0.75, sub="home")
    late = autorun(src, obj=long, start=T0 + timedelta(minutes=12))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    toi = group(plan, "TOI-2046 b")
    moved = [f for f in toi.frames if f.path in late]
    assert moved and all(f.new_obj == "" for f in moved)
    assert any("cannot hold whole" in c[1] for c in toi.checks)


# ---- check 3 (Fable, 30 Nov 2026): the Autorun fingerprint in time --------------------------------------------------
COMET_OLD, COMET = (200.0, 30.0), (205.0, 27.0)


def _comet_lib(lib, with_std=False):
    synth.frame(os.path.join(lib, "Discovery", "C2025 A6", "20Oct26", "Lights", "old.fit"), "light",
                datetime(2026, 10, 21, 3), "C2025 A6", *COMET_OLD)
    if with_std:
        synth.frame(os.path.join(lib, "Variables", "StdStar", "1Nov26", "Lights", "s.fit"), "light",
                    datetime(2026, 11, 2, 3), "StdStar", 100.0, 20.0)


@pytest.mark.parametrize("with_std", [False, True])
def test_check3_e1_night_starts_under_the_last_sessions_name(tmp_path, with_std):
    """3 lights named StdStar on the comet, then 8 named C2025 A6; the comet's library place is stale. The comet's
    own lights are never renamed; with no library target at that place the 3 are left as named."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _comet_lib(lib, with_std)
    _lights(src, "StdStar", COMET, 3, T0, seed=10)
    comet = _lights(src, "C2025 A6", COMET, 8, T0 + timedelta(minutes=5), seed=30)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    assert {f.path for f in group(plan, "C2025 A6").frames} == set(comet)


def test_check3_e2_wasp99_folder_with_ra_in_hours(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Exoplanet", "WASP-99", "1Nov26", "Lights", "a.fit"), "light",
                datetime(2026, 11, 2, 3), "WASP-99", 10.0, 40.0)
    _lights(src, "StdStar", (150.0, 40.0), 3, T0, seed=10)
    good = _lights(src, "WASP-99", (150.0, 40.0), 8, T0 + timedelta(minutes=5), seed=30)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert set(good) <= {f.path for f in group(plan, "WASP-99").frames}
    assert all(not f.new_obj for g in plan.groups for f in g.frames if f.path in good)


def test_check3_e3_comet_moved_between_nights(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    n1 = _lights(src, "C2025 A6", (203.0, 28.0), 6, T0, seed=10)
    t2 = T0 + timedelta(days=1)
    wrong = _lights(src, "StdStar", COMET, 3, t2, seed=30)
    comet2 = _lights(src, "C2025 A6", COMET, 8, t2 + timedelta(minutes=5), seed=50)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    for g in plan.groups:
        for f in g.frames:
            if f.path in comet2 or f.path in n1:
                assert not f.new_obj and not f.fixed_from


def test_check3_two_library_fields_close_together_and_a_stray(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Variables", "F1", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "F1", 100.0, 20.0)
    synth.frame(os.path.join(lib, "Variables", "F2", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "F2", 100.0, 20.25)
    f1 = _lights(src, "F1", (100.0, 20.0), 8, T0, seed=10)
    f2 = _lights(src, "F2", (100.0, 20.25), 8, T0 + timedelta(minutes=10), seed=30)
    _lights(src, "F1", (130.0, 20.0), 1, T0 + timedelta(minutes=30), seed=50, sub="stray")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    for g in plan.groups:
        for f in g.frames:
            if f.path in f1 or f.path in f2:
                assert not f.new_obj and not f.fixed_from


def test_check3_chain_of_misnamed_runs(tmp_path):
    """T1 real, then T1 carried onto T2, T2 real, a stray T2: the carried T1 lights go to T2, nothing else."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    t1 = _lights(src, "T1", (100.0, 20.0), 3, T0, seed=10)
    carried = _lights(src, "T1", (150.0, 40.0), 8, T0 + timedelta(minutes=10), seed=30, sub="c")
    t2 = _lights(src, "T2", (150.0, 40.0), 3, T0 + timedelta(minutes=20), seed=50)
    _lights(src, "T2", (180.0, 40.0), 1, T0 + timedelta(minutes=30), seed=70, sub="s")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "T1").frames} == set(t1)
    assert set(carried) | set(t2) <= {f.path for f in group(plan, "T2").frames}


def test_check3_vega_field_folder_named_differently(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Variables", "Vega field", "1Nov26", "Lights", "a.fit"), "light",
                datetime(2026, 11, 2, 3), "Alpha Lyr", 279.23, 38.78)
    real = _lights(src, "Alpha Lyr", (279.23, 38.78), 3, T0, seed=10)
    _lights(src, "Alpha Lyr", (100.0, 20.0), 8, T0 + timedelta(minutes=10), seed=30, sub="x")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    for g in plan.groups:
        for f in g.frames:
            if f.path in real:
                assert not f.new_obj and not f.fixed_from


def test_check3_misnamed_lights_join_an_existing_pointing_row(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "StdStar", (100.0, 20.0), 6, T0, seed=10)
    for i in range(3):
        synth.frame(os.path.join(src, "noname", f"n{i}.fit"), "light", T0 + timedelta(hours=1, minutes=i), "",
                    150.0, 40.0, seed=60 + i)
    _lights(src, "StdStar", (150.02, 40.01), 3, T0 + timedelta(hours=2), seed=30, sub="x")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len([g for g in plan.groups if g.kind == "target" and g.label.startswith("RA ")]) == 1


def test_check3_n3_bare_calibrated_is_not_enough():
    for line in ("Image has not been calibrated", "Not yet calibrated", "Mount calibrated", "Flux calibrated",
                 "Photometrically calibrated", "Calibrated"):
        assert fitsinfo.precalibrated({"HISTORY": line + "\n"}) == "", line
    assert fitsinfo.precalibrated({"HISTORY": "Calibrated with master_dark.fits\n"})


def test_check3_n5_continue_with_equals_is_not_joined():
    h = fits.Header()
    h["OBJECT"] = "abc&"
    raw = fits.PrimaryHDU(None, h).header.tostring().encode("ascii").replace(
        b"END" + b" " * 77, b"CONTINUE= 'zz'".ljust(80) + b"END".ljust(80), 1)
    raw = raw.ljust(-(-len(raw) // 2880) * 2880, b" ")
    assert fitsinfo.parse_header_bytes(raw)[0]["OBJECT"] == "abc&"


def test_check3_n4_old_copy_found_under_its_unique_name(world):
    src, lib = world
    late = autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = group(plan, "HD 219134 b")
    import shutil
    os.makedirs(os.path.join(hd.folder, "Lights"), exist_ok=True)
    stem, ext = os.path.splitext(ingest.safe_name(os.path.basename(late[0])))
    shutil.copy2(late[0], os.path.join(hd.folder, "Lights", f"{stem} (2){ext}"))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert any("already in" in n for n in plan.notes)



# ---- check 4 (Fable, 30 Nov 2026): the carry-over fingerprint ------------------------------------------------------
def test_check4_october_whole_run_carried_over(tmp_path):
    """The real case, 13-14 Oct 2026: HAT-P-23 b, then all of HD 219134's lights still named HAT-P-23 b."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    hat = _lights(src, "HAT-P-23 b", (306.12, 16.76), 8, T0 - timedelta(hours=4), seed=10)
    hd = _lights(src, "HAT-P-23 b", HD, 20, T0 - timedelta(hours=4) + timedelta(minutes=13), seed=30, sub="x",
                 exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "HAT-P-23 b").frames} == set(hat)
    row = group(plan, "HD 219134 b")                    # the library's own lights' spelling of the folder's name
    assert set(hd) <= {f.path for f in row.frames} and row.existing.name == "HD219134"
    assert all(f.new_obj == "HD 219134 b" for f in row.frames if f.path in hd)


def test_check4_two_targets_in_one_field_and_a_comet_beside_a_target(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Variables", "A", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "A", 10.0, 10.0)                       # A's library place is wrong
    a = _lights(src, "A", (150.0, 40.0), 8, T0, seed=10)
    b = _lights(src, "B", (150.1, 40.0), 8, T0 + timedelta(minutes=10), seed=30)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_check4_target_revisited_later_and_stray_frames_stay(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "A", (100.0, 20.0), 5, T0, seed=10)
    _lights(src, "B", (150.0, 40.0), 5, T0 + timedelta(minutes=10), seed=30)
    _lights(src, "A", (100.0, 20.0), 5, T0 + timedelta(minutes=20), seed=50, sub="again")
    _lights(src, "B", (190.0, 40.0), 1, T0 + timedelta(hours=3), seed=70, sub="stray")      # long after
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_check4_meridian_flip_and_mosaic_are_one_run(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    _lights(src, "A", (100.0, 20.0), 5, T0, seed=10)
    _lights(src, "A", (100.05, 20.02), 5, T0 + timedelta(minutes=8), seed=30, sub="flip")
    for i in range(6):
        synth.frame(os.path.join(src, f"m{i}.fit"), "light", T0 + timedelta(minutes=20 + i), "M31 mosaic",
                    10.0 + 0.4 * i, 41.0, seed=60 + i)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_check4_unticked_lights_stay_in_their_names_folder(world):
    src, lib = world
    late = autorun(src)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, keep_names=set(late))
    hd = group(plan, "HD 219134 b")
    assert set(late) <= {f.path for f in hd.frames} and hd.existing.name == "HD219134"


def test_check4_new_object_too_long_for_a_card_is_not_written(world):
    src, lib = world
    late = autorun(src)
    import shutil
    toi_dir = os.path.join(lib, "Exoplanet", "TOI-2046b")
    shutil.move(toi_dir, os.path.join(lib, "Exoplanet", "B" + "é" * 3 + "telgeuse"))   # a non-ASCII folder name
    for root, _d, files in os.walk(os.path.join(lib, "Exoplanet", "B" + "é" * 3 + "telgeuse")):
        for n in files:                                  # its lights say another folder's name: not an alias
            with fits.open(os.path.join(root, n), mode="update") as h:
                h[0].header["OBJECT"] = "HD 219134 b"
    for p in [os.path.join(src, "Autorun", "Light", "TOI-2046 b", n) for n in
              os.listdir(os.path.join(src, "Autorun", "Light", "TOI-2046 b"))]:
        os.remove(p)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    for g in plan.groups:
        for f in g.frames:
            if f.path in late:
                assert f.new_obj == ""


def test_check4_history_veto_words_are_whole_words():
    assert fitsinfo.precalibrated({"HISTORY": "Calibrated with master dark (amount 1.0)\n"})
    assert fitsinfo.precalibrated({"HISTORY": "Flux calibrated with standard star\n"}) == ""


# ---- check 5 (Fable, 30 Nov 2026) ------------------------------------------------------------------------------------
def test_check5_back_to_the_name_after_a_carry_is_not_moved(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    a1 = _lights(src, "A", (100.0, 20.0), 8, T0, seed=10)
    carried = _lights(src, "A", HD, 6, T0 + timedelta(minutes=10), seed=30, sub="c", exptime=0.75)
    a2 = _lights(src, "A", (100.0, 20.0), 8, T0 + timedelta(minutes=20), seed=50, sub="back")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {f.path for f in group(plan, "A").frames} == set(a1) | set(a2)
    assert set(carried) <= {f.path for f in group(plan, "HD 219134 b").frames}


def test_check5_a_stray_frame_cannot_move_the_run_after_it(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    a1 = _lights(src, "A", (100.0, 20.0), 8, T0, seed=10)
    _lights(src, "A", HD, 1, T0 + timedelta(minutes=10), seed=30, sub="stray", exptime=0.75)
    a2 = _lights(src, "A", (100.0, 20.0), 8, T0 + timedelta(minutes=12), seed=50, sub="back")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert set(a1) | set(a2) <= {f.path for f in group(plan, "A").frames}


def test_check5_a_carried_run_that_moves_on_a_little_is_fixed_whole(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    _lights(src, "A", (100.0, 20.0), 8, T0, seed=10)
    p1 = _lights(src, "A", HD, 5, T0 + timedelta(minutes=10), seed=30, sub="c1", exptime=0.75)
    p2 = _lights(src, "A", (HD[0], HD[1] + 0.7), 5, T0 + timedelta(minutes=16), seed=50, sub="c2", exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert set(p1) | set(p2) <= {f.path for f in group(plan, "HD 219134 b").frames}


def test_check5_night_starts_on_hd219134_under_a_new_name_then_the_real_target(tmp_path):
    """A is new; the night starts with A-named lights on HD 219134 (last session's carry), then A itself: the real A
    lights are never moved; the first ones stay too (no library A), with a ⚠ to check them."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    first = _lights(src, "A", HD, 6, T0, seed=10, exptime=0.75)
    real = _lights(src, "A", (100.0, 20.0), 8, T0 + timedelta(minutes=10), seed=30, sub="real")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = group(plan, "A")
    assert set(real) <= {f.path for f in g.frames}
    assert all(not f.new_obj for f in g.frames)
    assert any(c[0].startswith("⚠") for c in g.checks)


def test_check5_same_frame_survives_a_header_repair(tmp_path):
    p = synth.frame(str(tmp_path / "a.fit"), "light", T0, "X", *HD)
    q = str(tmp_path / "b.fit")
    data = open(p, "rb").read()
    open(q, "wb").write(fitsinfo.set_object(data, "Y", "X"))                    # header changed, pixels the same
    assert ingest._same_frame(p, q)
    r = synth.frame(str(tmp_path / "c.fit"), "light", T0 + timedelta(seconds=1), "X", *HD)
    assert not ingest._same_frame(p, r)


# ---- check 6 (Fable, 30 Nov 2026) ------------------------------------------------------------------------------------
HAT = (306.12, 16.76)


def _hat_lib(lib):
    synth.frame(os.path.join(lib, "Exoplanet", "HAT-P-23 b", "1Oct26", "Lights", "a.fit"), "light",
                datetime(2026, 10, 2, 1), "HAT-P-23 b", *HAT)


def test_check6_the_october_mistake_on_two_nights_of_one_ssd(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    _hat_lib(lib)
    carried = []
    for k, n in enumerate((T0 - timedelta(days=1), T0)):
        _lights(src, "HAT-P-23 b", HAT, 8, n, seed=10 + 50 * k, sub=f"h{k}")
        carried += _lights(src, "HAT-P-23 b", HD, 20, n + timedelta(minutes=18), seed=30 + 50 * k, sub=f"x{k}",
                           exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    moved = {p for fx in plan.fixes for p in fx.paths}
    assert set(carried) == moved


def test_check6_short_first_run_uses_the_library_as_the_names_place(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Exoplanet", "A", "20Oct26", "Lights", "a.fit"), "light", datetime(2026, 10, 21, 3),
                "A", 100.0, 20.0)
    _lights(src, "A", (100.0, 20.0), 2, T0, seed=10)
    carried = _lights(src, "A", HD, 20, T0 + timedelta(minutes=18), seed=30, sub="x", exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert {p for fx in plan.fixes for p in fx.paths} == set(carried)


def test_check6_polluted_library_folder_still_warns(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(lib, "Exoplanet", "A", "13Oct26", "Lights", "a.fit"), "light", datetime(2026, 10, 14, 3),
                "A", *HD)                              # earlier mis-named lights left in A's folder
    _lights(src, "A", (100.0, 20.0), 8, T0, seed=10)
    _lights(src, "A", HD, 6, T0 + timedelta(minutes=18), seed=30, sub="x", exptime=0.75)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    assert any(c[0] == "⚠ lights on another target" for c in group(plan, "A").checks)


def test_check6_return_after_a_long_pause_is_not_carried(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(lib, "Variables", "V1", "1Nov26", "Lights", "a.fit"), "light", datetime(2026, 11, 2, 3),
                "V1", 100.0, 20.19)
    x1 = _lights(src, "A", (100.0, 20.0), 8, T0, seed=10)
    _lights(src, "A", (60.0, 10.0), 8, T0 + timedelta(hours=2), seed=30, sub="q")
    x2 = _lights(src, "A", (100.0, 20.0), 8, T0 + timedelta(hours=2, minutes=30), seed=50, sub="back")
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []


def test_check6_old_copies_check_reports_progress_and_cancels(world):
    import threading
    src, lib = world
    autorun(src, n=25)
    said = []
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, step=said.append)
    assert any(t.startswith("Looking for earlier copies under the old name") for t in said)
    cancel = threading.Event()

    def stop_on_it(t):
        if t.startswith("Looking for earlier copies"):
            cancel.set()
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, step=stop_on_it, cancel=cancel)
    assert "Scan called off." in plan.notes and plan.fixes == []
    assert any(t == "Looking for earlier copies under the old name: 10 of 25" for t in said)



# ---- the flat focus window as a setting (John, 30 Nov 2026: option 1, default 250 steps) -------------------------------
def test_default_window_takes_the_real_mp_uma_dawn_flats(tmp_path):
    """122 steps (≈ 0.47 mm of focus) is well inside the default window (dust on a camera window moving with the
    sensor looks the same at any focus)."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(src, "F", "flat.fit"), "flat", datetime(2026, 11, 15, 12, 40), exptime=0.0167,
                rotator=211, extra={"FOCUSPOS": 6303})
    synth.frame(os.path.join(src, "L", "mp.fit"), "light", datetime(2026, 11, 16, 9, 38), "MP UMa", 166.0, 60.0,
                exptime=120, rotator=30, extra={"FOCUSPOS": 6181})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.flat_focus == 250
    assert len(group(plan, "MP UMa").flats) == 1
    plan = ingest.scan(src, lib, ask_vsx=no_vsx, flat_focus=100)
    assert len(group(plan, "MP UMa").flats) == 0


def test_flat_focus_setting_is_checked_on_load():
    import settings
    assert settings.flat_focus_steps("300") == 300 and settings.flat_focus_steps(None) == 250
    assert settings.flat_focus_steps(0) == 250 and settings.flat_focus_steps("x") == 250
    assert settings.flat_focus_steps(-5) == 250 and settings.load()["flat_focus_steps"] >= 1
    assert settings.flat_focus_steps("Infinity") == 250 and settings.flat_focus_steps(1e999) == 250


def test_first_run_far_from_its_name_with_nothing_known_there_is_warned(tmp_path):
    """The night's first lights, named for a target whose library folder is far away, at a place with no known
    target: nothing can move them, but a ⚠ names them (3 Dec 2026: such a light went by with no word)."""
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    late = autorun(src, n=2, obj="HD 219134 b", where=(83.63, 22.01))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert plan.fixes == []
    hd = group(plan, "HD 219134 b")
    assert set(late) <= {f.path for f in hd.frames}
    msg = [c[1] for c in hd.checks if c[0] == "⚠ lights at another place"]
    assert msg and "start of the night" in msg[0]


def test_first_run_on_its_own_library_place_is_not_warned(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    autorun(src, n=2, obj="HD 219134 b", where=HD)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd = group(plan, "HD 219134 b")
    assert not any(c[0] == "⚠ lights at another place" for c in hd.checks)
