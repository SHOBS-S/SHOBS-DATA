import gc

import pytest


@pytest.fixture(autouse=True)
def _collect_first():
    """Earlier window tests leave Tk objects for the garbage collector; collect them before each test so a test's
    own threads (the Probe's) are never the ones that run Tk's cleanup (check 6, S2)."""
    gc.collect()
    yield
