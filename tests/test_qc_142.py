"""1.4.2: the quality check's field drift, wandering header pointing (#12), shapes measured on cloud (#14), LCO frames (#15)."""
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from astropy.io import fits

import qc
from tests import lco_sample

T0 = datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)
NY, NX = 400, 600
RNG = np.random.default_rng(5)
XY = np.c_[RNG.uniform(-100, 700, 90), RNG.uniform(-100, 500, 90)]
FLUX = 10 ** RNG.uniform(3.8, 5.2, 90)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))


def no_simbad(_n):
    return qc.NO_ANSWER


def sky(dx=0.0, dy=0.0, dim=0.0, turn=False, elong=1.0, seed=0, shape=(NY, NX), level=800.0):
    rng = np.random.default_rng(seed)
    img = np.full(shape, level)
    for (x, y), f in zip(XY, FLUX * 10 ** (-0.4 * dim)):
        x, y = (shape[1] - 1 - x, shape[0] - 1 - y) if turn else (x, y)
        x, y = x + dx, y + dy
        if not (-9 < x < shape[1] + 9 and -9 < y < shape[0] + 9):
            continue
        x0, x1, y0, y1 = max(int(x) - 12, 0), int(x) + 13, max(int(y) - 12, 0), int(y) + 13
        yy, xx = np.mgrid[y0:min(y1, shape[0]), x0:min(x1, shape[1])]
        sx = 1.3 * elong
        img[y0:y1, x0:x1] += f / (2 * np.pi * sx * 1.3) * np.exp(-0.5 * (((xx - x) / sx) ** 2 + ((yy - y) / 1.3) ** 2))
    return np.clip(rng.poisson(img), 0, 65535).astype(np.uint16)


def night(tmp_path, n=40, move=lambda i: (0, 0), hdr=lambda i: {}, step_s=60, **per):
    out = []
    for i in range(n):
        dx, dy = move(i)
        data = sky(dx, dy, seed=i, **{k: v(i) for k, v in per.items()})
        h = fits.Header()
        for k, v in {"IMAGETYP": "Light", "EXPTIME": 30.0, "INSTRUME": "X", "XPIXSZ": 3.76, "FOCALLEN": 776.0, "OBJECT": "T",
                     "DATE-OBS": (T0 + timedelta(seconds=step_s * i)).strftime("%Y-%m-%dT%H:%M:%S"), **hdr(i)}.items():
            h[k] = v
        p = str(tmp_path / f"L{i:03d}.fit")
        fits.PrimaryHDU(data, h).writeto(p, overwrite=True)
        out.append(p)
    return out


def words(r, what):
    return dict(r["checks"])[what]


def test_a_steady_field_is_said_to_hold(tmp_path):
    r = qc.check(night(tmp_path, move=lambda i: ((i % 3) * 1.5, -(i % 2))), "T", {}, ask=no_simbad)
    assert r["verdict"] == qc.OK and words(r, "Field position").startswith("Held within")


def test_a_drift_is_found_with_its_start_and_makes_the_night_marginal(tmp_path):
    """20 Dec 2026: steady for a third of the run, then 200 px away, stars round all the way."""
    r = qc.check(night(tmp_path, move=lambda i: (max(0, i - 14) * 7.0, max(0, i - 14) * 4.0)), "T", {"qc_drift_px": 100}, ask=no_simbad)
    d, = r["field"]["drifts"]
    assert r["verdict"] == qc.MARGINAL and abs(d["px"] - 25 * np.hypot(7, 4)) < 12
    assert 12 <= d["from_index"] <= 16 and d["to_index"] >= 38
    assert "field drifted" in r["summary"] and "Worth reducing." not in r["summary"]
    assert "Drifted" in words(r, "Field position")
    r = qc.check([f["_path"] for f in r["frames"]], "T", {}, ask=no_simbad)
    assert r["verdict"] == qc.OK and not any("drifted" in n for n in r["notes"])   # an ordinary night's slow creep: said on
    assert "under the limit (250 px)" in words(r, "Field position")                # its line only, no reason to skip it


def test_a_drift_longer_than_the_field_is_followed(tmp_path):
    def far(i):
        return (-i * 9.0, 0.0)
    r = qc.check(night(tmp_path, n=36, move=far), "T", {}, ask=no_simbad)
    assert abs(r["field"]["drifts"][0]["px"] - 35 * 9) < 25


def test_a_flip_and_a_recenter_are_not_drift(tmp_path):
    r = qc.check(night(tmp_path, turn=lambda i: i >= 20, move=lambda i: (30, 12) if i >= 20 else (0, 0)), "T", {}, ask=no_simbad)
    assert not r["field"]["drifts"] and "meridian flip" in words(r, "Field position")
    r = qc.check(night(tmp_path, move=lambda i: (90, 0) if i >= 20 else (0, 0)), "T", {}, ask=no_simbad)
    assert not r["field"]["drifts"] and any("a recenter" in n for n in r["notes"])


def test_cloud_in_the_middle_does_not_break_the_field(tmp_path):
    r = qc.check(night(tmp_path, dim=lambda i: 7.0 if 15 <= i < 20 else 0.0), "T", {}, ask=no_simbad)
    assert not r["field"]["drifts"] and r["n_cloud"] == 5


def known(_n):
    return (348.3, 57.17, 0.0, 0.0)


def test_pointing_that_wanders_while_the_stars_hold_is_not_believed(tmp_path):
    """19 Dec 2026: the headers wander 25′, the field moves under 1′."""
    r = qc.check(night(tmp_path, hdr=lambda i: {"RA": 348.7 + 0.013 * i, "DEC": 57.29 - 0.0076 * i}), "HD 219134", {}, ask=known)
    assert any("can't be relied on" in n for n in r["notes"]) and not any("beyond" in n or "may be off" in n for n in r["notes"])
    assert "can't be relied on" in words(r, "Target on the frame") and r["verdict"] == qc.OK


def test_small_guiding_jumps_do_not_hide_wandering_pointing(tmp_path):
    """The real 19 Dec night also jumped twice, by 32 and 63 px."""
    r = qc.check(night(tmp_path, hdr=lambda i: {"RA": 348.7 + 0.013 * i, "DEC": 57.29 - 0.0076 * i},
                       move=lambda i: (40, 0) if i >= 25 else (0, 0)), "HD 219134", {}, ask=known)
    assert any("can't be relied on" in n for n in r["notes"]) and any("guiding jump" in n for n in r["notes"])


def test_the_headline_never_contradicts_the_note(tmp_path):
    r = qc.check(night(tmp_path, hdr=lambda i: {"RA": 350.0, "DEC": 57.17}), "HD 219134", {}, ask=known)
    assert r["target_may_be_off"] and r["verdict"] == qc.MARGINAL
    assert r["summary"] == ("Clear all run, but the target may be off the frames. Look at one frame before reducing.")


def test_shapes_under_cloud_are_left_out(tmp_path):
    """TOI-4014.01, 19 Dec 2026: 8 'stretched' frames and a 'grown' one were all cloud."""
    r = qc.check(night(tmp_path, dim=lambda i: 6.5 if 10 <= i < 18 else 0.0, elong=lambda i: 3.0 if 10 <= i < 18 else 1.0),
                 "T", {}, ask=no_simbad)
    assert r["n_cloud"] == 8 and not any("Stretched" in n or "Stars grew" in n for n in r["notes"])
    assert "round stars" in words(r, "Star shape")
    assert all(f["elongation"] is None and f["hfr"] is None for f in r["frames"] if f["cloud"])
    r = qc.check(night(tmp_path, elong=lambda i: 2.5 if i < 6 else 1.0), "T", {}, ask=no_simbad)
    assert any(n.startswith("Stretched stars on 6 frames") for n in r["notes"])   # real ones still are


def test_a_shape_measured_on_noise_is_no_shape():
    assert qc._shape([{"elong": 1.1}] * 2) is None and qc._shape([{"elong": 88.0}] * 9) is None
    assert qc._shape([{"elong": 1.2}] * 5) == pytest.approx(1.2)


def test_an_lco_run_is_checked(tmp_path):
    paths = []
    for i in range(8):
        p = str(tmp_path / f"elp0m414-sq31-20261219-{210 + i:04d}-e00.fits.fz")
        h = fits.Header()
        for k, v in lco_sample.header(TRIMSEC=f"[1:{NX},1:{NY}]").items():
            h[k] = v
        h["DATE-OBS"] = f"2026-12-20T02:2{i}:00"
        data = np.full((NY + 30, NX + 20), 60000, np.uint16)                       # a strip that would ruin the sky
        data[:NY, :NX] = sky(seed=i)
        fits.HDUList([fits.PrimaryHDU(), fits.CompImageHDU(data, h, name="SCI")]).writeto(p)
        paths.append(p)
    assert qc.light_files([str(tmp_path)]) == paths
    r = qc.check(paths, "TOI-1469", {}, ask=known)
    assert r["verdict"] == qc.OK and r["n_frames"] == 8 and not r["skipped"]
    assert r["frames"][0]["sky_adu"] == pytest.approx(800, rel=0.05)


def test_a_1m_raw_frame_in_pieces_is_not_checked(tmp_path):
    p = lco_sample.write(str(tmp_path / "lsc1m005-fa15-e00.fits.fz"), pieces=4)
    with pytest.raises(qc.NotChecked):
        qc.check([p], "T", {}, ask=no_simbad)


# ---- Fable's review of 1.4.2 --------------------------------------------------------------------------------------------
def moves(track, limit=50.0, bad=()):
    """field_moves on bare star lists: the field at track(i)."""
    fr = []
    for i in range(100):
        dx, dy = track(i)
        xy = np.random.default_rng(1000 + i).uniform(0, 4000, (40, 2)) if i in bad else XY[:40] * 5 + (dx, dy)
        fr.append({"stars": [{"x": x, "y": y, "sat": False} for x, y in xy], "shape": (4000, 6000), "scale": 0.27,
                   "time": T0 + timedelta(minutes=i)})
    return qc.field_moves(fr, limit)


def test_d142_4_a_field_walking_away_in_steps_is_a_drift():
    m = moves(lambda i: (40.0 * (i // 6), 0.0))
    d, = m["drifts"]
    assert d["steps"] >= 10 and d["px"] > 550 and not [j for j in m["jumps"] if j["kind"] == "recenter"]
    assert not moves(lambda i: ((40.0, 0.0) if i // 5 % 2 else (0.0, 0.0)))["drifts"]        # dithering comes back
    one = moves(lambda i: (600.0, 0.0) if i >= 50 else (0.0, 0.0))
    assert not one["drifts"] and [j["kind"] for j in one["jumps"]] == ["recenter"]


def test_d142_4_dithering_is_one_note(tmp_path):
    r = qc.check(night(tmp_path, move=lambda i: (40, 0) if i // 5 % 2 else (0, 0)), "T", {}, ask=no_simbad)
    assert sum("moved at once" in n for n in r["notes"]) == 1 and r["verdict"] == qc.OK
    assert "apart from 7 jumps" in words(r, "Field position")


def test_d142_5_a_bad_first_frame_does_not_hold_up_the_night():
    m = moves(lambda i: (0.0, 0.0), bad=(0,))
    assert m["judged"] >= 96 and not m["drifts"] and not m["jumps"]


@pytest.mark.parametrize("more, want", [
    (dict(n_cloud=30, cloud_pct=30.0), "Cloud came and went"), (dict(n_over=30), "linear limit on 30"),
    (dict(clouds_judged=False), "could not be judged"), (dict(n_cloud_judged=40), "only 40 of 100")])
def test_d142_3_the_headline_always_says_the_target_may_be_off(more, want):
    res = dict(n_frames=100, n_cloud=0, n_usable=70, cloud_pct=0.0, n_off=0, n_over=0, clouds_judged=True, starless=False,
               n_cloud_judged=100, verdict=qc.MARGINAL, limits=qc.limits({}), target_may_be_off=True, field={"drifts": []})
    res.update(more)
    s = qc.summary(res, [], [])
    assert want in s and "the target may be off the frames" in s and "Worth reducing" not in s


def test_d142_6_a_shape_that_cannot_be_told_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(qc, "SHAPE_STARS", 1000)
    r = qc.check(night(tmp_path, n=6), "T", {}, ask=no_simbad)
    assert words(r, "Star shape").startswith("Not judged")


def test_d142_9_a_field_moved_right_away_does_not_end_the_measuring():
    far = lambda i: (0.0, 0.0) if i < 50 else (90000.0 + 5.0 * (i - 50), 0.0)            # noqa: E731
    other = np.random.default_rng(77).uniform(0, 4000, (40, 2))
    fr = []
    for i in range(100):
        xy = XY[:40] * 5 if i < 50 else other + (far(i)[0] - 90000.0, 0.0)
        fr.append({"stars": [{"x": x, "y": y, "sat": False} for x, y in xy], "shape": (4000, 6000), "scale": 0.27,
                   "time": T0 + timedelta(minutes=i)})
    m = qc.field_moves(fr, 50.0)
    assert m["judged"] >= 94 and [j["kind"] for j in m["jumps"]] == ["moved"]
    assert m["drifts"] and abs(m["drifts"][0]["px"] - 220) < 20


def test_d142_9_10_clouds_are_waited_out_and_the_field_picked_up_again():
    m = moves(lambda i: (2.0 * i, 0.0), bad=tuple(range(30, 55)))
    d, = m["drifts"]
    assert abs(d["px"] - 198) < 12 and not m["jumps"]                          # the drift is followed across the cloud
    m = moves(lambda i: (0.0, 0.0), bad=(1, 2, 3, 4))
    assert m["at"][0] is not None and m["judged"] == 96 and not m["jumps"]      # a good first frame is not thrown away


def test_d142_15_quick_dithers_are_no_drift():
    for every in (2, 3, 5):
        for size in (40.0, 80.0, 150.0):
            sq = [(0, 0), (size, 0), (size, size), (0, size)]
            m = moves(lambda i: sq[i // every % 4])
            assert not m["drifts"], (every, size)


def test_d142_17_marks_that_stay_on_the_chip_under_cloud_are_no_new_field():
    """5a: a drift across cloud frames whose only 'stars' are defects at fixed places."""
    fixed = np.random.default_rng(3).uniform(0, 4000, (12, 2))
    fr = []
    for i in range(100):
        xy = fixed if 40 <= i < 52 else XY[:40] * 5 + (1.0 * i, 0.0)
        fr.append({"stars": [{"x": x, "y": y, "sat": False} for x, y in xy], "shape": (4000, 6000), "scale": 0.27,
                   "time": T0 + timedelta(minutes=i)})
    m = qc.field_moves(fr, 50.0)
    assert not m["jumps"] and len(m["drifts"]) == 1 and m["drifts"][0]["px"] > 85 and m["judged"] == 88


def test_d142_17_cloud_over_a_solved_flip():
    fr = []
    for i in range(100):
        cloud = 45 <= i < 55
        xy = np.random.default_rng(i).uniform(0, 4000, (12, 2)) if cloud else XY[:40] * 5 if i < 50 else 4000 - XY[:40] * 5
        fr.append({"stars": [{"x": x, "y": y, "sat": False} for x, y in xy], "shape": (4000, 6000), "scale": 0.27,
                   "time": T0 + timedelta(minutes=i), "rotation": 10.0 if i < 50 else 190.0})
    m = qc.field_moves(fr, 50.0)
    assert not m["drifts"] and [j["kind"] for j in m["jumps"]] == ["flip"]


def test_d142_18_noise_is_no_field():
    rng = np.random.default_rng(8)
    judged = 0
    for _k in range(15):
        fr = [{"stars": [{"x": x * 1900, "y": y * 1100, "sat": False} for x, y in rng.random((15, 2))], "shape": (1100, 1900),
               "scale": 1.0, "time": T0 + timedelta(minutes=i)} for i in range(40)]
        m = qc.field_moves(fr, 50.0)
        judged += m["judged"] >= 10
        assert not m["drifts"] and not [j for j in m["jumps"] if j["kind"] == "moved"]
    assert judged == 0


def fields(which, turn=None):
    """field_moves on frames each showing one of several star fields: which(i) -> stars."""
    fr = [{"stars": [{"x": x, "y": y, "sat": False} for x, y in which(i)], "shape": (4000, 6000), "scale": 0.27,
           "time": T0 + timedelta(minutes=i), **({"rotation": turn(i)} if turn else {})} for i in range(100)]
    return qc.field_moves(fr, 50.0)


A = np.random.default_rng(1).uniform(0, 4000, (40, 2))
B = np.random.default_rng(2).uniform(0, 4000, (40, 2))
MARKS = np.random.default_rng(3).uniform(0, 4000, (12, 2))


@pytest.mark.parametrize("a, b", [(30, 30), (30, 12), (30, 60)])
def test_d142_21_there_and_back_is_said_and_both_fields_are_measured(a, b):
    m = fields(lambda i: B if a <= i < a + b else A)
    assert m["judged"] >= 100 - 6 and [j["kind"] for j in m["jumps"]] == ["moved", "moved"] and not m["drifts"]


@pytest.mark.parametrize("a, b", [(0, 20), (70, 100), (40, 60)])
def test_d142_22_marks_on_the_chip_are_never_a_field(a, b):
    m = fields(lambda i: MARKS if a <= i < b else A)
    assert not m["jumps"] and not m["drifts"] and 0 <= 100 - (b - a) - m["judged"] <= 6   # a new field is tried after six frames


def test_a_pause_in_shooting_is_no_drift(tmp_path):
    """21 Dec 2026: the field crept, the run paused nine minutes, and the telescope was recentered."""
    paths = night(tmp_path, move=lambda i: (3.0 * min(i, 10), 0) if i < 20 else (120, 0), hdr=lambda i: {
        "DATE-OBS": (T0 + timedelta(minutes=i + (9 if i >= 20 else 0))).strftime("%Y-%m-%dT%H:%M:%S")})
    r = qc.check(paths, "T", {"qc_drift_px": 100}, ask=no_simbad)
    assert r["verdict"] == qc.OK and any("moved 90 px" in n for n in r["notes"])


@pytest.mark.parametrize("a, b", [(15, 40), (40, 15), (40, 19), (12, 40)])
def test_d142_24_fields_of_very_different_richness_are_both_kept(a, b):
    m = fields(lambda i: (A[:a] if i < 50 else B[:b]) + 0.4 * (i % 2))
    assert m["judged"] >= 94 and [j["kind"] for j in m["jumps"]] == ["moved"]


def test_d142_25_a_drift_that_goes_on_through_a_pause_is_one_drift():
    fr = []
    for i in range(100):
        t = i + (30 if i >= 50 else 0)
        fr.append({"stars": [{"x": x, "y": y, "sat": False} for x, y in A + (3.0 * t, 0.0)], "shape": (4000, 6000),
                   "scale": 0.27, "time": T0 + timedelta(minutes=t)})
    m = qc.field_moves(fr, 50.0)
    assert not m["jumps"] and len(m["drifts"]) == 1 and abs(m["drifts"][0]["px"] - 380) < 20
