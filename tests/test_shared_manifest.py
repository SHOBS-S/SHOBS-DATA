"""Kit 1.0.3 first sync (Fable review X-1, X-3, X-4, X-5, DATA-7): SHOBS-DATA's shared files come from shobs-build-kit
and are re-hashed against shared_manifest.json; the per-file pins and sibling-checkout compares are retired."""
import json
import os
import shutil
import tempfile

import pytest

import shared_check
import shobs_data_link as link
import shobs_profile as sp

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def manifest_rows():
    with open(os.path.join(HERE, "shared_manifest.json"), encoding="utf-8") as fh:
        return [r["file"] for r in json.load(fh)["files"]]


def test_manifest_is_the_kits():
    with open(os.path.join(HERE, "shared_manifest.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    assert doc.get("kit_version")
    assert {r["master"] for r in doc["files"]} == {"shobs-build-kit"}
    for name in ("shared_check.py", "shobs_data_link.py", "setup_python.ps1", "shobs_setup.sh", "Create shortcuts.bat",
                 "Create shortcut.command", "Start SHOBS-DATA.command", "shobs_check_python.py"):
        assert name in manifest_rows()


def test_every_shared_file_matches():
    assert shared_check.check() == []


def test_versions():
    """The versions SHOBS-DATA's own code is written against."""
    assert sp.SHOBS_PROFILE_VERSION == "1.2.0"
    assert issubclass(sp.NewerFormatError, sp.ProfileError)
    assert link.SHOBS_DATA_LINK_VERSION == "1.2.0"


def test_a_hand_edit_is_named():
    with tempfile.TemporaryDirectory() as d:
        for f in ["shared_manifest.json"] + manifest_rows():
            shutil.copy(os.path.join(HERE, f), d)
        with open(os.path.join(d, "shobs_profile.py"), "a", encoding="utf-8") as fh:
            fh.write("\n# edited\n")
        os.remove(os.path.join(d, "shobs_update.py"))
        out = shared_check.check(d)
        assert len(out) == 2
        assert any("shobs_profile.py differs" in x for x in out)
        assert any("shobs_update.py is missing" in x for x in out)


def test_no_manifest():
    with tempfile.TemporaryDirectory() as d:
        assert len(shared_check.check(d)) == 1


def test_window_class_matches_the_menu_entry():
    with open(os.path.join(HERE, "data_app.py"), encoding="utf-8") as fh:
        assert 'super().__init__(className="SHOBS-DATA")' in fh.read()
    with open(os.path.join(HERE, "shobs_setup.sh"), encoding="utf-8") as fh:
        assert "StartupWMClass=Shobs-data" in fh.read()
    try:
        import tkinter
        root = tkinter.Tk(className="SHOBS-DATA")
    except Exception:
        pytest.skip("no Tk display here")
    try:
        assert root.winfo_class() == "Shobs-data"
    finally:
        root.destroy()


def test_selftest_keeps_the_launchers_contract():
    """X-5: the launchers read a 'RESULT:' last line and exit 0 / 10 / 11."""
    with open(os.path.join(HERE, "selftest.py"), encoding="utf-8") as fh:
        src = fh.read()
    assert 'say("RESULT: "' in src and '"CRASHED:"' in src
    for code in ("sys.exit(0)", "sys.exit(10)", "sys.exit(11)"):
        assert code in src
