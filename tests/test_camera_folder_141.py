"""1.4.1 (John, 22 Dec 2026): nights filed in a camera folder between the star and its nights (Variables\\HD219134\\MC\\
10Nov26) belong to the star, not to a target called MC; the same for BL Cam\\MC\\Lights, with no dated folder."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest

import catalogue
from tests.test_m3 import lights, write

T0 = datetime(2026, 12, 1, 2, 0, 0)          # UTC: the night of 30 Nov 2026 at the site


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    return str(tmp_path / "W")


def _targets(root):
    return {n.rel.replace(os.sep, "/"): n.target for n in catalogue.read(root).nights}


@pytest.mark.parametrize("cam", ["MC", "MM", "mc"])
def test_a_dated_night_in_a_camera_folder_is_the_stars(root, cam):
    star = os.path.join(root, "Variables", "HD219134")
    lights(os.path.join(star, cam, "30Nov26", "Lights"), 2, "Wrong Name")
    lights(os.path.join(star, "1Dec26", "Lights"), 2, "HD 219134", when=T0 + timedelta(days=1))
    cat = catalogue.read(root)
    assert sorted(n.rel.replace(os.sep, "/") for n in cat.nights) == \
        sorted([f"Variables/HD219134/{cam}/30Nov26", "Variables/HD219134/1Dec26"])
    assert {(n.target, n.key) for n in cat.nights} == {("HD219134", "hd219134")}      # one star, both cameras


def test_undated_lights_in_a_camera_folder_take_the_stars_folder_name(root):
    lights(os.path.join(root, "Variables", "BL Cam", "MC", "Lights"), 2, "BLCam field")
    assert _targets(root) == {"Variables/BL Cam/MC": "BL Cam"}


def test_the_folders_date_is_still_dropped(root):
    lights(os.path.join(root, "Exoplanet", "TrES-1b_20261130", "MC"), 2, "x")
    assert _targets(root) == {"Exoplanet/TrES-1b_20261130/MC": "TrES-1b"}


def test_a_target_folder_named_mc_is_a_target(root):
    lights(os.path.join(root, "Variables", "MC", "30Nov26", "Lights"), 2, "x")
    assert _targets(root) == {"Variables/MC/30Nov26": "MC"}


def test_a_name_holding_mc_is_not_a_camera_folder(root):
    lights(os.path.join(root, "Variables", "Group", "MC Tau", "30Nov26", "Lights"), 2, "x")
    assert _targets(root) == {"Variables/Group/MC Tau/30Nov26": "MC Tau"}


def test_loose_frames_in_a_camera_folder_take_in_no_night(root):
    """As a stray in the target folder itself: it stays beside the nights, and hosts none of them."""
    cam = os.path.join(root, "Variables", "HD219134", "MC")
    lights(cam, 3, "HD 219134")
    lights(os.path.join(cam, "Defocus Test"), 2, "HD 219134")
    lights(os.path.join(cam, "30Nov26", "Lights"), 2, "HD 219134")
    cat = catalogue.read(root)
    by = {n.rel.replace(os.sep, "/"): n for n in cat.nights}
    assert len(by) == 3 and "Variables/HD219134/MC/Defocus Test" in by
    assert not by["Variables/HD219134/MC"].extra
    assert not by["Variables/HD219134/MC/30Nov26"].extra
    assert by["Variables/HD219134/MC"].target == by["Variables/HD219134/MC/30Nov26"].target == "HD219134"


def test_its_series_file_and_results_are_found(root):
    cam = os.path.join(root, "Variables", "HD219134", "MC")
    lights(os.path.join(cam, "30Nov26", "Lights"), 2, "HD 219134")
    write(os.path.join(cam, "30Nov26", "Output", "AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P.txt"), "#\n")
    write(os.path.join(cam, "Series", "HD_219134.cvseries"),
          '{"meta": {"star_id": "HD 219134"}, "observations": [{"path": "W:/Variables/HD219134/MC/30Nov26/Lights/a.fit"}]}')
    n, = catalogue.read(root).nights
    assert [s.star for s in n.series] == ["HD 219134"]
    assert "AAVSO report" in catalogue.result_kinds(n)


def test_only_right_under_the_target_folder(root):
    """Deeper down, a folder named MC is read as any other: the frames' OBJECT names the star."""
    lights(os.path.join(root, "Variables", "HD219134", "30Nov26", "MC"), 2, "HD 219134 b")
    assert _targets(root) == {"Variables/HD219134/30Nov26/MC": "HD 219134 b"}


def test_the_same_night_with_both_cameras_is_two_rows_of_one_star(root):
    star = os.path.join(root, "Variables", "HD219134")
    for d in (os.path.join(star, "MC"), star):
        lights(os.path.join(d, "30Nov26", "Lights"), 2, "HD 219134")
        lights(os.path.join(d, "30Nov26", "Flats"), 1, "", kind="flat", prefix="Flat")
    cat = catalogue.read(root)
    assert len(cat.nights) == 2 and {n.key for n in cat.nights} == {"hd219134"}
    assert all(n.n_flats == 1 and not n.extra for n in cat.nights)


@pytest.mark.parametrize("sub", ["", "MC"])
def test_folders_not_read_are_listed_inside_a_camera_folder_too(root, sub):
    star = os.path.join(root, "Variables", "HD219134")
    lights(os.path.join(star, sub, "30Nov26", "Lights"), 2, "HD 219134")
    write(os.path.join(star, sub, "2Dec26", "a.fits.gz"), "x")
    write(os.path.join(star, sub, "Notes", "a.txt"), "x")
    write(os.path.join(star, sub, "Series", "a.txt"), "x")
    got = {os.path.relpath(p, os.path.join("Variables", "HD219134", sub)): why for p, why in catalogue.read(root).unread}
    assert got == {"2Dec26": "frames still zipped (.gz)", "Notes": "no frames in it"}
