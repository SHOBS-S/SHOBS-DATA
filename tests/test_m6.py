"""SHOBS-DATA M6 (John 3 Dec 2026): shobs_data_link.py, the read-only file SHOBS-P and SHOBS-FLUX carry, must read
exactly what SHOBS-DATA writes (library setting, night_quality.json in the night folder or the outside store)."""
import json
import os

import pytest

import catalogue
import ingest
import qc
import settings
import shobs_data_link as link
from tests.test_m5 import night, no_simbad


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOBS_DATA_HOME", str(tmp_path / "home"))
    link.forget_library()
    yield
    link.forget_library()


def test_link_names_match_data():
    assert link.RESULT_NAME == qc.RESULT_NAME
    assert link.FORMAT == qc.FORMAT
    assert link.FORMAT_VERSION == qc.FORMAT_VERSION
    assert link.VERDICT_WORDS == qc.VERDICT_WORDS
    assert link.NEWER == qc.KEEP_PROBLEMS[0] and link.FOREIGN == qc.KEEP_PROBLEMS[1]
    assert link.LIGHT_DIR_RX.pattern == catalogue._LIGHT_DIR_RX.pattern     # the catalogue's lights folders (S6)
    assert link.LIGHT_DIR_RX.match(ingest.SUBFOLDER["light"])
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
    assert link.library() == ""                               # asked a moment ago: answered from memory (S7)
    link.forget_library()
    assert link.library() == os.path.normpath(str(lib))
    assert link.start_folder("") == os.path.normpath(str(lib))
    other = tmp_path / "other"
    other.mkdir()
    assert link.start_folder(str(other)) == str(other)       # the box's own folder comes first
    assert link.start_folder(str(other / "file.json")) == str(other)
    prefs["library"] = str(tmp_path / "unplugged")
    settings.save(prefs)
    link.forget_library()
    assert link.library() == ""                               # a drive not plugged in: the picker's default


def test_damaged_settings_read_as_no_library(tmp_path):
    with open(settings.settings_path(), "w", encoding="utf-8") as fh:
        fh.write("{not json")
    assert link.library() == ""
    with open(settings.settings_path(), "w", encoding="utf-8") as fh:
        json.dump({"library": 5}, fh)
    link.forget_library()
    assert link.library() == ""


def test_bare_drive_is_its_root(monkeypatch, tmp_path):
    with open(settings.settings_path(), "w", encoding="utf-8") as fh:
        json.dump({"library": "W:"}, fh)
    seen = []
    monkeypatch.setattr(link.os.path, "isdir", lambda d: seen.append(d) or True)
    assert link.library().endswith(("W:\\", "W:" + "\\"))
    assert seen and seen[-1].endswith("\\")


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
    assert sorted(k[1] for k in q["cloud"]) == sorted(os.path.normcase(w) for w in want)
    assert len(want) == res["n_cloud"] > 0
    assert all(k[0] == "lights" or k[0] == os.path.normcase("Lights") for k in q["cloud"])   # folder written (S5)
    assert all(isinstance(k[2], int) for k in q["cloud"])                                       # size written (S4)
    assert link.cloud_frames(q, paths) == [p for p in paths if os.path.basename(p) in want]
    assert link.unchecked_frames(q, paths) == []
    extra = os.path.join(folder, "Lights", "Light_9999.fit")
    assert link.unchecked_frames(q, paths + [extra]) == [extra]
    # a folder inside Lights finds the night's result; its own frames, same names, are not the checked ones (S5)
    inner = os.path.join(folder, "Lights", "Defocus Test")
    os.makedirs(inner)
    assert link.find_quality(inner)["path"] == q["path"]
    import shutil
    twin = os.path.join(inner, os.path.basename(paths[12]))
    shutil.copy(paths[12], twin)
    assert link.cloud_frames(q, [twin]) == []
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


def test_other_lights_folder_names_find_the_night(tmp_path):
    folder, paths, res = _cloudy(tmp_path)
    qc.write(folder, res, True)
    for name in ("Light", "Science", "Lights post-flip"):
        d = os.path.join(folder, name)
        os.makedirs(d, exist_ok=True)
        assert link.find_quality(d)["folder"] == folder, name


def test_a_reused_folder_gets_no_verdict(tmp_path):
    """S4: an outside folder used again for another night: the old result is not these frames' result."""
    folder, paths, res = _cloudy(tmp_path)
    lights = os.path.join(folder, "Lights")
    qc.write(lights, res, False)
    for p in paths:                                           # tonight's frames: same names, other sizes
        with open(p, "ab") as fh:
            fh.write(b"\0" * 2880)
    q = link.find_quality(lights)
    assert q["problem"] == link.OTHER_FRAMES
    assert link.cloud_frames(q, paths) == []


def test_unhashable_verdict_is_a_problem(tmp_path):
    folder, paths, res = _cloudy(tmp_path)
    p = os.path.join(folder, qc.RESULT_NAME)
    for bad in (["ok"], {"a": 1}):
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"format": qc.FORMAT, "format_version": 1, "verdict": bad}, fh)
        assert link.find_quality(os.path.join(folder, "Lights"))["problem"] == link.NO_VERDICT
        assert qc.read(folder)["problem"] == link.NO_VERDICT


def test_summary_without_the_repeated_verdict():
    assert link.summary_words({"summary": "Clear all run. Worth reducing."}) == "Clear all run."
    assert link.summary_words({"summary": "Cloud most of the run. Not worth reducing."}) == "Cloud most of the run."
    keep = "Of 9 frames, the target is off the frame on 2. Worth reducing with care."
    assert link.summary_words({"summary": keep}) == keep
    assert link.summary_words({"summary": "Worth reducing."}) == "Worth reducing."
    assert link.summary_words(None) == ""


def test_writing_a_result_never_touches_a_frame(tmp_path):
    import hashlib
    folder, paths, res = _cloudy(tmp_path)
    before = {p: hashlib.sha256(open(p, "rb").read()).hexdigest() for p in paths}
    out = qc.write(folder, res, True)
    assert out == os.path.join(folder, qc.RESULT_NAME)
    assert {p: hashlib.sha256(open(p, "rb").read()).hexdigest() for p in paths} == before
    saved = json.load(open(out, encoding="utf-8"))
    assert all("_path" not in f for f in saved["frames"])
    assert {f["dir"] for f in saved["frames"]} == {"Lights"}


# ---- 1.0.0 (John 3 Dec 2026): the new-version check and Credits and sources, as SHOBS-P and FLUX ----------------------
def test_shared_update_module_is_flux_s(tmp_path):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sibling = os.path.join(os.path.dirname(here), "shobs-flux", "shobs_update.py")
    if not os.path.exists(sibling):
        pytest.skip("no SHOBS-FLUX checkout beside this one")
    assert open(os.path.join(here, "shobs_update.py"), "rb").read() == open(sibling, "rb").read()


def test_credits_and_new_version(tmp_path):
    import data_app
    import credits as cr
    import settings as st
    assert st.load()["check_updates"] is True
    assert "SHOBS-DATA: Shiloh Hill Observatory Data Ingest and Library, version 1.0.0" in cr.citation_text("1.0.0")
    assert cr.citation_text("1.0.1").endswith(", version 1.0.1, Zenodo, doi:10.5281/zenodo.24841136 (all versions)")   # 1.0.1
    for name in ("SIMBAD", "Astropy", "NumPy", "SciPy", "AAVSO VSX"):
        assert name in cr.credits_text()
    a = data_app.App(testing=True)
    try:
        a.show_credits()
        assert a.title_var.get() == "Credits and sources"
        assert a.credits_button.cget("style") == "StepOnPlain.TButton"
        out = str(tmp_path / "c.txt")
        a.credits_page.save_text(out)
        assert "How to cite: Armbrust" in open(out, encoding="utf-8").read()
        a.show_update({"app": "SHOBS-DATA", "version": "1.0.1", "tag": "v1.0.1",
                       "url": "https://github.com/SHOBS-S/SHOBS-DATA/releases/tag/v1.0.1", "highlights": ["Faster"]})
        assert a.update_var.get() == "SHOBS-DATA 1.0.1 is available — click for details"
        a.open_update()
        assert a._new_version_win.lines == ["Faster"]
        a._new_version_win.open_page()
        assert a.shown == ["https://github.com/SHOBS-S/SHOBS-DATA/releases/tag/v1.0.1"]
        a.credits_page.check_var.set(False)
        a.credits_page.set_check()
        assert a.update_var.get() == "" and st.load()["check_updates"] is False
        a.credits_page.back()
        assert a.credits_button.cget("style") == "Step.TButton"
    finally:
        a.destroy()


def test_masters_alone_never_make_other_frames(tmp_path):
    """Check 2 N-2: a master beside the lights is not a frame the check could have seen."""
    folder, paths, res = _cloudy(tmp_path)
    qc.write(folder, res, True)
    with open(os.path.join(folder, "master_dark.fit"), "wb") as fh:
        fh.write(b"SIMPLE  =                    T")
    assert link.find_quality(folder)["problem"] is None


def test_a_farther_result_is_tried_after_one_for_other_frames(tmp_path):
    """Check 2 N-1: a stale result nearer the folder lets the folder's own (outside) result be found."""
    folder, paths, res = _cloudy(tmp_path)
    lights = os.path.join(folder, "Lights")
    qc.write(lights, res, False)                              # tonight's own check of the folder as it is
    stale = dict(res, frames=[dict(f, file="Old_" + f["file"]) for f in res["frames"]])
    qc.write(folder, stale, True)                             # an old result in the folder above
    q = link.find_quality(lights)
    assert q["problem"] is None and q["path"] == qc.outside_store(lights)


def test_update_note_and_window_place(tmp_path):
    import data_app
    a = data_app.App(testing=True)
    try:
        a.geometry("1600x900+0+0")
        a.update_idletasks()
        a.show_update({"app": "SHOBS-DATA", "version": "1.0.1", "tag": "v1.0.1", "text": "SHOBS-DATA 1.0.1: Faster",
                       "url": "https://github.com/SHOBS-S/SHOBS-DATA/releases/tag/v1.0.1", "highlights": ["Faster"]})
        assert a.update_var.get() in ("SHOBS-DATA 1.0.1: Faster", "SHOBS-DATA 1.0.1 is available — click for details")
        a.open_update()
        assert hasattr(a._new_version_win, "_place")
    finally:
        a.destroy()
