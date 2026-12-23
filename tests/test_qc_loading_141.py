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
    _held_read(monkeypatch, gate, fail=OSError("the network share stopped answering."))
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
    assert words.count(".") == 2 and ".." not in words           # the error's own '.' is not doubled (Fable 141-N4)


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


@needs_display
def test_a_read_failing_with_no_words_still_names_it(app, tmp_path, monkeypatch):
    """Fable 141-N3: an error with no message (KeyError()) still says the read failed, never 'not read yet'."""
    lib = str(tmp_path / "W")
    os.makedirs(lib)
    gate = threading.Event()
    gate.set()
    _held_read(monkeypatch, gate, fail=KeyError())
    q = _open_quality(app, lib)
    assert app.jobs.wait(60)
    app.update()
    assert q.summary.get().startswith("The library could not be read: KeyError.")
    assert "library: KeyError." in app.status_var.get()


@needs_display
def test_nights_hidden_by_show_are_not_no_nights(app, tmp_path):
    """Fable 141-M2: a library with a night that Show hides says so, never 'No nights … yet'."""
    lib, _folder = _library_with_nights(tmp_path)
    q = _open_quality(app, lib)
    assert app.jobs.wait(60)
    app.update()
    q.show.set("Checked")
    q.fill(load=False)
    app.update()
    assert not q.items and q.library_nights()
    assert q.summary.get() == "No nights to show with Show set to Checked: change Show to see the others."


@needs_display
def test_an_added_folder_does_not_hide_the_read(app, tmp_path, monkeypatch):
    """Fable 141-m1: with a folder added by hand listed, a first read still says 'Reading the library…'."""
    lib, _folder = _library_with_nights(tmp_path)
    added = tmp_path / "elsewhere"
    added.mkdir()
    app.prefs["qc_outside"] = [str(added)]
    gate = threading.Event()
    _held_read(monkeypatch, gate)
    q = _open_quality(app, lib)
    assert q.items and app.catalogue_page.reading
    assert q.summary.get() == "Reading the library…"
    gate.set()
    assert app.jobs.wait(60)
    app.update()
    assert q.summary.get() == "Pick a night on the left."


def test_the_words_for_each_state():
    """Every state's words (no window needed: the method reads only the pages' state)."""
    import data_app

    class Cat:
        reading, read_problem, cat = False, "", None

    class Jobs:
        busy = False

    class App:
        prefs: dict = {}
        catalogue_page = Cat()
        jobs = Jobs()

    class Show:
        @staticmethod
        def get():
            return "Not checked"

    q = data_app.QualityPage.__new__(data_app.QualityPage)
    q.app, q.items, q.show = App(), {}, Show()
    q.library_nights = lambda: []
    q.outside = lambda: []
    assert q.empty_words() == "Choose your library first (Settings)."
    App.prefs = {"library": "W:\\"}
    assert q.empty_words() == "The library has not been read yet: press Refresh."      # Fable 141-m2
    Jobs.busy = True                                                                     # Fable 141R2-N1
    assert q.empty_words() == "The library has not been read yet: press Refresh when the running job ends."
    Jobs.busy = False
    Cat.reading = True
    assert q.empty_words() == "Reading the library…"
    Cat.reading, Cat.read_problem = False, "the share went away."
    assert q.empty_words() == "The library could not be read: the share went away. Its nights are not listed."
    Cat.read_problem, Cat.cat = "", object()
    assert q.empty_words() == "No nights with lights in the library yet."
    q.library_nights = lambda: ["a night"]
    assert q.empty_words() == "No nights to show with Show set to Not checked: change Show to see the others."
    q.items = {"i1": {}}
    assert q.empty_words() == "Pick a night on the left."


@needs_display
def test_the_status_strip_says_reading_once(app, tmp_path, monkeypatch):
    """Found at the 1.4.1 shoot: 'Reading the library: folder 16 of 130…   Reading the library…' side by side."""
    lib, _folder = _library_with_nights(tmp_path)
    gate = threading.Event()
    _held_read(monkeypatch, gate)
    app.set_status("Library: somewhere else")
    _open_quality(app, lib)
    assert "Reading the library" in app.busy_bar.text
    assert app.status_var.get() == ""                            # the busy bar alone says it; no stale line either
    gate.set()
    assert app.jobs.wait(60)
    app.update()
    assert app.status_var.get() == ""
    monkeypatch.undo()
    monkeypatch.setattr(catalogue, "read", lambda *_a: (_ for _ in ()).throw(OSError("gone")))
    app.catalogue_page.read()                                    # a failed read: its ✖, nothing stale
    assert app.status_var.get() == ""
    assert app.jobs.wait(60)
    app.update()
    assert app.status_var.get().startswith("✖ Could not read the library: gone")
    monkeypatch.setattr(catalogue, "read", lambda *_a: None)
    app.catalogue_page.read()                                    # called off: the line is empty again
    assert app.jobs.wait(60)
    app.update()
    assert "Reading" not in app.status_var.get() and "✖" not in app.status_var.get()


@needs_display
@pytest.mark.parametrize("group", ["night", "target"])
def test_a_heading_says_reading_until_its_results_are_read(app, tmp_path, monkeypatch, group):
    """Found at the 1.4.1 shoot: '0 of 16 checked' over nights that read 'Reading…' (and were all checked)."""
    import data_app
    lib, _folder = _library_with_nights(tmp_path)
    app.prefs["qc_group"] = group
    hold = threading.Event()
    real = data_app.QualityPage._read_file

    def slow(self, folder, library):
        hold.wait(20)
        return real(self, folder, library)
    monkeypatch.setattr(data_app.QualityPage, "_read_file", slow)
    q = _open_quality(app, lib)
    q.group.set(group)
    for _ in range(200):                                         # the library read ends, the results read is held
        app.update()
        if q.items:
            break
        threading.Event().wait(0.05)
    q.fill(load=False)
    (gid,) = q.groups
    (iid,) = q.items
    assert q.tree.set(iid, "quality") == "Reading…" and q.tree.set(gid, "quality") == "Reading…"
    q.tree.selection_set(gid)
    q.show_detail()
    assert "1 still being read" in q.summary.get() and "not checked" not in q.summary.get()
    hold.set()
    assert app.jobs.wait(60)
    app.update()
    (gid,) = q.groups                                            # the list was filled afresh
    assert q.tree.set(gid, "quality") == "0 of 1 checked"
    assert "1 not checked" in q.summary.get() and "being read" not in q.summary.get()


if __name__ == "__main__":
    pytest.main([__file__])
