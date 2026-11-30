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


def autorun(src, n=3, obj="HD 219134 b", where=TOI, start=T0 + timedelta(hours=2), exptime=0.75):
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
    assert any("3 names fixed" == c[0] for c in toi.checks)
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


def test_pointing_at_nothing_known_gets_its_own_row_and_keeps_object(world):
    src, lib = world
    late = autorun(src, where=(83.63, 22.01))
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    fx = plan.fixes[0]
    assert fx.new_obj == "" and fx.filed_as.startswith("RA 83.6") and fx.to_deg is None
    row = group(plan, fx.filed_as)
    assert {f.path for f in row.frames} == set(late)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.failed
    copy = os.path.join(row.folder, "Lights", os.path.basename(late[0]))
    assert open(copy, "rb").read() == open(late[0], "rb").read()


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
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    hd, toi = group(plan, "HD 219134 b"), group(plan, "TOI-2046 b")
    assert sorted(os.path.basename(f.path) for f in hd.flats) == ["flat_def_0.fit", "flat_def_1.fit"]
    assert sorted(os.path.basename(f.path) for f in toi.flats) == ["flat_foc_0.fit", "flat_foc_1.fit"]
    assert any("focus 3,130" in n and "focus 2,995" in n for n in plan.notes)


def test_flats_at_another_focus_are_flagged(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(src, "L", "hd.fit"), "light", T0, "HD 219134 b", *HD, exptime=0.75,
                extra={"FOCUSPOS": 3125})
    synth.frame(os.path.join(src, "F", "flat.fit"), "flat", T0 + timedelta(hours=4), exptime=0.001,
                extra={"FOCUSPOS": 2900})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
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
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    mp = group(plan, "MP UMa")
    loose = next(g for g in plan.groups if g.kind == "flats")
    assert not mp.flats
    assert [c[0] for c in mp.checks][0] == "flats at another focus"
    assert "no flats" not in [c[0] for c in mp.checks]
    assert "6,303" in loose.note and "6,181" in loose.note and "MP UMa" in loose.note
    # within ±100 steps the same dawn flats join as in M1
    synth.frame(os.path.join(src, "F", "flat.fit"), "flat", datetime(2026, 11, 15, 12, 40), exptime=0.0167,
                rotator=211, extra={"FOCUSPOS": 6250})
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert len(group(plan, "MP UMa").flats) == 1


def test_no_flats_is_a_plain_note(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD, exptime=120)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert [c[0] for c in group(plan, "HD 219134 b").checks] == ["no flats", "✔ 120 s darks"]


# ---- the dark check --------------------------------------------------------------------------------------------------
def test_dark_check(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)                                 # Darks\120 Sec and Bias: gain 100, -10 °C
    synth.frame(os.path.join(src, "a.fit"), "light", T0, "HD 219134 b", *HD, exptime=120)
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=0.75)
    synth.frame(os.path.join(src, "c.fit"), "light", T0, "WASP-12 b", 97.64, 29.67, exptime=120, gain=0)
    synth.frame(os.path.join(src, "d.fit"), "light", T0, "Qatar-1 b", 303.38, 65.16, exptime=120, temp=-5)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    short = {g.label: [c[0] for c in g.checks] for g in plan.groups if g.kind == "target"}
    short = {k: [x for x in v if x != "no flats"] for k, v in short.items()}
    assert short["HD 219134 b"] == ["✔ 120 s darks"]
    assert short["TOI-2046 b"] == ["✔ bias + 120 s darks"]       # SHOBS-P scales: no ⚠ every short-exposure night
    assert short["WASP-12 b"] == ["⚠ no darks to calibrate"]
    assert short["Qatar-1 b"] == ["darks 5 °C off"]
    assert any("no darks at gain 0" in c[1] for c in group(plan, "WASP-12 b").checks)


def test_dark_check_needs_bias_to_scale(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.library(lib)
    os.remove(os.path.join(lib, "Bias", "Bias_old_0001.fit"))
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=180)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    g = group(plan, "TOI-2046 b")
    assert [c[0] for c in g.checks] == ["no flats", "⚠ no darks to calibrate"] and "no bias" in g.checks[1][1]


def test_dark_check_no_darks_at_all(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    os.makedirs(lib)
    synth.frame(os.path.join(src, "b.fit"), "light", T0, "TOI-2046 b", *TOI, exptime=180)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert "no darks in the library" in group(plan, "TOI-2046 b").checks[1][1]


def test_dark_check_uses_the_new_set(world):
    src, lib = world                                    # the SSD has 120 s darks; its lights are 0.75 s and 60 s
    synth.frame(os.path.join(src, "x.fit"), "light", T0, "Qatar-1 b", 303.38, 65.16, exptime=120)
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    assert any("with the new 120 s darks" in c[1] for c in group(plan, "Qatar-1 b").checks)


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
