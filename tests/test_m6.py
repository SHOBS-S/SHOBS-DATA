"""SHOBS-DATA M6 (John 3 Dec 2026): shobs_data_link.py, the read-only file SHOBS-P and SHOBS-FLUX carry, must read
exactly what SHOBS-DATA writes (library setting, night_quality.json in the night folder or the outside store)."""
import json
import os

import pytest

import qc
import settings
import shobs_data_link as link
from tests.test_m5 import night, no_simbad


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))


def test_link_names_match_data():
    assert link.RESULT_NAME == qc.RESULT_NAME
    assert link.FORMAT == qc.FORMAT
    assert link.FORMAT_VERSION == qc.FORMAT_VERSION
    assert link.VERDICT_WORDS == qc.VERDICT_WORDS
    assert link.NEWER == qc.KEEP_PROBLEMS[0] and link.FOREIGN == qc.KEEP_PROBLEMS[1]
    assert os.path.basename(settings.settings_path()) == link.SETTINGS_NAME
    assert settings.data_dir() == link.data_home()


def test_outside_store_is_the_same_file(tmp_path):
    for f in (str(tmp_path / "x"), str(tmp_path / "Some Folder" / "Lights"), "C:\\Users\\a b\\Downloads\\WASP"):
        assert link.outside_store(f) == qc.outside_store(f)


def test_library_setting(tmp_path):
    assert link.library() == ""                               # no SHOBS-DATA settings: nothing, no error
    lib = tmp_path / "W"
    lib.mkdir()
    prefs = settings.load()
    prefs["library"] = str(lib)
    settings.save(prefs)
    assert link.library() == os.path.normpath(str(lib))
    assert link.start_folder("") == os.path.normpath(str(lib))
    other = tmp_path / "other"
    other.mkdir()
    assert link.start_folder(str(other)) == str(other)       # the box's own folder comes first
    assert link.start_folder(str(other / "file.json")) == str(other)
    prefs["library"] = str(tmp_path / "unplugged")
    settings.save(prefs)
    assert link.library() == ""                               # a drive not plugged in: the picker's default


def test_damaged_settings_read_as_no_library(tmp_path):
    with open(settings.settings_path(), "w", encoding="utf-8") as fh:
        fh.write("{not json")
    assert link.library() == ""
    with open(settings.settings_path(), "w", encoding="utf-8") as fh:
        json.dump({"library": 5}, fh)
    assert link.library() == ""


def _cloudy(tmp_path):
    folder, paths = night(tmp_path, n=40, dims=lambda i: 1.2 if 10 <= i < 22 else 0.0)
    res = qc.check(paths, "2MASS J02481220+5052548", {}, ask=no_simbad)
    return folder, paths, res


def test_library_night_result_reads_the_same(tmp_path):
    folder, paths, res = _cloudy(tmp_path)
    qc.write(folder, res, True)
    q = link.find_quality(os.path.join(folder, "Lights"))
    assert q["problem"] is None
    assert q["verdict"] == res["verdict"] and q["verdict_words"] == qc.VERDICT_WORDS[res["verdict"]]
    assert q["summary"] == res["summary"]
    want = [os.path.basename(p) for p, f in zip(paths, res["frames"]) if f["cloud"]]
    assert sorted(q["cloud"]) == sorted(want) and len(want) == res["n_cloud"] > 0
    assert link.cloud_frames(q, paths) == [p for p in paths if os.path.basename(p) in want]
    assert link.unchecked_frames(q, paths) == []
    extra = os.path.join(folder, "Lights", "Light_9999.fit")
    assert link.unchecked_frames(q, paths + [extra]) == [extra]
    # a folder inside Lights finds the night's result too; another night's frames with the same names do not match
    assert link.find_quality(os.path.join(folder, "Lights", "Defocus Test"))["path"] == q["path"]
    elsewhere = [os.path.join(str(tmp_path), "other", os.path.basename(p)) for p in paths]
    assert link.cloud_frames(q, elsewhere) == []


def test_outside_folder_result_reads_the_same(tmp_path):
    folder, paths, res = _cloudy(tmp_path)
    lights = os.path.join(folder, "Lights")
    qc.write(lights, res, False)                              # an outside folder checked as it is
    assert not os.path.exists(os.path.join(lights, qc.RESULT_NAME))
    q = link.find_quality(lights)
    assert q["problem"] is None and q["path"] == qc.outside_store(lights)
    assert len(link.cloud_frames(q, paths)) == res["n_cloud"]


def test_bad_files_are_problems_never_errors(tmp_path):
    folder, paths, res = _cloudy(tmp_path)
    lights = os.path.join(folder, "Lights")
    p = os.path.join(folder, qc.RESULT_NAME)
    assert link.find_quality(lights) is None
    for text, problem in (("{broken", link.UNREADABLE), ('{"format": "other"}', link.FOREIGN),
                          (json.dumps({"format": qc.FORMAT, "format_version": 2, "verdict": "ok"}), link.NEWER),
                          (json.dumps({"format": qc.FORMAT, "format_version": 1, "verdict": "maybe"}),
                           link.NO_VERDICT),
                          (json.dumps({"format": qc.FORMAT, "format_version": 1, "verdict": "ok", "frames": [1]}),
                           link.UNREADABLE)):
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        q = link.find_quality(lights)
        assert q["problem"] == problem
        assert qc.read(folder)["problem"] == problem          # DATA's own reader says the same
        assert link.cloud_frames(q, paths) == [] and link.unchecked_frames(q, paths) == []
    assert link.find_quality("") is None
