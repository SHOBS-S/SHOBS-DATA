"""SHOBS-DATA #10 (1.4.1): the Quality check page says 'Reading the library…' while the library is read, 'No nights
with lights in the library yet.' only when the read found none, and that the read failed when it failed (was one
hedged line for all three)."""
from __future__ import annotations

import os
import threading

import pytest

import catalogue
import settings
from tests.test_m5 import _library_with_nights, app, needs_display  # noqa: F401  (app is a fixture)

HEDGE = "(or the library is still being read)"


def _held_read(monkeypatch, gate, fail: Exception | None = None):
    real = catalogue.read

    def held(lib, step=None, cancel=None):
        gate.wait(20)
        if fail is not None:
            raise fail
        return real(lib, step, cancel)
    monkeypatch.setattr(catalogue, "read", held)


def _open_quality(app, lib):
    import data_app
    app.prefs["library"] = lib
    settings.save(app.prefs)
    app.refresh_gates()
    app.show_page(data_app.QUALITY_PAGE)
    app.update()
    return app.quality_page


@needs_display
def test_loading_then_nights(app, tmp_path, monkeypatch):
    lib, _folder = _library_with_nights(tmp_path)
    gate = threading.Event()
    _held_read(monkeypatch, gate)
    q = _open_quality(app, lib)
    assert app.catalogue_page.reading
    assert q.summary.get() == "Reading the library…"
    assert "Reading the library" in app.busy_bar.text            # the green bar on the status strip
    gate.set()
    assert app.jobs.wait(60)
    app.update()
    assert not app.catalogue_page.reading
    assert len(q.items) == 1 and q.summary.get() == "Pick a night on the left."


@needs_display
def test_truly_empty_says_so_without_the_hedge(app, tmp_path, monkeypatch):
    lib = str(tmp_path / "W")
    os.makedirs(lib)
    gate = threading.Event()
    _held_read(monkeypatch, gate)
    q = _open_quality(app, lib)
    assert q.summary.get() == "Reading the library…"
    gate.set()
    assert app.jobs.wait(60)
    app.update()
    assert not q.items
    assert q.summary.get() == "No nights with lights in the library yet."
    assert HEDGE not in q.summary.get()


@needs_display
def test_a_failed_read_says_so_not_empty(app, tmp_path, monkeypatch):
    lib = str(tmp_path / "W")
    os.makedirs(lib)
    gate = threading.Event()
    _held_read(monkeypatch, gate, fail=OSError("the network share stopped answering"))
    q = _open_quality(app, lib)
    assert q.summary.get() == "Reading the library…"
    gate.set()
    assert app.jobs.wait(60)
    app.update()
    cp = app.catalogue_page
    assert not cp.reading and cp.read_problem
    words = q.summary.get()
    assert words.startswith("The library could not be read: ") and "network share stopped answering" in words
    assert "No nights" not in words and "Reading" not in words
    assert words.count(".") == 2                                  # no doubled full stop from the error's own '.'


@needs_display
def test_a_good_read_after_a_failed_one_clears_the_failure(app, tmp_path, monkeypatch):
    lib, _folder = _library_with_nights(tmp_path)
    gate = threading.Event()
    _held_read(monkeypatch, gate, fail=OSError("the network share stopped answering"))
    q = _open_quality(app, lib)
    gate.set()
    assert app.jobs.wait(60)
    app.update()
    assert app.catalogue_page.read_problem
    monkeypatch.undo()
    app.catalogue_page.read()
    assert app.catalogue_page.read_problem == ""
    assert app.jobs.wait(60)
    app.update()
    assert len(q.items) == 1 and q.summary.get() == "Pick a night on the left."


def test_no_library_set_points_to_settings(tmp_path):
    """The words with no library chosen (no window needed: the method reads only the pages' state)."""
    import data_app

    class Cat:
        reading, read_problem, cat = False, "", None

    class App:
        prefs: dict = {}
        catalogue_page = Cat()

    q = data_app.QualityPage.__new__(data_app.QualityPage)
    q.app, q.items = App(), {}
    assert q.empty_words() == "Choose your library first (Settings)."
    App.prefs = {"library": str(tmp_path)}
    assert q.empty_words() == "The library has not been read yet."
    Cat.reading = True
    assert q.empty_words() == "Reading the library…"


if __name__ == "__main__":
    pytest.main([__file__])
