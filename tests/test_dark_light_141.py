"""1.4.1 (John, 22 Dec 2026): darks shot in daylight passed the dark check (exposure, gain and temperature matched);
and the Copy button counted files (777) while the busy bar counted copies (877)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import numpy as np
import pytest
from astropy.io import fits

import ingest
from tests import synth

T0 = datetime(2026, 12, 22, 2, 0, 0)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))


def level(path, value):
    """The frame's picture at this level, with a camera's few counts of noise."""
    with fits.open(path, mode="update") as h:
        rng = np.random.default_rng(1)
        h[0].data = (np.full(h[0].data.shape, value) + rng.integers(-3, 4, size=h[0].data.shape)).astype(np.uint16)
    return path


def night(root, darks, bias=(501, 501), exp=60.0, n_lights=2, temp=-10):
    for i in range(n_lights):
        synth.frame(os.path.join(root, "LIGHT", f"L_{i}.fits"), "light", T0 + timedelta(minutes=i), "V0350 Peg", 349.0,
                    26.0, exptime=exp, seed=i, temp=temp)
    for i, v in enumerate(darks):
        level(synth.frame(os.path.join(root, "DARK", f"D_{i}.fits"), "dark", T0 + timedelta(hours=9, minutes=i),
                          exptime=exp, temp=temp), v)
    for i, v in enumerate(bias):
        level(synth.frame(os.path.join(root, "BIAS", f"B_{i}.fits"), "bias", T0 + timedelta(hours=8, minutes=i),
                          exptime=0.0001, temp=temp), v)


def plan_of(tmp_path, **kw):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib, exist_ok=True)
    night(src, **kw)
    return ingest.scan(src, lib)


def rows(plan):
    dark = next(g for g in plan.groups if g.kind == "darks")
    star = next(g for g in plan.groups if g.kind == "target")
    return dark, star


@pytest.mark.parametrize("darks, exp", [((10258, 20000, 33603), 60.0), ((521, 522, 521), 0.15), ((602, 602, 603), 60.0)])
def test_daylight_in_the_darks_is_said_on_both_rows(tmp_path, darks, exp):
    dark, star = rows(plan_of(tmp_path, darks=darks, exp=exp))
    assert dark.leak and [c[0] for c in dark.dark_checks] == ["⚠ light in the darks"]
    assert "the bias 50" in dark.dark_checks[0][1]
    assert [c[0] for c in star.dark_checks] == ["⚠ light in the darks"]


@pytest.mark.parametrize("darks, exp, temp", [((501, 502, 501), 60.0, -10), ((505, 506, 508), 60.0, 0),
                                              ((508, 508, 508), 0.15, -10), ((640, 645, 650), 60.0, 5),
                                              ((1200, 1220, 1226), 120.0, 28)])
def test_a_capped_cameras_darks_pass(tmp_path, darks, exp, temp):
    """Also a warm, uncooled camera's own dark current."""
    dark, star = rows(plan_of(tmp_path, darks=darks, exp=exp, temp=temp))
    assert not dark.leak and not dark.dark_checks
    assert star.dark_checks[0][0].startswith("✔")


def test_a_warm_cameras_words_leave_both_causes_open(tmp_path):
    dark, _star = rows(plan_of(tmp_path, darks=(9000, 9000, 9000), temp=25))
    assert "warm camera" in dark.leak


def coarse(path, native):
    """A 12-bit camera's picture: its counts 16 apart, around this native level."""
    with fits.open(path, mode="update") as h:
        rng = np.random.default_rng(int(native * 1000))
        h[0].data = (np.rint(native + rng.normal(0, 0.8, h[0].data.shape)) * 16).astype(np.uint16)


def test_a_12_bit_cameras_coarse_counts_are_no_light(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(1, 1, 1), exp=1.0)
    for i in range(3):
        coarse(os.path.join(src, "DARK", f"D_{i}.fits"), 50.56)      # medians 816 against 800
    for i in range(2):
        coarse(os.path.join(src, "BIAS", f"B_{i}.fits"), 50.44)
    dark, _star = rows(ingest.scan(src, lib))
    assert not dark.leak and not dark.dark_checks


def test_the_librarys_bias_is_used_when_the_ingests_is_at_another_gain(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    night(src, darks=(9000, 9001, 9000), bias=())
    level(synth.frame(os.path.join(src, "BIAS", "B.fits"), "bias", T0, exptime=0.0001, gain=0), 200)
    level(synth.frame(os.path.join(lib, "Bias", "b.fits"), "bias", T0 - timedelta(days=9), exptime=0.0001), 501)
    dark, star = rows(ingest.scan(src, lib))
    assert "the bias 501" in dark.leak and star.dark_checks[0][0] == "⚠ light in the darks"


def test_a_faint_leak_shows_against_the_librarys_own_set(tmp_path):
    lib = str(tmp_path / "W")
    level(synth.frame(os.path.join(lib, "Darks", "60 Sec", "old.fits"), "dark", T0 - timedelta(days=30), exptime=60), 501)
    dark, _star = rows(plan_of(tmp_path, darks=(545, 545, 546)))
    assert "the library's own 60 s darks 501" in dark.leak and not dark.old_leak


def test_a_warm_cameras_reshoot_is_not_compared_with_the_old_set(tmp_path):
    """120 s at 26 °C read 1,221, at 28 °C 1,341: its own dark current."""
    lib = str(tmp_path / "W")
    level(synth.frame(os.path.join(lib, "Darks", "120 Sec", "old.fits"), "dark", T0 - timedelta(days=30), exptime=120,
                      temp=26), 1221)
    dark, _star = rows(plan_of(tmp_path, darks=(1341, 1341, 1341), exp=120.0, temp=28))
    assert not dark.leak


def test_the_old_set_can_have_light_in_it_too(tmp_path):
    lib = str(tmp_path / "W")
    level(synth.frame(os.path.join(lib, "Darks", "60 Sec", "old.fits"), "dark", T0 - timedelta(days=30), exptime=60), 9000)
    dark, _star = rows(plan_of(tmp_path, darks=(9100, 9200, 9300)))
    assert dark.leak and dark.old_leak


def test_an_offset_only_one_side_has_is_not_compared(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(), bias=(100,), exp=1.0)
    for i in range(3):
        level(synth.frame(os.path.join(src, "DARK", f"D{i}.fits"), "dark", T0 + timedelta(minutes=i), exptime=1.0,
                          extra={"OFFSET": 50}), 500)
    dark, _star = rows(ingest.scan(src, lib))
    assert not dark.leak and dark.dark_checks[0][0] == "level not checked"


def test_each_gain_of_a_mixed_set_is_judged_by_itself(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(), bias=(501,))
    for i, (gain, v) in enumerate(((0, 501), (0, 501), (0, 501), (100, 20000), (100, 20000))):
        level(synth.frame(os.path.join(src, "DARK", f"D{i}.fits"), "dark", T0 + timedelta(minutes=i), exptime=60, gain=gain), v)
    dark, star = rows(ingest.scan(src, lib))
    assert dark.leak and star.dark_checks[0][0] == "⚠ light in the darks"       # the lights are at gain 100


def test_a_leak_at_another_gain_is_not_the_targets(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(501, 501), bias=(501,))
    for i in range(2):
        level(synth.frame(os.path.join(src, "DARK", f"G{i}.fits"), "dark", T0 + timedelta(minutes=i), exptime=60, gain=0), 20000)
    level(synth.frame(os.path.join(src, "BIAS", "G.fits"), "bias", T0, exptime=0.0001, gain=0), 501)
    dark, star = rows(ingest.scan(src, lib))
    assert dark.leak and star.dark_checks[0][0].startswith("✔")


def test_floating_point_darks_are_said_not_checked(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(501, 501))
    for i in range(2):
        with fits.open(os.path.join(src, "DARK", f"D_{i}.fits"), mode="update") as h:
            h[0].data = np.full(h[0].data.shape, 0.31, dtype=np.float32)
    dark, _star = rows(ingest.scan(src, lib))
    assert not dark.leak and dark.dark_checks[0][0] == "level not checked"


def test_ticks_read_no_picture(tmp_path, monkeypatch):
    """The window checks the darks again at every tick, on its own thread: the scan has read all it needs."""
    lib = str(tmp_path / "W")
    level(synth.frame(os.path.join(lib, "Darks", "60 Sec", "old.fits"), "dark", T0 - timedelta(days=1), exptime=60), 9000)
    level(synth.frame(os.path.join(lib, "Bias", "b.fits"), "bias", T0 - timedelta(days=1), exptime=0.0001), 501)
    plan = plan_of(tmp_path, darks=(501, 501, 501))
    dark, star = rows(plan)
    assert star.dark_checks[0][0].startswith("✔")

    def never(*_a, **_k):
        raise AssertionError("a picture was read")
    monkeypatch.setattr(ingest.fitsinfo, "picture_level", never)
    off = {id(g) for g in plan.groups if g.kind in ("darks", "bias")}
    ingest._dark_checks(plan, off, look=False)
    assert star.dark_checks[0][0] == "⚠ light in the darks"           # the library's set, with its light, is known


def test_the_scan_says_it_looks_and_the_button_says_both_counts(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(501, 501))
    said = []
    ingest.scan(src, lib, step=said.append)
    assert "Looking for light in the darks: set 1 of 1" in said


def test_without_a_bias_the_spread_within_the_set_gives_it_away(tmp_path):
    dark, _star = rows(plan_of(tmp_path, darks=(10258, 20000, 33603), bias=()))
    assert "within the set" in dark.leak


def test_without_a_bias_an_even_set_is_not_accused(tmp_path):
    dark, _star = rows(plan_of(tmp_path, darks=(900, 902, 901), bias=()))
    assert not dark.leak


def test_a_bias_at_another_gain_is_not_compared(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    night(src, darks=(900, 901, 902), bias=())
    level(synth.frame(os.path.join(src, "BIAS", "B.fits"), "bias", T0 + timedelta(hours=8), exptime=0.0001, gain=0), 200)
    dark, _star = rows(ingest.scan(src, lib))
    assert not dark.leak


def test_a_set_with_light_in_it_never_replaces_the_old_one_unasked(tmp_path):
    lib = str(tmp_path / "W")
    for i in range(2):
        synth.frame(os.path.join(lib, "Darks", "60 Sec", f"old_{i}.fits"), "dark", T0 - timedelta(days=30), exptime=60)
    dark, _star = rows(plan_of(tmp_path, darks=(10258, 20000, 33603)))
    assert dark.old_set and len(dark.frames) >= ingest.old_frames(dark)
    assert not ingest.replaces_quietly(dark)
    from tests.test_fable_110 import _state
    assert _state(dark) == "Asks before replacing"               # found at the 1.4.1 shoot: it said 'Replaces the old set'


def test_the_librarys_own_darks_are_looked_at_too(tmp_path):
    lib = str(tmp_path / "W")
    level(synth.frame(os.path.join(lib, "Darks", "60 Sec", "old.fits"), "dark", T0 - timedelta(days=1), exptime=60), 9000)
    level(synth.frame(os.path.join(lib, "Bias", "b.fits"), "bias", T0 - timedelta(days=1), exptime=0.0001), 501)
    src = str(tmp_path / "S")
    night(src, darks=(), bias=())
    star = next(g for g in ingest.scan(src, lib).groups if g.kind == "target")
    assert star.dark_checks[0][0] == "⚠ light in the darks"


def test_the_busy_bar_counts_copies_when_a_flat_goes_to_two_targets(tmp_path):
    src, lib = str(tmp_path / "S"), str(tmp_path / "W")
    os.makedirs(lib)
    for k, (name, ra) in enumerate((("V0350 Peg", 349.0), ("BL Cam", 56.0))):
        synth.frame(os.path.join(src, "LIGHT", f"{k}.fits"), "light", T0 + timedelta(hours=k), name, ra, 26.0, exptime=60)
    for i in range(3):
        synth.frame(os.path.join(src, "FLAT", f"F{i}.fits"), "flat", T0 + timedelta(hours=9, minutes=i), exptime=0.03)
    plan = ingest.scan(src, lib)
    files, copies = len(plan.ticked_unique()), len(plan.ticked())
    assert (files, copies) == (5, 8)
    said = []
    ingest.run(plan, said.append)
    assert any("copy 8 of 8" in w for w in said) and not any(": file " in w for w in said if w.startswith("Copying"))


def test_the_button_says_files_and_copies():
    import types

    from data_app import IngestPage
    said = {}
    page = types.SimpleNamespace(result=None, go_button=types.SimpleNamespace(configure=lambda text: said.update(t=text)),
                                 plan=types.SimpleNamespace(ticked_unique=lambda: [0] * 777, ticked=lambda: [0] * 877))
    IngestPage.copy_count(page)
    assert said["t"] == "Copy and verify (777 files, 877 copies)"
    page.plan.ticked = page.plan.ticked_unique
    IngestPage.copy_count(page)
    assert said["t"] == "Copy and verify (777 files)"


@pytest.mark.parametrize("old, green, words", [(501, "keep", "Keep the old one."), (9000, "replace", "The old one has it too")])
def test_the_question_before_a_leaky_set_replaces_one(tmp_path, monkeypatch, old, green, words):
    import types

    import data_app
    lib = str(tmp_path / "W")
    level(synth.frame(os.path.join(lib, "Darks", "60 Sec", "old.fits"), "dark", T0 - timedelta(days=30), exptime=60), old)
    plan = plan_of(tmp_path, darks=(10258, 20000, 33603))
    asked = {}

    def ask(_app, title, text, buttons, safe, green=None):
        asked.update(title=title, text=text, green=green)
        return "cancel"
    monkeypatch.setattr(data_app, "ask", ask)
    app = types.SimpleNamespace(probe=types.SimpleNamespace(now=lambda _p: None), set_status=lambda _t: None)
    data_app.IngestPage.go(types.SimpleNamespace(plan=plan, app=app, go_why=lambda: ""))
    assert asked["title"] == "Replace with darks that have light in them?"
    assert asked["green"] == green and words in asked["text"]
