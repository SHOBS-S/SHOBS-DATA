"""SHOBS-DATA #5 (1.2.0): deleting the originals runs in the background; every copy and delete logs its timings.
1.4.1 (#8, John 18 Dec 2026): nothing is read again at deleting; the copy step's check is the only one. The cheap
guards stay: each copy still there at its proven size, not the original itself, the source still there, Stop."""
from __future__ import annotations

import os
import threading
import time
import tkinter as tk

import pytest

import data_app
import ingest
import settings
from tests import synth

no_vsx = lambda _name: False


@pytest.fixture
def world(tmp_path):
    src, lib = str(tmp_path / "ssd"), str(tmp_path / "W")
    synth.ssd(src)
    synth.library(lib)
    return src, lib


def _ingested(world):
    src, lib = world
    plan = ingest.scan(src, lib, ask_vsx=no_vsx)
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    assert not res.failed and res.verified_sources
    return plan, res


def _log():
    try:
        return open(settings.log_path(), encoding="utf-8").read()
    except OSError:
        return ""


def test_copy_logs_its_timings(world):
    _ingested(world)
    log = _log()
    assert "copy and verify:" in log and "source read" in log and "library write" in log and "MB/s" in log


def test_delete_reads_nothing_again_and_logs(world, monkeypatch):
    _plan, res = _ingested(world)
    paths = list(res.verified_sources)

    def never(*_a, **_k):
        raise AssertionError("a file was read again at deleting (#8: the copy's check is the only one)")
    monkeypatch.setattr(ingest, "sha256_file", never)
    monkeypatch.setattr(ingest, "original_sum", never)
    n, kept = ingest.delete_originals(paths, res.dests, sizes=res.sizes)
    assert n == len(paths) and not kept
    log = _log()
    assert "delete originals:" in log and "read again" not in log


def test_the_accepted_risk_a_copy_changed_in_place_is_not_caught_here(world):
    """Recorded on purpose (#8): a copy that changed on the disk at the same size is not caught at deleting. The
    copy step's read-back is the one check; the disk-true read-back (option A) was declined."""
    _plan, res = _ingested(world)
    p = list(res.verified_sources)[0]
    c = res.dests[p][0]
    with open(c, "r+b") as fh:                        # same size, one byte changed
        fh.seek(-1, os.SEEK_END)
        b = fh.read(1)
        fh.seek(-1, os.SEEK_END)
        fh.write(bytes([b[0] ^ 1]))
    n, kept = ingest.delete_originals([p], res.dests, sizes=res.sizes)
    assert n == 1 and not kept and not os.path.exists(p)


def test_a_copy_cut_short_keeps_its_original(world):
    _plan, res = _ingested(world)
    p = list(res.verified_sources)[0]
    c = res.dests[p][0]
    with open(c, "r+b") as fh:
        fh.truncate(os.path.getsize(c) - 1)
    n, kept = ingest.delete_originals([p], res.dests, sizes=res.sizes)
    assert n == 0 and kept == [(p, data_app.GUARD)] and os.path.isfile(p)


def test_a_missing_copy_keeps_its_original(world):
    _plan, res = _ingested(world)
    p = list(res.verified_sources)[0]
    os.remove(res.dests[p][0])
    n, kept = ingest.delete_originals([p], res.dests, sizes=res.sizes)
    assert n == 0 and kept == [(p, data_app.GUARD)] and os.path.isfile(p)


def test_the_original_itself_is_never_its_own_copy(world):
    _plan, res = _ingested(world)
    p = list(res.verified_sources)[0]
    dests = {p: [p]}
    n, kept = ingest.delete_originals([p], dests, sizes={p: os.path.getsize(p)})
    assert n == 0 and kept == [(p, data_app.GUARD)] and os.path.isfile(p)


def test_stop_keeps_the_rest(world):
    _plan, res = _ingested(world)
    paths = list(res.verified_sources)
    cancel = threading.Event()
    seen = []

    def step(_t):
        seen.append(1)
        cancel.set()                                   # called off as the first file starts
    n, kept = ingest.delete_originals(paths, res.dests, step=step, cancel=cancel, sizes=res.sizes)
    # 1.4.1 (#8): with nothing read first, the file under way is finished ('Stopping the delete after the current
    # file'), and every one after it stays
    assert n == 1 and not os.path.exists(paths[0])
    assert len(kept) == len(paths) - 1 and all(w == "not deleted: stopped" for _p, w in kept)
    assert all(os.path.isfile(p) for p in paths[1:])


def test_stop_before_the_start_deletes_nothing(world):
    _plan, res = _ingested(world)
    paths = list(res.verified_sources)
    cancel = threading.Event()
    cancel.set()
    n, kept = ingest.delete_originals(paths, res.dests, cancel=cancel, sizes=res.sizes)
    assert n == 0 and len(kept) == len(paths) and all(os.path.isfile(p) for p in paths)


def test_a_shared_flat_set_is_logged_as_copies_of_originals(world):
    """16-17 Dec: 534 copies of 484 originals (one flat set filed with two targets). The copy line says both."""
    _plan, res = _ingested(world)
    copies = sum(len(v) for v in res.dests.values())
    log = _log()
    if copies != len(res.dests):
        assert f"copy and verify: {copies} copies of {len(res.dests)} originals" in log
    else:
        assert f"copy and verify: {copies} files" in log


# ---- the window: the delete in the background ----------------------------------------------------------------------
pytestmark_app = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="needs a display")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    a = data_app.App(testing=True)
    a.ask_vsx = lambda name: None
    a.answers = []
    a.update()
    yield a
    try:
        a.destroy()
    except tk.TclError:
        pass


@pytestmark_app
def test_background_delete_leaves_the_app_free(app, world, monkeypatch):
    src, lib = world
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    sp.save_button.invoke()
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    gate = threading.Event()
    real = ingest.delete_originals

    def held(*a, **k):                                 # the delete waits until the test lets it go
        gate.wait(20)
        return real(*a, **k)
    monkeypatch.setattr(ingest, "delete_originals", held)
    app.answers = ["delete"]
    ip.go_button.invoke()
    t0 = time.time()
    while not app.jobs.deleting and time.time() - t0 < 60:
        app.update()
        time.sleep(0.02)
    assert app.jobs.deleting and not app.jobs.busy
    app.refresh_gates()
    # the other pages and their jobs are free; Ingest (and the library choice) wait, with the reason
    assert not any(b.instate(["disabled"]) for b in app.step_buttons)
    assert ip.scan_why() == data_app.DELETING_WHY and ip.go_why() == data_app.DELETING_WHY
    assert ip.browse_button.instate(["disabled"]) and not ip.cancel_button.instate(["disabled"])
    assert sp.save_why() == data_app.DELETING_WHY
    assert "background" in app.status_var.get()
    other = []
    app.jobs.run(lambda step, cancel: 42, lambda got, exc: other.append(got), "Something else")
    assert app.jobs.busy
    t0 = time.time()
    while app.jobs.busy and time.time() - t0 < 10:
        app.update()
        time.sleep(0.02)
    assert other == [42] and app.jobs.deleting       # another job ran and finished while the delete waited
    gate.set()
    assert app.jobs.wait(60)
    assert not app.jobs.deleting
    assert not os.path.exists(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))
    entry = ingest.read_ingest_log()[-1]
    assert entry.get("deleted_originals", 0) > 0
    app.refresh_gates()
    assert ip.scan_why() != data_app.DELETING_WHY


@pytestmark_app
def test_cancel_stops_the_background_delete(app, world, monkeypatch):
    src, lib = world
    sp = app.settings_page
    sp.library.set(lib)
    app.probe.now(lib)
    sp.update_hint()
    sp.save_button.invoke()
    ip = app.ingest_page
    ip.source.set(src)
    ip.scan()
    assert app.jobs.wait(30)
    started = threading.Event()
    real = ingest.delete_originals

    def held(paths, dests=None, step=None, cancel=None, **k):
        started.set()
        t0 = time.time()
        while not cancel.is_set() and time.time() - t0 < 20:
            time.sleep(0.01)
        return real(paths, dests, step, cancel, **k)
    monkeypatch.setattr(ingest, "delete_originals", held)
    app.answers = ["delete"]
    ip.go_button.invoke()
    t0 = time.time()
    while not started.is_set() and time.time() - t0 < 60:
        app.update()
        time.sleep(0.02)
    app.refresh_gates()
    ip.cancel_button.invoke()
    assert app.jobs.wait(30)
    assert os.path.isfile(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))   # nothing deleted
    assert "stopped" in app.status_var.get().lower() or "kept" in app.status_var.get().lower()


def test_the_busy_bar_words_say_deleting(world):
    _plan, res = _ingested(world)
    seen = []
    ingest.delete_originals(list(res.verified_sources), res.dests, step=seen.append, sizes=res.sizes)
    assert seen and all(t.startswith("Deleting the originals: ") for t in seen)
    assert seen[-1] == f"Deleting the originals: {len(res.verified_sources)} of {len(res.verified_sources)}"
