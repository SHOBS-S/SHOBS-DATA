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
    yield
