import gc

import pytest


@pytest.fixture(autouse=True)
def _own_home(tmp_path, monkeypatch):
    """Every test keeps SHOBS-DATA's own folder (settings, logs, the zip working copy) in its own temporary folder,
    never the real ~/.shobs (a test may set its own over this one)."""
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))


@pytest.fixture(autouse=True)
def _collect_first():
    """Earlier window tests leave Tk objects for the garbage collector; collect them before each test so a test's
    own threads (the Probe's) are never the ones that run Tk's cleanup (check 6, S2)."""
    gc.collect()
    # 1.4.1: a window an earlier test left behind stays Tk's default one, and the next App's text variables would belong
    # to it (its status line then stayed empty: test_shots_long_status_line... failed now and then)
    import tkinter
    if getattr(tkinter, "_default_root", None) is not None:
        tkinter._default_root = None
    yield


@pytest.fixture(autouse=True)
def _site_defaults():
    """1.1.0: the site clock and night-name style the app sets from Settings (ingest.SITE) start at their defaults in
    every test and are put back after it."""
    import ingest
    saved = dict(ingest.SITE)
    ingest.SITE.update(utc_offset=None, night_style="start")
    yield
    ingest.SITE.clear()
    ingest.SITE.update(saved)
