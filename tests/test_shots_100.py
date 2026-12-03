"""Fixes from the 1.0.0 manual screenshot session (3 Dec 2026)."""
import os
from datetime import datetime, timezone

import pytest

pytest.importorskip("tkinter")
import data_app  # noqa: E402


def test_times_shown_are_clock_time_not_solar_time(monkeypatch):
    """John 3 Dec: every time DATA shows is the computer's clock, whatever the site longitude."""
    monkeypatch.setenv("TZ", "America/New_York")
    import time
    if hasattr(time, "tzset"):
        time.tzset()
    t = datetime(2026, 12, 3, 4, 34, tzinfo=timezone.utc)
    assert data_app.local_hm(t, -81.94) == "23:34"
    assert data_app.local_hm(t, None) == "23:34"
    assert data_app.local_hm(None, -81.94) == ""


def test_welcome_subtitle_names_no_flats():
    assert "flats" not in data_app.WELCOME_SUBTITLE.lower()
    assert "flats" in data_app.SUBTITLES["Settings"].lower()


def test_old_set_named_by_the_night_it_was_shot(tmp_path):
    """The replace question dates the old set by its frames' DATE-OBS (the Night column's date), not by when the
    files were copied."""
    import ingest
    from tests import synth
    d = tmp_path / "Darks"
    d.mkdir()
    ps = [synth.frame(str(d / f"Dark_{i}.fit"), "dark", datetime(2026, 9, 15, 3, 0 + i), "", 0.0, 0.0, seed=i)
          for i in range(3)]
    assert ingest.describe_old_set(ps) == "3 frames shot 14 Sep 2026"


# ---- MicroObservatory deliveries (John, 3 Dec 2026: "very nearly the design point for DATA") ----------------------
def _mobs(path, when_local, dark=False, seed=0):
    """A MicroObservatory frame as delivered: gzipped, no IMAGETYP, DATE-OBS local with its offset, LONGITUD west."""
    import gzip
    import io
    import numpy as np
    from astropy.io import fits
    h = fits.Header()
    h["DATE-OBS"] = when_local + "-0700"
    h["OBJECT"] = "Dark-C-" if dark else "WASP-43"
    h["EXPTIME"] = 60.0
    h["RA"], h["DEC"] = (195.0, 30.0) if dark else (155.252183, -9.907223)
    h["FILTER"] = "Opaque" if dark else "Clear"
    h["LONGITUD"] = 110.88
    h["INSTRUME"] = "Main"
    h["CREATOR"] = "MicroObservatory2014-05-23"
    data = (600 + np.random.default_rng(seed).integers(0, 40, size=(50, 65))).astype(np.int16)
    buf = io.BytesIO()
    fits.PrimaryHDU(data, h).writeto(buf)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wb") as fh:
        fh.write(buf.getvalue())
    return path, buf.getvalue()


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    src = tmp_path / "MOBS_WASP-43"
    lights = [_mobs(str(src / f"MOBS_Cecilia_WASP-43_x_WASP-4320020707{48 + i:02d}39.FITS.gz"),
                    f"2020-02-07T00:{48 + i:02d}:39.949", seed=i) for i in range(4)]
    darks = [_mobs(str(src / "darks" / f"Dark-C-20020711034{i}.FITS.gz"), f"2020-02-07T04:0{3 + i}:45.803", True, 9 + i)
             for i in range(2)]
    lib = tmp_path / "W"
    for d in ("Exoplanet", "Variables", "Discovery"):
        (lib / d).mkdir(parents=True)
    from tests import synth
    synth.frame(str(lib / "Darks" / "60 Sec" / "Dark_own_0001.fit"), "dark", datetime(2026, 11, 1, 3), exptime=60)
    return str(src), str(lib), lights, darks


def test_mobs_headers_read_right():
    import fitsinfo
    h = {"DATE-OBS": "2020-02-07T00:48:39.949-0700", "LONGITUD": 110.88, "CREATOR": "MicroObservatory2014-05-23",
         "FILTER": "Clear", "OBJECT": "WASP-43"}
    assert fitsinfo.date_obs(h) == datetime(2020, 2, 7, 7, 48, 39, 949000, tzinfo=timezone.utc)
    assert fitsinfo.longitude(h) == -110.88
    assert fitsinfo.frame_kind(h, "MOBS_Cecilia_WASP-43.FITS.gz") == "light"
    assert fitsinfo.frame_kind(dict(h, FILTER="Opaque", OBJECT="Dark-C-"), "Dark-C-200207110345.FITS.gz") == "dark"
    assert fitsinfo.date_obs({"DATE-OBS": "2026-12-03T04:34:00+00:00"}) == datetime(2026, 12, 3, 4, 34, tzinfo=timezone.utc)


def test_mobs_delivery_folder_ingests_unpacked_with_its_darks(delivery):
    import ingest
    import fitsinfo
    src, lib, lights, darks = delivery
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    rows = [g for g in plan.groups if g.kind == "target"]
    assert len(rows) == 1 and not [g for g in plan.groups if g.kind == "darks"]   # never to the library's Darks
    g = rows[0]
    assert g.work == "Exoplanet" and g.count("light") == 4 and g.count("dark") == 2
    assert os.path.basename(g.folder) == "6Feb20 MOBS"
    assert any(c[0] == "✔ its own darks" for c in g.all_checks())
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.files_ok == 6
    got = sorted(os.listdir(os.path.join(g.folder, "Lights")))
    assert len(got) == 4 and all(n.endswith(".FITS") for n in got)
    with open(os.path.join(g.folder, "Lights", os.path.basename(lights[0][0])[:-3]), "rb") as fh:
        assert fh.read() == lights[0][1]                                      # byte for byte the unpacked original
    assert len(os.listdir(os.path.join(g.folder, "Darks"))) == 2
    assert os.listdir(os.path.join(lib, "Darks", "60 Sec")) == ["Dark_own_0001.fit"]   # your own darks untouched
    assert fitsinfo.read_header(os.path.join(g.folder, "Lights", got[0]))["OBJECT"] == "WASP-43"
    plan2 = ingest.scan(src, lib, ask_vsx=lambda n: None)                    # a second ingest: already there
    res2 = ingest.run(plan2, replace=set())
    assert not res2.failed and res2.already == 6


def test_mobs_zip_source_is_unpacked_and_never_offered_for_deleting(delivery, tmp_path):
    import zipfile
    import ingest
    src, lib, lights, darks = delivery
    z = str(tmp_path / "delivery.zip")
    with zipfile.ZipFile(z, "w") as zf:
        for p, _b in lights + darks:
            zf.write(p, os.path.relpath(p, src))
        zf.writestr("../evil.FITS.gz", b"x")                                  # a path out of the folder is not followed
        zf.writestr("__MACOSX/._x.FITS.gz", b"x")
    plan = ingest.scan(z, lib, ask_vsx=lambda n: None)
    assert plan.unzipped and ingest.inside(plan.unzipped, os.environ["SHOBS_DATA_HOME"])
    g = next(g for g in plan.groups if g.kind == "target")
    assert g.count("light") == 4 and g.count("dark") == 2
    assert not os.path.exists(str(tmp_path / "evil.FITS.gz"))
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.files_ok == 6
    assert os.path.isfile(z)
    ingest.clear_unzipped()
    assert not os.path.exists(plan.unzipped)


def test_damaged_gz_fails_that_file_only(delivery):
    import ingest
    src, lib, lights, darks = delivery
    with open(lights[1][0], "r+b") as fh:                                     # cut the gzip stream short
        fh.truncate(200)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    g = next(g for g in plan.groups if g.kind == "target")
    assert g.count("light") == 3
    assert any("unreadable" in w or "can't be unpacked" in w for _p, w in plan.skipped) or plan.cut_short


def test_no_darks_with_a_mobs_night_is_warned(delivery):
    import shutil
    import ingest
    src, lib, lights, darks = delivery
    shutil.rmtree(os.path.join(src, "darks"))
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    g = next(g for g in plan.groups if g.kind == "target")
    assert any(c[0] == "⚠ no MOBS darks" for c in g.all_checks())


def test_camera_words_never_show_a_profile_key():
    import qc
    assert qc.camera_words({"CREATOR": "MicroObservatory2014-05-23", "INSTRUME": "Main"}) == "the MicroObservatory camera"
    assert qc.camera_words({"INSTRUME": "ZWO ASI2600MC Air", "GAIN": 100, "OFFSET": 50, "XBINNING": 1}) == \
        "ZWO ASI2600MC Air at gain 100, offset 50, bin 1"


def test_mobs_row_says_no_flats_nothing_and_its_darks_in_a_note(delivery):
    import ingest
    src, lib, lights, darks = delivery
    g = next(g for g in ingest.scan(src, lib, ask_vsx=lambda n: None).groups if g.kind == "target")
    assert not any(c[0] == "no flats" for c in g.all_checks())
    assert g.note.startswith("Its 2 MicroObservatory darks go with this night")


def test_check_says_a_missing_package_once(monkeypatch, tmp_path):
    """3 Dec 2026: a Python set up before 0.5.0 had no SciPy, and the check said '65 of 65 frames could not be read'."""
    import builtins
    import qc
    real_import = builtins.__import__

    def no_scipy(name, *a, **k):
        if name == "scipy" or name.startswith("scipy."):
            raise ImportError("No module named 'scipy'")
        return real_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_scipy)
    with pytest.raises(qc.NotChecked, match="SciPy is not installed.*Run self-test.bat"):
        qc.check([str(tmp_path / "a.fit")], "X", {})


def test_setup_checks_every_required_package():
    """3 Dec 2026: the setup's package check left out SciPy, so a Python set up before 0.5.0 never got it."""
    import re
    import shobs_check_python
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "requirements.txt"), encoding="utf-8") as fh:
        need = {re.split(r"[<>=!~ ]", ln.strip())[0].lower() for ln in fh if ln.strip() and not ln.startswith("#")}
    assert need == set(shobs_check_python.PACKAGES)


def test_selftest_link_check_matches_reveal_on_windows(monkeypatch, tmp_path):
    import sys
    import catalogue
    monkeypatch.setattr(sys, "platform", "win32")
    f = tmp_path / "a.fit"
    f.write_bytes(b"x")
    assert catalogue.reveal_command(str(f)).startswith('explorer /select,"')
    assert catalogue.reveal_command(str(tmp_path)) == f'explorer "{os.path.normpath(str(tmp_path))}"'


def test_half_field_from_mobs_scale_and_from_optics():
    import qc
    short, diag = qc._half_field_arcmin({"IM_SCALE": 5.21, "NAXIS1": 650, "NAXIS2": 500})
    assert abs(short - 21.7) < 0.1 and abs(diag - 35.6) < 0.2
    short2, _d = qc._half_field_arcmin({"XPIXSZ": 3.76, "FOCALLEN": 2904, "NAXIS1": 6248, "NAXIS2": 4176})
    assert abs(short2 - 0.267 * 4176 / 120) < 0.1
    assert qc._half_field_arcmin({"NAXIS1": 10}) is None
