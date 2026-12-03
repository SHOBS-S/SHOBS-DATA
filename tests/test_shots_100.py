"""Fixes from the 1.0.0 manual screenshot session (3 Dec 2026)."""
import os
from datetime import datetime, timezone

import pytest

pytest.importorskip("tkinter")
import data_app  # noqa: E402


def test_times_shown_are_clock_time_not_solar_time(monkeypatch):
    """John 3 Dec: every time DATA shows is the computer's clock, whatever the site longitude."""
    monkeypatch.setenv("TZ", "America/New_York")
    import time
    if hasattr(time, "tzset"):
        time.tzset()
    t = datetime(2026, 12, 3, 4, 34, tzinfo=timezone.utc)
    assert data_app.local_hm(t, -81.94) == "23:34"
    assert data_app.local_hm(t, None) == "23:34"
    assert data_app.local_hm(None, -81.94) == ""


def test_welcome_subtitle_names_no_flats():
    assert "flats" not in data_app.WELCOME_SUBTITLE.lower()
    assert "flats" in data_app.SUBTITLES["Settings"].lower()
