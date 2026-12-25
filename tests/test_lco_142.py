"""1.4.2 (#15): Las Cumbres Observatory (LCO) frames: read packed, sorted by telescope, filed with their own calibration."""
import hashlib
import os
from datetime import date

import pytest

import catalogue
import fitsinfo
import ingest
import lco_header
import lco_ingest
import settings
import shobs_data_link as link
from tests import lco_sample, synth

SQ31 = dict(TELESCOP="0m4-14", INSTRUME="sq31")
SQ41 = dict(TELESCOP="0m4-15", INSTRUME="sq41")
TFN = dict(TELESCOP="0m4-19", INSTRUME="sq32", SITEID="tfn", LATITUDE=28.3, LONGITUD=-16.51)
CODE = {"EXPOSE": "e", "BIAS": "b", "DARK": "d", "SKYFLAT": "f"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    monkeypatch.setitem(ingest.SITE, "utc_offset", None)
    lib = tmp_path / "W"
    (lib / "Variables" / "HD219134" / "21Dec26" / "Lights").mkdir(parents=True)
    from datetime import datetime
    synth.frame(str(lib / "Variables" / "HD219134" / "21Dec26" / "Lights" / "Light_1.fit"), "light",
                datetime(2026, 12, 22, 1), "HD219134", 348.32, 57.17)
    src = tmp_path / "incoming"
    src.mkdir()
    return src, lib


def put(folder, scope, day, num, kind="EXPOSE", when="2026-12-20T02:20:27", level="00", **kw):
    os.makedirs(folder, exist_ok=True)
    site = scope.get("SITEID", "elp")
    name = f"{site}0m4xx-{scope['INSTRUME']}-{day}-{num:04d}-{CODE[kind]}{level}.fits.fz"
    if kind != "EXPOSE":
        kw = dict(dict(OBJECT="Flat" if kind == "SKYFLAT" else "N/A", RA="11:42:21.6", DEC="+34:24:51.3"), **kw)
    return lco_sample.write(os.path.join(folder, name), OBSTYPE=kind, **{"DATE-OBS": when}, **scope, **kw)


def a_run(src, scope=SQ31, n=3):
    """The 19 Dec night on Texas sq31: lights, bias of that night, a dawn and a dusk flat set."""
    for i in range(n):
        put(src / "raw", scope, "20261219", 210 + i, when=f"2026-12-20T02:2{i}:27")
        put(src / "bias", scope, "20261218", 303 + i, "BIAS", f"2026-12-19T14:5{i}:50", EXPTIME=0.0, FILTER="opaque")
        put(src / "flats", scope, "20261219", 734 + i, "SKYFLAT", f"2026-12-20T13:2{i}:48", EXPTIME=2.0 * 4 ** i)
        put(src / "flats", scope, "20261220", 58 + i, "SKYFLAT", f"2026-12-21T00:1{i}:48", EXPTIME=8.0)


def scan(src, lib, **kw):
    return ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None, **kw)


def tree(folder):
    return {os.path.relpath(os.path.join(r, f), folder).replace(os.sep, "/") for r, _d, fs in os.walk(folder) for f in fs}


def test_the_header_file_is_the_one_shobs_p_and_flux_carry():
    with open(lco_header.__file__, "rb") as fh:
        got = hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()
    assert got == "8dd6d1845f248d78ca520a747e7320b983a18f3fb4de0f563296169f466ddefc", \
        "lco_header.py changed: change SHOBS-P's and SHOBS-FLUX's copies with it"


@pytest.mark.parametrize("fz", [True, False])
def test_a_frame_is_read_packed_or_not(tmp_path, fz):
    p = lco_sample.write(str(tmp_path / ("a-e00.fits" + (".fz" if fz else ""))), fz=fz)
    h = fitsinfo.read_header(p)
    assert (h["NAXIS1"], h["NAXIS2"], h["BITPIX"]) == (190, 112, 16)          # the overscan strip left out
    assert fitsinfo.frame_kind(h, p) == "light"
    assert h["SITELONG"] == pytest.approx(-104.015036) and "CTYPE1" not in h and h["EQUINOX"] == 2000.0
    assert not [k for k in h if k.startswith("Z") or k.startswith("TFORM")]
    assert 0 <= os.path.getsize(p) - fitsinfo.file_need(p) < fitsinfo.BLOCK


def test_a_run_goes_to_its_telescopes_folder_with_its_own_calibration(world):
    src, lib = world
    a_run(src)
    plan = scan(src, lib)
    assert len(plan.groups) == 1, [g.label for g in plan.groups]              # no Darks or Bias row: yours are safe
    g = plan.groups[0]
    assert g.existing.name == "HD219134" and g.night == date(2026, 12, 19)      # TOI-1469 to LCO, HD219134 to you
    assert (g.count("light"), g.count("bias"), g.count("flat")) == (3, 3, 6)
    assert [(s.frames[0].session, len(s.frames)) for s in ingest.flat_sets(g.flats)] == [("dawn", 3), ("dusk", 3)]
    res = ingest.run(plan)
    assert not res.failed and g.state == "✔ Verified"
    night = lib / "Variables" / "HD219134" / "LCO" / "Texas sq31" / "19Dec26"
    got = tree(night)
    assert {x.split("/")[0] for x in got} == {"Lights", "Bias", "Flats", "Flats dusk", "ingest_log.txt"}
    assert sum(x.startswith("Flats/") and "-f00.fits.fz" in x and "20261219" in x for x in got) == 3
    a = src / "raw" / "elp0m4xx-sq31-20261219-0210-e00.fits.fz"
    assert (night / "Lights" / a.name).read_bytes() == a.read_bytes()          # packed, byte for byte
    assert len(res.verified_sources) == 12
    again = scan(src, lib)                                                      # the same source again: all there already
    r2 = ingest.run(again)
    assert r2.copied == 0 and r2.already == 12 and not r2.failed


def test_two_telescopes_on_one_night_never_mix(world):
    src, lib = world
    a_run(src, SQ31)
    a_run(src, SQ41)
    a_run(src, TFN)
    plan = scan(src, lib)
    folders = sorted(os.path.relpath(g.folder, lib).replace(os.sep, "/") for g in plan.groups)
    assert folders == [f"Variables/HD219134/LCO/{s}/19Dec26" for s in ("Tenerife sq32", "Texas sq31", "Texas sq41")]
    for g in plan.groups:
        assert {f.lco for f in g.frames + g.flats} == {g.lco}
    keys = [("set", g.label, g.night) + tuple(st.key) for g in plan.groups for st in ingest.flat_sets(g.flats)]
    assert len(keys) == len(set(keys))                                          # every set has a tick of its own


def test_another_frame_size_or_filter_is_never_used(world):
    src, lib = world
    a_run(src)
    put(src / "small", SQ31, "20261219", 900, "BIAS", "2026-12-20T03:00:00", shape=(60, 60), strip=(0, 0))
    put(src / "small", SQ31, "20261219", 901, "SKYFLAT", "2026-12-20T13:30:00", shape=(60, 60), strip=(0, 0))
    put(src / "blue", SQ31, "20261219", 902, "SKYFLAT", "2026-12-20T13:31:00", FILTER="B")
    plan = scan(src, lib)
    g, = plan.groups
    assert g.files == 12
    assert sum("suits no run" in w for _p, w in plan.skipped) == 3
    assert any("3 LCO calibration frames suit no run" in n and "untouched" in n for n in plan.notes)


def test_dusk_flats_are_the_flats_when_there_is_no_dawn_set(world):
    src, lib = world
    put(src, SQ31, "20261219", 210)
    put(src, SQ31, "20261219", 1, "BIAS", "2026-12-20T00:01:00")
    put(src, SQ31, "20261219", 58, "SKYFLAT", "2026-12-20T00:10:00")
    g, = scan(src, lib).groups
    assert not g.spare and ingest._sub(g, g.flats[0]) == "Flats"


def test_the_nearest_dawn_set_serves_each_run(world):
    """As John's runs: one dawn set for every night of a telescope, until a nearer one comes."""
    src, lib = world
    for d in (20, 21, 26):
        put(src, SQ31, f"202612{d}", 210, when=f"2026-12-{d + 1}T02:20:00")
        put(src, SQ31, f"202612{d}", 1, "BIAS", f"2026-12-{d + 1}T00:01:00")
    put(src, SQ31, "20261219", 734, "SKYFLAT", "2026-12-20T13:20:00")
    put(src, SQ31, "20261225", 734, "SKYFLAT", "2026-12-26T13:20:00")
    got = {g.night.day: [f.night.day for f in g.flats] for g in scan(src, lib).groups}
    assert got == {20: [19], 21: [19], 26: [25]}


def test_no_bias_is_a_warning_and_a_long_exposure_asks_for_darks(world):
    src, lib = world
    put(src, SQ31, "20261219", 210)
    g, = scan(src, lib).groups
    assert g.dark_checks[0][0] == "⚠ no LCO bias"
    put(src, SQ31, "20261219", 1, "BIAS", "2026-12-20T00:01:00")
    assert scan(src, lib).groups[0].dark_checks[0][0] == "✔ its own bias"
    put(src, SQ31, "20261219", 210, EXPTIME=300.0)
    assert scan(src, lib).groups[0].dark_checks[0][0] == "its own bias; no darks"


def test_your_own_night_in_the_same_source_is_untouched_by_it(world):
    from datetime import datetime
    src, lib = world
    a_run(src)
    for i in range(2):
        synth.frame(str(src / f"L{i}.fit"), "light", datetime(2026, 12, 20, 1, i), "HD219134", 348.32, 57.17, exptime=60)
        synth.frame(str(src / f"D{i}.fit"), "dark", datetime(2026, 12, 20, 12, i), exptime=60, seed=9 + i)
        synth.frame(str(src / f"B{i}.fit"), "bias", datetime(2026, 12, 20, 12, 9 + i), exptime=0, seed=19 + i)
    plan = scan(src, lib)
    assert plan.site == pytest.approx(synth.SITE_LONG)
    kinds = sorted((g.kind, bool(g.lco)) for g in plan.groups)
    assert kinds == [("bias", False), ("darks", False), ("target", False), ("target", True)]
    for g in plan.groups:
        assert len({bool(f.lco) for f in g.frames + g.flats}) == 1


def test_a_download_with_the_same_bias_twice_goes_in_once(world):
    src, lib = world
    a_run(src)
    for f in os.listdir(src / "bias"):
        os.makedirs(src / "run2", exist_ok=True)
        (src / "run2" / f).write_bytes((src / "bias" / f).read_bytes())
    g, = scan(src, lib).groups
    assert g.count("bias") == 3


def test_reduced_frames(world):
    src, lib = world
    a_run(src)
    red = dict(RLEVEL=91, level="91")
    put(src / "red", SQ31, "20261219", 210, when="2026-12-20T02:20:27", **red)
    g, = scan(src, lib).groups
    assert g.count("light") == 3 and [ingest._sub(g, f) for f in g.frames if f.kind == "lco"] == ["LCO reduced"]
    only = src.parent / "only"
    put(only, SQ31, "20261219", 210, when="2026-12-20T02:20:27", **red)
    g, = scan(only, lib).groups
    assert g.count("light") == 1 and ingest._sub(g, g.frames[0]) == "Lights"
    assert g.checks[0][0] == "✔ reduced by LCO" and not g.dark_checks


def test_a_cut_short_download_stays_on_the_source(world):
    src, lib = world
    a_run(src)
    p = src / "raw" / "elp0m4xx-sq31-20261219-0211-e00.fits.fz"
    p.write_bytes(p.read_bytes()[:-2 * fitsinfo.BLOCK])
    plan = scan(src, lib)
    assert [os.path.basename(x) for x, _w in plan.cut_short] == [p.name]
    assert plan.groups[0].count("light") == 2


def test_a_damaged_frame_fails_its_check(tmp_path):
    p = lco_sample.write(str(tmp_path / "a-e00.fits.fz"))
    data = open(p, "rb").read()
    assert ingest.verify_fits(data) == ""
    assert "cut short" in ingest.verify_fits(data[:-fitsinfo.BLOCK])


def by_hand(lib, run="LCO TOI-1469 ELP 19Dec26 sq31"):
    d = lib / "Variables" / "HD219134" / "LCO" / "Texas sq31" / run
    for i in range(2):
        put(d / "raw", SQ31, "20261219", 210 + i, when=f"2026-12-20T02:2{i}:27")
        put(d / "raw_bias", SQ31, "20261219", 1 + i, "BIAS", "2026-12-20T00:01:00")
        put(d / "raw_flat_V", SQ31, "20261219", 734 + i, "SKYFLAT", "2026-12-20T13:20:00")
        put(d / "raw_flat_V_dusk", SQ31, "20261220", 58 + i, "SKYFLAT", "2026-12-21T00:20:00")
    lco_sample.write(str(d / "raw_bias" / "elp0m415-sq31-20261220-bpm.fits.fz"), OBSTYPE="BPM", **SQ31)
    return d


def test_runs_filed_by_hand_are_in_the_catalog_under_the_star(world):
    src, lib = world
    d = by_hand(lib)
    cat = catalogue.read(str(lib))
    n = next(x for x in cat.nights if x.lco)
    assert len(cat.nights) == 2
    assert (n.target, n.key, n.night, n.n_lights, n.n_flats) == ("HD219134", "hd219134", date(2026, 12, 19), 2, 2)
    assert n.folder == str(d) and n.source_words() == "LCO Texas sq31"
    assert catalogue.tail(str(d / "raw")).startswith("hd219134/lco/texas sq31")
    assert not [u for u in cat.unread if "LCO" in u[0]]


def test_a_run_already_filed_by_hand_starts_unticked(world):
    src, lib = world
    d = by_hand(lib)
    a_run(src)
    plan = scan(src, lib)
    g, = plan.groups
    assert not g.on and g.filed == str(d / "raw") and plan.ticked() == []
    assert any("already in your library" in n for n in plan.notes)


def test_a_filed_night_is_in_the_catalog(world):
    src, lib = world
    a_run(src)
    ingest.run(scan(src, lib))
    cat = catalogue.read(str(lib))
    n = next(x for x in cat.nights if x.lco)
    assert (n.target, n.n_lights, n.n_flats, n.night) == ("HD219134", 3, 3, date(2026, 12, 19))
    assert n.fp and n.fp["ra"] == pytest.approx(348.349, abs=0.01)               # ICRS: not moved from the date


def test_a_telescope_whose_camera_moved_gets_a_folder_of_its_own(world):
    src, lib = world
    by_hand(lib)
    put(src, dict(SQ31, TELESCOP="0m4-16"), "20270101", 5, when="2027-01-02T02:00:00")
    g, = scan(src, lib).groups
    assert os.path.basename(os.path.dirname(g.folder)) == "Texas sq31 0m4-16"


def test_the_other_apps_find_the_quality_check_of_an_lco_run(world):
    import qc
    src, lib = world
    d = by_hand(lib)
    res = {"format": qc.FORMAT, "format_version": 1, "verdict": "ok", "summary": "Clear all run.", "checks": [], "notes": [],
           "frames": [{"file": f, "size": os.path.getsize(d / "raw" / f), "_path": str(d / "raw" / f), "cloud": i == 0}
                      for i, f in enumerate(sorted(os.listdir(d / "raw")))]}
    qc.write(str(d), res)
    q = link.find_quality(str(d / "raw"))
    assert q["verdict"] == "ok" and not q["problem"]
    paths = [str(d / "raw" / f) for f in sorted(os.listdir(d / "raw"))]
    assert link.cloud_frames(q, paths) == paths[:1]
    settings.write_json(os.path.join(settings.data_dir(), link.SETTINGS_NAME), {"library": str(lib)})
    assert link.night_lights("HD219134", "2026-12-19", str(lib)) == ""           # never offered as your own night


def test_a_zip_from_the_archive(world):
    import zipfile
    src, lib = world
    a_run(src)
    z = src.parent / "lcogtdata.zip"
    with zipfile.ZipFile(z, "w") as f:
        for r, _d, fs in os.walk(src):
            for n in fs:
                f.write(os.path.join(r, n), os.path.relpath(os.path.join(r, n), src))
    plan = scan(z, lib)
    assert plan.groups[0].files == 12 and not ingest.run(plan).failed


# ---- the window -------------------------------------------------------------------------------------------------------
from tests.test_app import app          # noqa: E402, F401 - the window fixture


def test_the_table_names_the_telescope_and_where_each_flat_set_goes(app, world):      # noqa: F811
    import data_app
    src, lib = world
    a_run(src)
    a_run(src, SQ41)
    pg = next(p for p in app.pages if isinstance(p, data_app.IngestPage))
    pg.scanned_done(scan(src, lib), None)
    app.update()
    rows = [dict(zip(data_app.COLS, pg.tree.item(i, "values"))) for i in pg.tree.get_children()]
    assert [r["target"] for r in rows if not r["target"].startswith("↳")] == [
        "TOI-1469 → HD219134 · Texas sq31", "TOI-1469 → HD219134 · Texas sq41"]
    assert rows[0]["bias"] == "3" and rows[0]["checks"] == "✔ its own bias"
    flats = [r for r in rows if r["target"].startswith("↳")]
    assert [os.path.basename(r["dest"].replace("\\", "/")) for r in flats] == ["Flats", "Flats dusk"] * 2
    first = next(i for i in pg.tree.get_children() if "s" in i)
    pg.set_tick(first, False)                                                     # one telescope's set, not the other's
    assert [len(g.flats_off) for g in pg.plan.groups] == [1, 0]


def test_a_run_already_filed_can_be_ticked_by_hand(app, world):                  # noqa: F811
    import data_app
    src, lib = world
    by_hand(lib)
    a_run(src)
    pg = next(p for p in app.pages if isinstance(p, data_app.IngestPage))
    pg.scanned_done(scan(src, lib), None)
    assert not pg.plan.ticked()
    for i in pg.tree.get_children():
        pg.set_tick(i, True)
    assert len(pg.plan.ticked()) == 12


# ---- Fable's review of 1.4.2 --------------------------------------------------------------------------------------------
def test_d142_1_a_new_run_sharing_bias_with_a_filed_one_stays_ticked(app, world):    # noqa: F811
    import data_app
    src, lib = world
    by_hand(lib)
    a_run(src)
    put(src / "raw", SQ31, "20261220", 300, when="2026-12-21T02:20:27")
    put(src / "bias", SQ31, "20261219", 9, "BIAS", "2026-12-20T14:55:00")                    # serves both nights
    pg = next(p for p in app.pages if isinstance(p, data_app.IngestPage))
    pg.scanned_done(scan(src, lib), None)
    assert [(g.night.day, g.on) for g in pg.plan.groups] == [(19, False), (20, True)]
    pg.set_tick(next(i for i in pg.rows if pg.rows[i][0].night.day == 20 and pg.rows[i][1] is None), False)
    pg.set_tick(next(i for i in pg.rows if pg.rows[i][0].night.day == 19 and pg.rows[i][1] is None), True)
    assert not any(("p", f.path) in pg.unticked for f in pg.plan.groups[0].frames if f.kind == "light")


@pytest.mark.parametrize("name", ["19Dec26", "19Dec26 TOI-1469", "2026-12-19"])
def test_d142_2_a_run_filed_by_hand_under_its_date_is_seen(world, name):
    src, lib = world
    d = by_hand(lib, name)
    a_run(src)
    g, = scan(src, lib).groups
    assert not g.on and g.filed == str(d / "raw")


def test_d142_7_your_site_never_dates_an_lco_frame(world):
    from datetime import datetime
    src, lib = world
    synth.frame(str(src / "L.fit"), "light", datetime(2026, 12, 20, 1), "HD219134", 348.32, 57.17)
    put(src, dict(SQ31, LONGITUD="N/A"), "20261225", 5, when="2026-12-20T02:20:27", **{"DAY-OBS": "20261218"})
    g = next(g for g in scan(src, lib).groups if g.lco)
    assert g.night == date(2026, 12, 18)


def light_names(lib):
    return sorted(os.path.basename(x) for x in tree(lib) if "/Lights/" in x and "sq31" in x)


def reduced(src, n=3):
    for i in range(n):
        put(src, SQ31, "20261219", 210 + i, when=f"2026-12-20T02:2{i}:27", RLEVEL=91, level="91")


def test_d142_8_raw_and_reduced_frames_never_share_a_lights_folder(app, world):       # noqa: F811
    import data_app
    src, lib = world
    a_run(src)
    ingest.run(scan(src, lib))
    later = src.parent / "later"
    reduced(later)
    plan = scan(later, lib)                                                       # raw first, reduced later
    assert ingest.run(plan).copied == 3 and all("-e00" in n for n in light_names(lib))
    assert sum("/LCO reduced/" in x for x in tree(lib)) == 3
    pg = next(p for p in app.pages if isinstance(p, data_app.IngestPage))
    pg.scanned_done(plan, None)
    pg.set_tick(pg.tree.get_children()[0], False)
    pg.scanned_done(scan(later, lib), None)
    assert not pg.plan.groups[0].on                                               # a row with no lights keeps its tick too


@pytest.mark.parametrize("other", [False, True])
def test_d142_8_reduced_first_then_raw(world, other):
    """other (D142-14): the raw frames are other exposures of the run than the reduced ones there."""
    src, lib = world
    first = src.parent / "first"
    reduced(first)
    ingest.run(scan(first, lib))
    a_run(src)
    if other:
        for i, f in enumerate(sorted(os.listdir(src / "raw"))):
            os.rename(src / "raw" / f, src / "raw" / f.replace(f"-021{i}-", f"-031{i}-"))
    plan = scan(src, lib)
    g, = plan.groups
    assert not g.on and plan.ticked() == [] and g.checks[0][0] == "⚠ reduced frames are there"
    assert ingest.run(scan(first, lib)).already == 3                              # the same reduced source again is fine
    night = lib / "Variables" / "HD219134" / "LCO" / "Texas sq31" / "19Dec26"
    os.rename(night / "Lights", night / "LCO reduced")                             # as the note says
    g, = scan(src, lib).groups
    assert g.on


def test_d142_10_a_filed_run_ticked_by_hand_stays_ticked_over_a_rescan(app, world):    # noqa: F811
    import data_app
    src, lib = world
    by_hand(lib)
    a_run(src)
    pg = next(p for p in app.pages if isinstance(p, data_app.IngestPage))
    pg.scanned_done(scan(src, lib), None)
    for i in pg.tree.get_children():
        pg.set_tick(i, True)
    pg.scanned_done(scan(src, lib), None)
    assert len(pg.plan.ticked()) == 12


@pytest.mark.parametrize("where", ["ELP sq31/my run", "my run"])
def test_d142_11_a_hand_filed_run_is_found_anywhere_under_lco(world, where):
    src, lib = world
    d = by_hand(lib)
    new = lib / "Variables" / "HD219134" / "LCO" / where
    os.makedirs(new.parent, exist_ok=True)
    os.rename(d, new)
    a_run(src)
    g, = scan(src, lib).groups
    assert not g.on and g.filed == str(new / "raw")


def test_d142_12_the_catalog_dates_a_run_without_longitude_as_ingest_does(world):
    src, lib = world
    put(src, dict(SQ31, LONGITUD="N/A"), "20261225", 5, when="2026-12-20T02:20:27", **{"DAY-OBS": "20261218"})
    ingest.run(scan(src, lib))
    assert next(n for n in catalogue.read(str(lib)).nights if n.lco).night == date(2026, 12, 18)


def test_d142_13_a_blocked_run_cannot_be_ticked(app, world):                     # noqa: F811
    import data_app
    src, lib = world
    reduced(src.parent / "first")
    ingest.run(scan(src.parent / "first", lib))
    a_run(src)
    pg = next(p for p in app.pages if isinstance(p, data_app.IngestPage))
    pg.scanned_done(scan(src, lib), None)
    for i in pg.tree.get_children():
        pg.set_tick(i, True)
    pg.fill()
    row = dict(zip(data_app.COLS, pg.tree.item(pg.tree.get_children()[0], "values")))
    assert row["copy"] == data_app.TICK_OFF and row["state"] == "Move the reduced frames first"
    assert "reduced frames are there" in row["checks"] and pg.plan.ticked() == []
    pg.plan.groups[0].on = True                                                  # even then
    pg.plan.apply_ticks()
    assert ingest.run(pg.plan).copied == 0 and all("-e91" in n for n in light_names(lib))


def test_d142_16_a_stray_file_among_the_lights_changes_nothing(world):
    src, lib = world
    reduced(src)
    ingest.run(scan(src, lib))
    lights = lib / "Variables" / "HD219134" / "LCO" / "Texas sq31" / "19Dec26" / "Lights"
    (lights / "stack.fit").write_bytes(b"x")
    r = ingest.run(scan(src, lib))
    assert (r.copied, r.already) == (0, 3)


def test_d142_19_reduced_frames_beside_a_hand_filed_raw_run_say_so(world):
    src, lib = world
    by_hand(lib)
    reduced(src)
    plan = scan(src, lib)
    assert not plan.groups[0].on and any(n.startswith("The raw frames of the Texas sq31 run") for n in plan.notes)


def test_d142_23_the_copy_itself_refuses_a_blocked_run(world):
    src, lib = world
    reduced(src.parent / "first")
    ingest.run(scan(src.parent / "first", lib))
    a_run(src)
    r = ingest.run(scan(src, lib))                                                 # without the window's ticks
    assert r.copied == 0 and not r.verified_sources and all("-e91" in n for n in light_names(lib))
