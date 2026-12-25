"""1.4.2 (#13): darks and bias from another camera never count as a match, whatever program named the camera."""
from datetime import datetime

import pytest

import fitsinfo
import ingest
from tests import synth

MC, MC2, MM = "ZWO ASI2600MC Air", "ZWO CCD ASI2600MC Pro", "ZWO ASI2600MM Pro"


@pytest.mark.parametrize("a, b, want", [
    (dict(INSTRUME=MC), dict(INSTRUME=MC2), False), (dict(INSTRUME=MC), dict(INSTRUME=MM), True),
    (dict(INSTRUME=MM, BAYERPAT="NONE"), dict(INSTRUME=MM), False),
    (dict(INSTRUME="ASCOM camera"), dict(INSTRUME=MM), None), (dict(), dict(INSTRUME=MM), None),
    (dict(INSTRUME="ASI Camera (1)", BAYERPAT="RGGB"), dict(INSTRUME=MM), True),
    (dict(INSTRUME="Andor CCD/EMCCD (SDK2) (ASCOM)", XPIXSZ=13.5), dict(INSTRUME="Ascom Driver for Andor CCD Cameras",
                                                                      XPIXSZ=13.5), None),
    (dict(INSTRUME="A driver", XPIXSZ=13.5), dict(INSTRUME=MM, XPIXSZ=3.76), True)])
def test_which_camera(a, b, want):
    a, b = fitsinfo.camera_id(a), fitsinfo.camera_id(b)
    assert fitsinfo.other_camera(a, b) is want and fitsinfo.other_camera(b, a) is want


def build(tmp_path, monkeypatch, lights, darks, bias, new=False):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    src, lib = tmp_path / "src", tmp_path / "W"
    at = src if new else lib
    ex = lambda c: {"INSTRUME": c, "OFFSET": 50} if c else {"OFFSET": 50}
    lib.mkdir()
    for i in range(3):
        synth.frame(str(src / f"L{i}.fit"), "light", datetime(2026, 12, 22, 1, i), "BL Cam", 56.8, 63.4, 60, extra=ex(lights))
        if darks:
            synth.frame(str(at / "Darks" / "60 Sec" / f"D{i}.fit"), "dark", datetime(2026, 11, 1, 1, i), exptime=60, seed=i,
                        extra=ex(darks))
        if bias:
            synth.frame(str(at / "Bias" / f"B{i}.fit"), "bias", datetime(2026, 11, 1, 2, i), exptime=0, seed=i, extra=ex(bias))
    plan = ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None)
    return next(g for g in plan.groups if g.kind == "target"), plan


@pytest.mark.parametrize("new", [False, True])
def test_the_other_cameras_darks_are_no_match_and_both_are_named(tmp_path, monkeypatch, new):
    g, _p = build(tmp_path, monkeypatch, MM, MC, MC, new)
    short, long = g.dark_checks[0]
    assert short == "⚠ no darks to calibrate" and MM in long and MC in long


def test_the_same_camera_under_another_programs_name_matches(tmp_path, monkeypatch):
    g, _p = build(tmp_path, monkeypatch, MC, MC2, MC2)
    assert g.dark_checks[0][0] == "✔ 60 s darks" and "do not say" not in g.dark_checks[0][1]


def test_scaled_darks_need_the_same_cameras_bias(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    src, lib = tmp_path / "src", tmp_path / "W"
    for i in range(2):
        e = {"INSTRUME": MM, "OFFSET": 50}
        synth.frame(str(src / f"L{i}.fit"), "light", datetime(2026, 12, 22, 1, i), "BL Cam", 56.8, 63.4, 60, extra=e)
        synth.frame(str(lib / "Darks" / "120 Sec" / f"D{i}.fit"), "dark", datetime(2026, 11, 1, 1, i), exptime=120, extra=e)
        synth.frame(str(lib / "Bias" / f"B{i}.fit"), "bias", datetime(2026, 11, 1, 2, i), exptime=0,
                    extra=dict(e, INSTRUME=MC))
    g = next(g for g in ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None).groups if g.kind == "target")
    assert "the bias at these settings is from another camera" in g.dark_checks[0][1]


def test_a_camera_that_cannot_be_told_is_said_quietly(tmp_path, monkeypatch):
    g, _p = build(tmp_path, monkeypatch, MM, "An ASCOM driver", "An ASCOM driver")
    short, long = g.dark_checks[0]
    assert short.startswith("✔") and "do not say whether both are from one camera" in long and "⚠" not in long


def test_another_cameras_set_never_replaces_the_librarys_unasked(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    src, lib = tmp_path / "src", tmp_path / "W"
    for cam, want in ((MM, False), (MC2, True)):
        for i in range(3):
            synth.frame(str(lib / "Bias" / f"old{i}.fit"), "bias", datetime(2026, 11, 1, 2, i), exptime=0, seed=i,
                        extra={"INSTRUME": MC})
            synth.frame(str(src / f"new{i}.fit"), "bias", datetime(2026, 12, 1, 2, i), exptime=0, seed=9 + i,
                        extra={"INSTRUME": cam})
        g, = ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None).groups
        assert g.old_set and ingest.replaces_quietly(g) is want, (cam, g.setup_change)
    # and a set that mixes the two says so
    synth.frame(str(src / "new0.fit"), "bias", datetime(2026, 12, 1, 2, 0), exptime=0, seed=9, extra={"INSTRUME": MM})
    g, = ingest.scan(str(src), str(lib), ask_vsx=lambda _n: None).groups
    assert g.note.startswith("⚠ This set mixes cameras")
