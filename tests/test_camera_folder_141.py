"""1.4.1 (John, 22 Dec 2026): nights filed in a camera folder between the star and its nights (Variables\\HD219134\\MC\\
10Nov26) belong to the star, not to a target called MC; the same for BL Cam\\MC\\Lights, with no dated folder."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest

import catalogue
from tests.test_m3 import lights, write
from tests.test_m5 import app, needs_display  # noqa: F401  (app is a fixture)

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


# ---- found at the 1.4.1 shoot (23 Dec 2026) on the real library -----------------------------------------------------
def _series(path, star, folders):
    import json
    write(path, json.dumps({"version": 1, "meta": {"star_id": star}, "observations": [
        {"path": f"{d}\\Light_{i}.fit"} for d in folders for i in range(2)]}))


@pytest.mark.parametrize("moved", [False, True])
def test_two_stars_in_camera_folders_keep_their_own_series(root, moved):
    """MC/20Dec26/Lights is the end of both stars' paths: the 2MASS night was listed in the HD 219134 series too."""
    hd, tm = (os.path.join(root, "Variables", s, "MC") for s in ("HD219134", "2MASS J02481220+5052548"))
    for star in (hd, tm):
        lights(os.path.join(star, "30Nov26", "Lights"), 2, "x")
    base = r"X:\Old library\Variables" if moved else os.path.join(root, "Variables")
    sep = "\\" if moved else os.sep
    _series(os.path.join(hd, "Series", "HD.cvseries"), "HD 219134", [sep.join([base, "HD219134", "MC", "30Nov26", "Lights"])])
    _series(os.path.join(tm, "Series", "TM.cvseries"), "2MASS J02481220+5052548",
            [sep.join([base, "2MASS J02481220+5052548", "MC", "30Nov26", "Lights"])])
    cat = catalogue.read(root)
    assert {n.target: [s.name for s in n.series] for n in cat.nights} == \
        {"HD219134": ["HD.cvseries"], "2MASS J02481220+5052548": ["TM.cvseries"]}


def test_tail():
    assert catalogue.tail(r"W:\Variables\HD219134\MC\20Dec26\Lights") == "hd219134/mc/20dec26/lights"
    assert catalogue.tail("W:/Variables/HD219134/20Dec26/Lights") == "hd219134/20dec26/lights"
    assert catalogue.tail("W:/Variables/BL Cam/MC/Lights") == "bl cam/mc/lights"
    assert catalogue.tail("MC/20Dec26/Lights") == "mc/20dec26/lights"
    assert catalogue.tail("W:/Variables/StarA/MC/20Dec26/Defocus/Lights") == "stara/mc/20dec26/defocus/lights"
    assert catalogue.tail("W:/Variables/StarA/20Dec26/Defocus/Lights") == "stara/20dec26/defocus/lights"
    assert catalogue.tail("W:/Variables/HD219134/20Dec26") == "variables/hd219134/20dec26"


def test_a_test_frame_first_is_not_the_nights_exposure(root, monkeypatch):
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=120)
    lights(d, 4, "b", when=T0 + timedelta(minutes=5), exptime=60)
    n, = catalogue.read(root).nights
    assert n.exptime == 60 and catalogue.lights_words(n) == "5, mostly 60 s"
    assert catalogue.exposure_words(n) == "4 × 60 s, 1 × 120 s"
    monkeypatch.setattr(catalogue, "_exposures", lambda *_a: pytest.fail("read again, not kept"))
    n, = catalogue.read(root).nights
    assert catalogue.lights_words(n) == "5, mostly 60 s"


def test_a_sweep_is_mixed_and_a_plain_night_reads_no_more_headers(root, monkeypatch):
    v = os.path.join(root, "Variables")
    for i, e in enumerate((5, 10, 30, 60)):
        lights(os.path.join(v, "Sweep", "30Nov26", "Lights"), 2, f"s{i}", when=T0 + timedelta(minutes=9 * i), exptime=e)
    n, = catalogue.read(root).nights
    assert catalogue.lights_words(n) == "8, mixed exposures"
    lights(os.path.join(v, "Plain", "30Nov26", "Lights"), 3, "p")
    monkeypatch.setattr(catalogue, "_exposures", lambda *_a: pytest.fail("a plain night needs only two headers"))
    plain = next(x for x in catalogue.read(root).nights if x.target == "Plain")
    assert catalogue.lights_words(plain) == "3 × 0.75 s" and not catalogue.exposure_words(plain)


def test_counting_exposures_can_be_called_off(root):
    import threading
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=120)
    lights(d, 2, "b", when=T0 + timedelta(minutes=5), exptime=60)
    off = threading.Event()
    off.set()
    assert catalogue._exposures(d, sorted(os.listdir(d)), off) is None


def _night_of(root, star="HD219134"):
    return next(n for n in catalogue.read(root).nights if n.target == star)


def test_measured_exposures_are_one_exposure(root):
    """Fable M1: 59.995 … 60.004 is a 60 s night, not ten exposures; a test frame among them is still told."""
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    for i in range(10):
        lights(d, 1, f"a{i}", when=T0 + timedelta(minutes=i), exptime=59.995 + i / 1000)
    n = _night_of(root)
    assert not n.exposures and catalogue.lights_words(n) == "10 × 59.995 s"
    lights(d, 1, "0", when=T0 - timedelta(minutes=5), exptime=5)
    n = _night_of(root)
    assert n.exposures == [[60.0, 10], [5.0, 1]] and catalogue.lights_words(n) == "11, mostly 60 s"


def test_nonsense_exposures_are_left_out(root):
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=0)
    lights(d, 3, "b", when=T0 + timedelta(minutes=5), exptime=60)
    n = _night_of(root)
    assert n.exptime == 60 and not n.exposures and catalogue.lights_words(n) == "4 × 60 s"
    for bad in (float("nan"), float("inf"), 0, -1, None, "x"):
        assert catalogue._exposure(bad) is None


def test_a_tie_is_mixed_and_the_csv_says_so(root, tmp_path):
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 2, "a", exptime=120)
    lights(d, 2, "b", when=T0 + timedelta(minutes=5), exptime=60)
    n = _night_of(root)
    assert catalogue.lights_words(n) == "4, mixed exposures"
    p = str(tmp_path / "x.csv")
    catalogue._write_csv(p, [n])
    assert "60 (mixed)" in open(p, encoding="utf-8-sig").read()


def test_lights_filed_inside_with_their_own_exposure(root):
    """Fable m2: '6 + 3 × 300 s' was said of 6 × 300 s and three test frames of 5 s."""
    night = os.path.join(root, "Variables", "HD219134", "30Nov26")
    lights(os.path.join(night, "Lights"), 6, "a", exptime=300)
    lights(os.path.join(night, "Lights post-flip"), 2, "b", when=T0 + timedelta(hours=1), exptime=300)
    assert catalogue.lights_words(_night_of(root)) == "6 + 2 × 300 s"
    lights(os.path.join(night, "Defocus Test"), 3, "c", when=T0 + timedelta(hours=2), exptime=5)
    n = _night_of(root)
    assert catalogue.lights_words(n) == "6 × 300 s (+ 5)"
    catalogue._write_csv(os.path.join(root, "x.csv"), [n])
    assert "300 (mixed)" in open(os.path.join(root, "x.csv"), encoding="utf-8-sig").read()
    lights(os.path.join(night, "Lights"), 1, "0", when=T0 - timedelta(minutes=5), exptime=20)
    assert catalogue.lights_words(_night_of(root)) == "7, mostly 300 s (+ 5)"


def test_an_older_cache_is_counted_once_and_a_cancel_keeps_nothing(root, monkeypatch):
    import json
    import threading
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=120)
    lights(d, 4, "b", when=T0 + timedelta(minutes=5), exptime=60)
    catalogue.read(root)
    p = catalogue._cache_path()
    c = json.load(open(p, encoding="utf-8"))
    for e in c["lights"].values():
        assert e.pop("exps")
    json.dump(c, open(p, "w", encoding="utf-8"))                 # as 1.4.0 left it
    real, calls, off = catalogue._exposures, [], threading.Event()

    def counted(*a):
        calls.append(1)
        return real(*a)
    monkeypatch.setattr(catalogue, "_exposures", lambda *a: off.set() or real(*a))
    assert catalogue.read(root, None, off) is None               # called off in the middle of the count
    assert "exps" not in next(iter(json.load(open(p, encoding="utf-8"))["lights"].values()))
    monkeypatch.setattr(catalogue, "_exposures", counted)
    for _ in range(2):
        assert catalogue.lights_words(_night_of(root)) == "5, mostly 60 s"
    assert len(calls) == 1


def test_a_count_that_fails_still_lists_the_night(root, monkeypatch):
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=120)
    lights(d, 2, "b", when=T0 + timedelta(minutes=5), exptime=60)
    monkeypatch.setattr(catalogue, "_exposures", lambda *_a: 1 / 0)
    assert catalogue.lights_words(_night_of(root)) == "3 × 120 s"


@needs_display
def test_the_nights_page_lists_a_mixed_nights_exposures(app, root):  # noqa: F811
    import settings
    from data_app import PAGES
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=120)
    lights(d, 4, "b", when=T0 + timedelta(minutes=5), exptime=60)
    app.prefs["library"] = root
    settings.save(app.prefs)
    app.show_page(PAGES.index("Catalog"))
    assert app.jobs.wait(60)
    app.update()
    cp = app.catalogue_page
    cp.show_night(cp.cat.nights[0])
    app.update()
    words = cp.text.get("1.0", "end")
    assert "5, mostly 60 s" in words and "4 × 60 s, 1 × 120 s" in words


def test_a_drive_that_drops_out_is_counted_again(root, monkeypatch):
    """Fable R4: '10 × 120 s' was kept for good when only the first header could be read during the count."""
    import fitsinfo
    d = os.path.join(root, "Variables", "HD219134", "30Nov26", "Lights")
    lights(d, 1, "a", exptime=120)
    lights(d, 9, "b", when=T0 + timedelta(minutes=5), exptime=60)
    real, reads, said = catalogue._exposures, [], []

    def dropping(folder, names, cancel=None, step=None):
        head = fitsinfo.read_header

        def gone(p):
            reads.append(p)
            if len(reads) > 1:
                raise OSError("the drive is gone")
            return head(p)
        with monkeypatch.context() as m:
            m.setattr(fitsinfo, "read_header", gone)
            return real(folder, names, cancel, step)
    monkeypatch.setattr(catalogue, "_exposures", dropping)
    catalogue.read(root)
    monkeypatch.setattr(catalogue, "_exposures", real)
    n, = catalogue.read(root, said.append).nights
    assert catalogue.lights_words(n) == "10, mostly 60 s"
    assert "Reading the exposures of 30Nov26: 1 of 10" in said


@needs_display
def test_measured_lights_find_their_darks(app, root):  # noqa: F811
    from types import SimpleNamespace
    lights(os.path.join(root, "Darks", "60 Sec"), 2, "d", kind="dark", prefix="Dark", exptime=60)
    cp = app.catalogue_page
    cp.cat = catalogue.Catalogue(library=root)
    assert cp._darks(SimpleNamespace(exptime=59.995))[1].startswith("60 Sec")
    assert cp._darks(SimpleNamespace(exptime=30)) is None
