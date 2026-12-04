"""Fixes from the Fable review of 1.0.0 (a655112..b1ca6bb, 3 Dec 2026): M1, S1-S7, N1-N9."""
import gzip
import os
import shutil
import zipfile
from datetime import datetime, timezone

import pytest

import fitsinfo
import ingest
from tests import synth
from tests.test_shots_100 import _mobs, delivery  # noqa: F401  (the MOBS delivery fixture)


def _gz(path):
    """path gzipped beside itself (path + '.gz'), the plain file removed."""
    with open(path, "rb") as fi, gzip.open(path + ".gz", "wb") as fo:
        fo.write(fi.read())
    os.remove(path)
    return path + ".gz"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    return tmp_path


# ---- M1: one damaged frame in the old set never stops the ingest ------------------------------------------------
def test_m1_damaged_frame_in_old_dark_set_is_passed_over(home):
    d = home / "Darks" / "60 Sec"
    d.mkdir(parents=True)
    a = synth.frame(str(d / "Old_0.fit"), "dark", datetime(2026, 9, 15, 3, 0), exptime=60)
    open(d / "Old_1.fit", "wb").close()                                   # zero bytes: the middle frame
    b = synth.frame(str(d / "Old_2.fit"), "dark", datetime(2026, 9, 15, 3, 2), exptime=60, seed=2)
    assert ingest.describe_old_set([a, str(d / "Old_1.fit"), b]) == "3 frames shot 14 Sep 2026"
    open(d / "Old_0.fit", "wb").close()
    open(d / "Old_2.fit", "wb").close()                                   # all damaged: the files' date, no crash
    assert ingest.describe_old_set([a, str(d / "Old_1.fit"), b]).startswith("3 frames shot ")


def test_m1_run_goes_on_past_a_damaged_old_dark(home):
    src, lib = str(home / "ssd"), str(home / "W")
    synth.ssd(src)
    os.makedirs(lib)
    plan0 = ingest.scan(src, lib, ask_vsx=lambda n: None)
    darks = next(g for g in plan0.groups if g.kind == "darks")
    os.makedirs(darks.folder)
    for i in range(len(darks.frames) + 2):
        synth.frame(os.path.join(darks.folder, f"Old_{i}.fit"), "dark", datetime(2026, 9, 15, 3, i), seed=50 + i,
                    exptime=darks.frames[0].exptime)
    open(os.path.join(darks.folder, f"Old_{(len(darks.frames) + 2) // 2}.fit"), "wb").close()
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    g = next(g for g in plan.groups if g.kind == "darks")
    assert g.old_set and "shot 14 Sep 2026" in ingest.describe_old_set(g.old_set)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert res.files_ok > 0 and not res.replace_problems
    bias = [x for x in plan.groups if x.kind == "bias"]
    assert all(os.listdir(x.folder) for x in bias)                        # the groups after it still copied


# ---- S1: gzipped darks/bias again replace nothing ---------------------------------------------------------------
def test_s1_same_gz_darks_again_replace_nothing(home):
    src, lib = home / "src", str(home / "W")
    os.makedirs(lib)
    for i in range(3):
        _gz(synth.frame(str(src / "Dark" / f"Dark_60.0s_{i:04d}.fit"), "dark", datetime(2026, 11, 30, 3, i),
                        exptime=60, seed=i))
    plan = ingest.scan(str(src), lib, ask_vsx=lambda n: None)
    res = ingest.run(plan, replace=set())
    assert not res.failed and res.files_ok == 3
    plan2 = ingest.scan(str(src), lib, ask_vsx=lambda n: None)
    g = next(g for g in plan2.groups if g.kind == "darks")
    assert g.old_set == []                                                # the same set: nothing to replace


# ---- S2: the 'old copy already in the library' check reads .gz lights -------------------------------------------
def test_s2_same_frame_reads_gz(home):
    p = synth.frame(str(home / "a" / "L.fit"), "light", datetime(2026, 11, 30, 3), "X", 10.0, 20.0)
    q = str(home / "b" / "L.fit")
    os.makedirs(os.path.dirname(q))
    shutil.copy(p, q)
    gz = _gz(p)
    assert ingest._same_frame(q, gz) and ingest._same_frame(gz, q)
    other = synth.frame(str(home / "c" / "L.fit"), "light", datetime(2026, 11, 30, 3), "X", 10.0, 20.0, seed=7)
    assert not ingest._same_frame(other, gz)


# ---- S3 / S4 / S5 / N8: the zip's working copy ------------------------------------------------------------------
def test_s3_damaged_zip_says_so_and_leaves_nothing(delivery, tmp_path):  # noqa: F811
    src, lib, lights, darks = delivery
    z = str(tmp_path / "bad.zip")
    name = os.path.basename(lights[0][0])
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(lights[0][0], name)
    data = bytearray(open(z, "rb").read())
    first = 30 + len(name.encode())                                       # the first entry's packed data starts here
    for k in range(first + 20, first + 200):                              # its data damaged, its header left whole
        data[k] ^= 0x5A
    open(z, "wb").write(bytes(data))
    plan = ingest.scan(z, lib, ask_vsx=lambda n: None)
    assert any(n.startswith("✖ The zip could not be unpacked") for n in plan.notes)
    assert not plan.groups
    assert not os.path.exists(ingest._unzip_base())


def test_s4_zlib_error_is_caught(monkeypatch, delivery, tmp_path):  # noqa: F811
    import zlib
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(lights[0][0], os.path.basename(lights[0][0]))

    def boom(*_a, **_k):
        raise zlib.error("Error -3 while decompressing data")
    monkeypatch.setattr(ingest, "unzip_source", boom)
    plan = ingest.scan(z, lib, ask_vsx=lambda n: None)
    assert any(n.startswith("✖ The zip could not be unpacked (error") for n in plan.notes)


def test_s3_cancelled_scan_after_unzip_removes_the_working_copy(delivery, tmp_path):  # noqa: F811
    import threading
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        for p, _b in lights:
            zf.write(p, os.path.basename(p))
    stop = threading.Event()

    def step(text):
        if text.startswith("Reading headers"):
            stop.set()
    plan = ingest.scan(z, lib, step=step, cancel=stop, ask_vsx=lambda n: None)
    assert "Scan called off." in plan.notes
    assert not os.path.exists(ingest._unzip_base())


def test_s3_folder_scan_removes_an_earlier_zip_copy(delivery, tmp_path):  # noqa: F811
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(lights[0][0], os.path.basename(lights[0][0]))
    plan = ingest.scan(z, lib, ask_vsx=lambda n: None)
    assert os.path.isdir(plan.unzipped)
    ingest.scan(src, lib, ask_vsx=lambda n: None)
    assert not os.path.exists(plan.unzipped)


def test_s5_entries_landing_on_one_name_both_arrive(delivery, tmp_path):  # noqa: F811
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(lights[0][0], "n1/frame.FITS.gz")
        zf.write(lights[1][0], "n1\\frame.FITS.gz")
        zf.write(lights[2][0], "n1/FRAME.FITS.gz")
        zf.writestr("/abs/evil.FITS.gz", b"x")
        zf.writestr("C:/win/evil2.FITS.gz", b"x")
    out = ingest.unzip_source(z)
    got = sorted(os.listdir(os.path.join(out, "n1")))
    assert len(got) == 3 and "frame (2).FITS.gz" in got
    for root, _d, files in os.walk(out):
        for f in files:
            assert ingest.inside(os.path.join(root, f), out)
    assert not os.path.exists("/abs/evil.FITS.gz")
    ingest.clear_unzipped()


def test_s5_no_room_refused_before_writing(delivery, tmp_path, monkeypatch):  # noqa: F811
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(lights[0][0], os.path.basename(lights[0][0]))
    monkeypatch.setattr(ingest.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10, 10, 10))
    plan = ingest.scan(z, lib, ask_vsx=lambda n: None)
    assert any("not enough room" in n for n in plan.notes)
    assert not os.path.exists(ingest._unzip_base())


def test_n8_each_window_has_its_own_working_copy(home, monkeypatch):
    a = ingest._unzip_base()
    monkeypatch.setattr(ingest.os, "getpid", lambda: 999999)
    assert ingest._unzip_base() != a
    top = os.path.dirname(a)
    live, dead = os.path.join(top, "1111"), os.path.join(top, "2222")
    os.makedirs(live)
    os.makedirs(dead)
    old = os.path.getmtime(live) - 3 * 86400                              # both left days ago
    os.utime(live, (old, old))
    os.utime(dead, (old, old))
    monkeypatch.setattr(ingest, "_pid_running", lambda pid: pid == 1111)
    ingest.clear_stale_unzipped()
    assert os.path.isdir(live)                                            # another open window's copy stays
    assert not os.path.exists(dead)                                       # one left by a crash goes


def test_n8_pid_running_answers_for_this_process():
    assert ingest._pid_running(os.getpid())
    assert not ingest._pid_running(0)


def test_n8_leftovers_of_a_failed_clear_are_never_read(delivery, tmp_path, monkeypatch):  # noqa: F811
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(lights[0][0], os.path.basename(lights[0][0]))
    stuck = os.path.join(ingest._unzip_base(), "d")
    os.makedirs(stuck)
    open(os.path.join(stuck, "left.FITS.gz"), "wb").close()
    monkeypatch.setattr(ingest, "clear_unzipped", lambda: None)            # Windows held a file open
    out = ingest.unzip_source(z)
    assert out != stuck and os.listdir(out) == [os.path.basename(lights[0][0])]


def test_s3_copy_error_and_app_start_exit_clear_the_working_copy(delivery, tmp_path, monkeypatch):  # noqa: F811
    import data_app
    calls = []

    class Fake:
        def mainloop(self):
            calls.append("loop")
    monkeypatch.setattr(data_app, "App", Fake)
    monkeypatch.setattr(data_app.ingest, "clear_stale_unzipped", lambda: calls.append("clear"))
    data_app.main()
    assert calls == ["clear", "loop", "clear"]


@pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")
def test_s3_copy_stopped_by_an_error_clears_the_working_copy(delivery, tmp_path):  # noqa: F811
    import tkinter as tk
    import data_app
    src, lib, lights, darks = delivery
    z = str(tmp_path / "d.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(lights[0][0], os.path.basename(lights[0][0]))
    app = data_app.App(testing=True)
    try:
        ip = app.ingest_page
        ip.plan = ingest.scan(z, lib, ask_vsx=lambda n: None)
        assert os.path.isdir(ip.plan.unzipped)
        ip.done(None, RuntimeError("disk gone"))
        assert not os.path.exists(ip.plan.unzipped)
        assert app.status_var.get().startswith("✖ Copying stopped")
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass


# ---- S6: X.FITS beside X.FITS.gz goes in once -------------------------------------------------------------------
def test_s6_unpacked_beside_gz_is_one_exposure(delivery):  # noqa: F811
    src, lib, lights, darks = delivery
    p, raw = lights[0]
    with open(p[:-3], "wb") as fh:
        fh.write(raw)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    g = next(g for g in plan.groups if g.kind == "target")
    assert g.count("light") == 4
    assert any("same exposure" in n for n in plan.notes)
    res = ingest.run(plan, replace=set())
    assert not res.failed
    assert len(os.listdir(os.path.join(g.folder, "Lights"))) == 4


def test_s6_same_name_other_content_both_kept(delivery):  # noqa: F811
    src, lib, lights, darks = delivery
    p, raw = lights[0]
    other = lights[1][1]
    with open(p[:-3], "wb") as fh:
        fh.write(other)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    g = next(g for g in plan.groups if g.kind == "target")
    assert g.count("light") == 5 and not any("same exposure" in n for n in plan.notes)


# ---- N3: a .gz whose trailer can't be trusted ------------------------------------------------------------------
def test_n3_multi_member_gz_is_not_cut_short(delivery):  # noqa: F811
    src, lib, lights, darks = delivery
    p, raw = lights[0]
    half = len(raw) // 2
    with open(p, "wb") as fh:                                             # two gzip members
        fh.write(gzip.compress(raw[:half]) + gzip.compress(raw[half:]))
    q, raw2 = lights[1]
    with open(q, "ab") as fh:                                             # zero padding after the end
        fh.write(b"\0" * 512)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    assert not plan.cut_short
    g = next(g for g in plan.groups if g.kind == "target")
    assert g.count("light") == 4
    res = ingest.run(plan, replace=set())
    assert not res.failed
    with open(os.path.join(g.folder, "Lights", os.path.basename(p)[:-3]), "rb") as fh:
        assert fh.read() == raw


# ---- N4 / N5: header forms --------------------------------------------------------------------------------------
@pytest.mark.parametrize("v,want", [
    ("2020-02-07T00:48:39.949-07", datetime(2020, 2, 7, 7, 48, 39, 949000, tzinfo=timezone.utc)),
    ("2020-02-07T00:48:39.949 -0700", datetime(2020, 2, 7, 7, 48, 39, 949000, tzinfo=timezone.utc)),
    ("2020-02-07T00:48:39.949-07:00", datetime(2020, 2, 7, 7, 48, 39, 949000, tzinfo=timezone.utc)),
    ("2020-02-07T00:48:39+1400", datetime(2020, 2, 6, 10, 48, 39, tzinfo=timezone.utc)),
    ("2020-02-07T00:48:39-0760", None),
    ("2020-02-07T00:48:39-1500", None),
    ("2020-02-07", datetime(2020, 2, 7, tzinfo=timezone.utc)),
])
def test_n4_offsets(v, want):
    assert fitsinfo._parse_when(v) == want


def test_n5_mobs_longitude_forms():
    m = {"CREATOR": "MicroObservatory2014-05-23"}
    assert fitsinfo.longitude(dict(m, LONGITUD=110.88)) == -110.88
    assert fitsinfo.longitude(dict(m, LONGITUD=-110.88)) == -110.88
    assert abs(fitsinfo.longitude(dict(m, LONGITUD="110 52 48")) + 110.88) < 1e-9
    assert fitsinfo.longitude({"LONGITUD": 110.88}, "MOBS_Cecilia_WASP-43.FITS.gz") == -110.88
    assert fitsinfo.longitude({"LONGITUD": 110.88}, "frame.fit") is None


# ---- N7: MOBS and your own lights of one target and night never share a row -------------------------------------
def test_n7_mobs_and_own_lights_split(delivery):  # noqa: F811
    src, lib, lights, darks = delivery
    for i in range(2):
        synth.frame(os.path.join(src, "own", f"Light_WASP-43_{i}.fit"), "light",
                    datetime(2020, 2, 7, 7, 50 + i), "WASP-43", 155.252183, -9.907223, seed=30 + i)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    rows = [g for g in plan.groups if g.kind == "target"]
    assert len(rows) == 2
    folders = sorted(os.path.basename(g.folder) for g in rows)
    assert folders[0].endswith("MOBS") != folders[1].endswith("MOBS")
    mobs = next(g for g in rows if g.folder.endswith("MOBS"))
    assert all(f.mobs for f in mobs.frames if f.kind == "light")


# ---- N6: the self-test's link check tests something on every system ---------------------------------------------
def test_n6_link_check_is_not_always_true(monkeypatch, tmp_path):
    import inspect
    import catalogue
    import selftest
    assert 'or sys.platform == "darwin"' not in inspect.getsource(selftest)
    f = tmp_path / "a.fit"
    f.write_bytes(b"x")
    monkeypatch.setattr(catalogue.sys, "platform", "darwin")
    assert catalogue.reveal_command(str(f)) == ["open", "-R", str(f)]
    monkeypatch.setattr(catalogue.sys, "platform", "linux")
    assert catalogue.reveal_command(str(f)) == ["xdg-open", str(tmp_path)]


# ---- S7: a zip source is never offered for deleting (the window's own path) -------------------------------------
@pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")
def test_s7_zip_ingest_in_the_window_never_offers_delete(delivery, tmp_path):  # noqa: F811
    import tkinter as tk
    import data_app
    import settings
    src, lib, lights, darks = delivery
    z = str(tmp_path / "delivery.zip")
    with zipfile.ZipFile(z, "w") as zf:
        for p, _b in lights + darks:
            zf.write(p, os.path.relpath(p, src))
    app = data_app.App(testing=True)
    try:
        app.ask_vsx = lambda name: None
        app.answers = ["delete", "delete", "delete"]                      # would say Yes if it were ever asked
        app.update()
        app.prefs["library"] = lib
        settings.save(app.prefs)
        app.show_page(0)
        ip = app.ingest_page
        offered = []
        ip.offer_delete = lambda res: offered.append(res)
        ip.source.set(z)
        ip.scan()
        assert app.jobs.wait(30)
        assert ip.plan is not None and ip.plan.unzipped
        app.probe.now(lib)
        app.refresh_gates()
        ip.go_button.invoke()
        assert app.jobs.wait(60)
        assert app.jobs.wait(30)
        assert offered == []
        assert app.status_var.get().endswith("The zip is kept as it is.")
        assert os.path.isfile(z) and not os.path.exists(ip.plan.unzipped)
    finally:
        try:
            app.destroy()
        except tk.TclError:
            pass


# ---- check 2 (Fable, 3 Dec 2026) --------------------------------------------------------------------------------
def test_c2_old_set_with_no_site_is_dated_by_the_source_site(home, monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    import time
    if hasattr(time, "tzset"):
        time.tzset()
    try:
        d = home / "Darks"
        ps = [synth.frame(str(d / f"D_{i}.fit"), "dark", datetime(2026, 9, 15, 3, i), extra=None, seed=i)
              for i in range(3)]
        from astropy.io import fits
        for p in ps:                                                      # darks as the ASIAIR writes them: no site
            with fits.open(p, mode="update") as hd:
                del hd[0].header["SITELONG"]
        assert ingest.describe_old_set(ps, -81.94) == "3 frames shot 14 Sep 2026"
    finally:
        monkeypatch.delenv("TZ")
        if hasattr(time, "tzset"):
            time.tzset()


def test_c2_catalogue_reads_offsets_as_ingest_does():
    import catalogue
    t, off = catalogue.obs_time({"DATE-OBS": "2020-02-07T00:48:39.949-07"})
    assert t == datetime(2020, 2, 7, 7, 48, 39, 949000, tzinfo=timezone.utc) and off == -7.0
    assert catalogue.obs_time({"DATE-OBS": "2020-02-07T00:48:39-1500"}) == (None, None)
    assert fitsinfo._parse_when("2026-11-29T03:04-07") == datetime(2026, 11, 29, 10, 4, tzinfo=timezone.utc)


def test_c2_work_change_moves_the_mobs_twin_row_too(delivery):  # noqa: F811
    src, lib, lights, darks = delivery
    for i in range(2):
        synth.frame(os.path.join(src, "own", f"Light_WASP-43_{i}.fit"), "light",
                    datetime(2020, 2, 7, 7, 50 + i), "WASP-43", 155.252183, -9.907223, seed=30 + i)
    plan = ingest.scan(src, lib, ask_vsx=lambda n: None)
    a, b = [g for g in plan.groups if g.kind == "target"]
    plan.set_work(a, "Variables")
    assert a.work == b.work == "Variables"
    assert os.path.dirname(a.folder) == os.path.dirname(b.folder)


def test_c2_same_named_compare_can_be_called_off(delivery):  # noqa: F811
    import threading
    src, lib, lights, darks = delivery
    p, raw = lights[0]
    with open(p[:-3], "wb") as fh:
        fh.write(raw)
    stop = threading.Event()

    def step(text):
        if text.startswith("Comparing same-named"):
            stop.set()
    plan = ingest.scan(src, lib, step=step, cancel=stop, ask_vsx=lambda n: None)
    assert "Scan called off." in plan.notes and not plan.groups


# ---- check 3 (Fable, 3 Dec 2026) --------------------------------------------------------------------------------
def test_c3_odd_folder_names_never_stop_the_start(home):
    top = os.path.join(os.path.dirname(ingest._unzip_base()))
    for n in ("99999999999999999999", "²", "notes"):
        os.makedirs(os.path.join(top, n))
    ingest.clear_stale_unzipped()                                         # no exception
    assert not any(os.path.exists(os.path.join(top, n)) for n in ("99999999999999999999", "²", "notes"))


def test_c3_an_open_window_keeps_its_copy_however_old(home, monkeypatch):
    top = os.path.dirname(ingest._unzip_base())
    live = os.path.join(top, "1111")
    os.makedirs(live)
    old = os.path.getmtime(live) - 30 * 86400
    os.utime(live, (old, old))
    monkeypatch.setattr(ingest, "_pid_running", lambda pid: pid == 1111)
    ingest.clear_stale_unzipped()
    assert os.path.isdir(live)


def test_c3_catalogue_space_form_keeps_its_offset():
    import catalogue
    t, off = catalogue.obs_time({"DATE-OBS": "2026-10-23 23:45:36 -0700"})
    assert t == datetime(2026, 10, 24, 6, 45, 36, tzinfo=timezone.utc) and off == -7.0
