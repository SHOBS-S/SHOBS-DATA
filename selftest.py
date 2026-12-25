"""SHOBS-DATA self-test: checks this copy with the Python the shortcuts use. It changes no data: everything it writes
goes to a temporary folder (SHOBS_DATA_HOME and a synthetic SSD and library), never to your ~/.shobs or your library.

The log goes to selftest_log.txt next to this file and a copy to the Downloads folder (SHOBS-DATA_selftest_log.txt).
The last line is 'RESULT: ALL PASSED' or 'RESULT: N FAILED: ...'; exit 0 passed, 10 checks failed, 11 crashed.
Sections:
  1 environment (Python, NumPy, SciPy, Astropy, Tkinter)
  2 names and nights (noon to noon from the site longitude, the night-folder styles, Windows-safe names)
  3 a whole ingest on a synthetic SSD and library: sorting, the Work guess, copy + verify, a damaged frame caught,
    the dark/bias replacement, a second run finding everything already there, deleting the originals
  3e the quality check (M5) on synthetic star fields: clear, clouded, a meridian flip; the frames never changed
  3f the Sky map's sums and bundled chart
  3g 1.4.0: lights the camera saved as flats (the night of 15-16 Dec 2026, small frames): found, filed as lights,
     IMAGETYP / ORIGTYPE / OBJECT and the Light_ name in the copy, the originals unchanged; flat sets by exposure
  4 the window (every page) — needs a display
  5 your settings and library (read only; reported, never a failure)
  6 the shared files (re-hashed against shared_manifest.json)
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import time
import traceback
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REAL_DATA = os.environ.get("SHOBS_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".shobs")
TMP = tempfile.mkdtemp(prefix="shobs_data_selftest_")
os.environ["SHOBS_DATA_HOME"] = os.path.join(TMP, "home")
sys.path.insert(0, HERE)

OUT = io.StringIO()
FAILS: list[str] = []


def say(line: str = "") -> None:
    print(line)
    OUT.write(line + "\n")


def check(name: str, ok: bool, detail: str = "") -> None:
    say(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def section(title: str, fn) -> None:
    say("")
    say(title)
    t0 = time.time()
    try:
        fn()
    except Exception:
        FAILS.append(title)
        say("  FAIL  (unexpected error)")
        for line in traceback.format_exc().splitlines():
            say("        " + line)
    say(f"  ({time.time() - t0:.1f} s)")


def s1_environment():
    import numpy
    import astropy
    import scipy
    import tkinter
    import settings
    say(f"  Python {sys.version.split()[0]} ({sys.executable})")
    say(f"  NumPy {numpy.__version__}, SciPy {scipy.__version__}, Astropy {astropy.__version__}, Tk {tkinter.TkVersion}")
    check("data folder points at the test folder", settings.data_dir().startswith(TMP))
    import ingest
    check("this computer can tell a running SHOBS-DATA window (its zip working copy is never removed)",
          ingest._pid_running(os.getpid()) and not ingest._pid_running(0))


def s2_names():
    import ingest
    check("night of 01:00 UTC 30 Nov at 81.94° W is 29 Nov",
          ingest.night_of(datetime(2026, 11, 30, 1, 0, tzinfo=timezone.utc), -81.94) == date(2026, 11, 29))
    check("09:00 local next morning still 29 Nov",
          ingest.night_of(datetime(2026, 11, 30, 14, 0, tzinfo=timezone.utc), -81.94) == date(2026, 11, 29))
    check("eastern site (23° E): 03:00 UTC on 2 Dec is the night of 1 Dec",
          ingest.night_of(datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc), 23.0) == date(2026, 12, 1))
    d = date(2026, 11, 29)
    names = (ingest.night_name(d), ingest.night_name(d, "both"), ingest.night_name(d, "iso"))
    check("night folder styles", names == ("29Nov26", "29-30Nov26", "2026-11-29"), ", ".join(names))
    check("existing night folders read in any style",
          all(ingest.night_from_folder(n) == d for n in ("29Nov26", "29-30Nov26", "2026-11-29", "29Nov26 MOBS")))
    check("Windows-safe names", ingest.safe_name('a:b?c') == "a_b_c" and ingest.safe_name("NUL") == "_NUL")
    check("target names match across spellings", ingest.norm_name("HD 219134 b") == ingest.norm_name("HD219134"))


def s3_ingest():
    import ingest
    from tests import synth
    src, lib = os.path.join(TMP, "ssd"), os.path.join(TMP, "W")
    counts = synth.ssd(src)
    synth.library(lib)
    bad = os.path.join(src, "Autorun", "Light", "TOI-2046 b", "Light_TOI-2046 b_60s_0003.fit")
    data = open(bad, "rb").read()
    with open(bad, "wb") as fh:
        fh.write(data[:-3000])
    plan = ingest.scan(src, lib, ask_vsx=lambda _n: None)
    hd = next(g for g in plan.groups if g.label == "HD 219134 b")
    check("HD 219134 b found the existing Variables\\HD219134 folder by sky position",
          hd.folder == os.path.join(lib, "Variables", "HD219134", "29Nov26"), hd.folder)
    check("flats go with the night's targets at the same camera angle", len(hd.flats) == counts["flats"])
    dk = next(g for g in plan.groups if g.kind == "darks")
    check("darks go to Darks\\120 Sec and will replace the old set (with its SHOBS-P masters)",
          dk.folder == os.path.join(lib, "Darks", "120 Sec") and len(dk.old_set) == 3)
    check("Preview folder left out", any("Preview" in n for n in plan.notes))
    check("the frame cut short on the source was found at the scan and stays there (M2)",
          [p for p, _w in plan.cut_short] == [bad] and any("cut short on the source" in n for n in plan.notes))
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    check(f"{res.copied} files copied and verified", res.copied == plan.files and not res.failed)
    check("the damaged frame was not copied into the library",
          not os.path.exists(os.path.join(lib, "Exoplanet", "TOI-2046b", "29Nov26", "Lights", os.path.basename(bad))))
    check("the damaged frame's original is not offered for deletion", bad not in res.verified_sources)
    names = os.listdir(os.path.join(lib, "Darks", "120 Sec"))
    check("old dark set and its masters replaced",
          "SHOBS-P masters" not in names and sorted(n for n in names if n.endswith(".fit"))[0].startswith("Dark_120"))
    check("originals untouched after copying", os.path.exists(os.path.join(src, "Autorun", "Dark",
                                                                             "Dark_120.0s_0000.fit")))
    plan2 = ingest.scan(src, lib, ask_vsx=lambda _n: None)
    res2 = ingest.run(plan2)
    check("a second run finds the copies already there", res2.copied == 0 and res2.already == plan2.files)
    victim = res2.verified_sources[0]                 # 1.4.1 (#8): nothing is read again at deleting, but each copy
    copy = res2.dests[victim][0]                      # must still be there at its proven size: one cut short keeps it
    with open(copy, "r+b") as fh:
        fh.truncate(os.path.getsize(copy) - 1)
    n, left = ingest.delete_originals(res2.verified_sources, res2.dests, sizes=res2.sizes)
    check("a copy no longer at its proven size keeps its original",
          left == [(victim, "its copy in the library is not where it was proven")] and os.path.exists(victim))
    check(f"{n} originals deleted on request (the damaged one kept)",
          os.path.exists(bad) and not os.path.exists(os.path.join(src, "Autorun", "Dark", "Dark_120.0s_0000.fit"))
          and n == len(set(res2.verified_sources)) - 1)
    check("ingest log written", len(ingest.read_ingest_log()) == 2)


def s3m2_fix():
    """M2: lights filed by pointing (OBJECT fixed in the copy, ORIGOBJ kept), the dark check, flats by focus,
    pre-calibrated frames and a frame cut short on the source."""
    from datetime import datetime, timedelta
    import fitsinfo
    import ingest
    from tests import synth
    src, lib = os.path.join(TMP, "ssd2"), os.path.join(TMP, "W2")
    synth.ssd(src)
    synth.library(lib)
    late = [synth.frame(os.path.join(src, "Autorun", "Light", "HD 219134 b", f"Light_late_{i}.fit"), "light",
                        datetime(2026, 11, 30, 1, 10) + timedelta(minutes=i), "HD 219134 b", 21.07, 74.12,
                        exptime=60, seed=300 + i) for i in range(3)]
    plan = ingest.scan(src, lib, ask_vsx=lambda _n: None)
    toi = next(g for g in plan.groups if g.label == "TOI-2046 b")
    check("Autorun lights named HD 219134 b but pointing at TOI-2046 b are filed with TOI-2046 b",
          len(plan.fixes) == 1 and set(late) <= {f.path for f in toi.frames})
    check("the dark check: TOI-2046 b's 60 s lights calibrate with the bias and the 120 s darks scaled",
          any(c[0] == "✔ bias + 120 s darks" for c in toi.all_checks()), "; ".join(c[0] for c in toi.all_checks()))
    res = ingest.run(plan, replace={g.label for g in plan.replacements()})
    copy = os.path.join(toi.folder, "Lights", os.path.basename(late[0]))
    h = fitsinfo.read_header(copy) if os.path.exists(copy) else {}
    check("the library copy's OBJECT is fixed and the old name kept as ORIGOBJ",
          h.get("OBJECT") == "TOI-2046 b" and h.get("ORIGOBJ") == "HD 219134 b")
    check("the original on the source is unchanged", fitsinfo.read_header(late[0]).get("OBJECT") == "HD 219134 b")
    check("the fixed copies are proven, so their originals may be deleted",
          not res.failed and set(late) <= set(res.verified_sources))
    check("a '.75 Sec' darks folder is read as 0.75 s", ingest._exp_of_folder(".75 Sec") == 0.75)
    # flats by focus, pre-calibrated and a header cut short
    src3, lib3 = os.path.join(TMP, "ssd3"), os.path.join(TMP, "W3")
    synth.library(lib3)
    t = datetime(2026, 11, 30, 1, 0)
    for i in range(2):
        synth.frame(os.path.join(src3, "L", f"hd{i}.fit"), "light", t + timedelta(minutes=i), "HD 219134 b",
                    348.47, 57.23, exptime=0.75, extra={"FOCUSPOS": 3600}, seed=i)
        synth.frame(os.path.join(src3, "L", f"toi{i}.fit"), "light", t - timedelta(hours=2, minutes=-i), "TOI-2046 b",
                    21.07, 74.12, exptime=60, extra={"FOCUSPOS": 3000}, seed=10 + i)
        synth.frame(os.path.join(src3, "F", f"fd{i}.fit"), "flat", t + timedelta(hours=4, seconds=i), exptime=0.001,
                    extra={"FOCUSPOS": 3605}, seed=20 + i)
        synth.frame(os.path.join(src3, "F", f"ff{i}.fit"), "flat", t + timedelta(hours=4, seconds=9 + i),
                    exptime=0.001, extra={"FOCUSPOS": 2995}, seed=30 + i)
    synth.frame(os.path.join(src3, "P", "cal.fit"), "light", t, "HD 219134 b", 348.47, 57.23, exptime=0.75,
                extra={"CALSTAT": "BDF"}, seed=40)
    cut = synth.frame(os.path.join(src3, "L", "cut.fit"), "light", t, "HD 219134 b", 348.47, 57.23, seed=41)
    head = open(cut, "rb").read()[:400]
    with open(cut, "wb") as fh:
        fh.write(head)
    plan3 = ingest.scan(src3, lib3, ask_vsx=lambda _n: None)
    hd3 = next(g for g in plan3.groups if g.label == "HD 219134 b")
    toi3 = next(g for g in plan3.groups if g.label == "TOI-2046 b")
    check("flats go with the lights at their focus (600 steps apart: defocused with HD 219134 b, in focus with "
          "TOI-2046 b; the window is 250 steps)",
          sorted(os.path.basename(f.path) for f in hd3.flats) == ["fd0.fit", "fd1.fit"]
          and sorted(os.path.basename(f.path) for f in toi3.flats) == ["ff0.fit", "ff1.fit"])
    check("pre-calibrated frames go to Unsorted, apart from the raw lights",
          any(g.kind == "precal" and len(g.frames) == 1 for g in plan3.groups))
    check("a frame whose header is cut short is found at the scan and stays on the source",
          [p for p, _w in plan3.cut_short] == [cut])


def s3m3_catalogue():
    from datetime import datetime, timedelta
    import catalogue
    from tests import synth
    lib = os.path.join(TMP, "W4")
    synth.library(lib)
    t = datetime(2026, 12, 1, 2, 0)
    for i in range(2):
        synth.frame(os.path.join(lib, "Variables", "HD219134", "30Nov26", "Lights", f"L{i}.fit"), "light",
                    t + timedelta(minutes=i), "HD 219134", 348.47, 57.23, exptime=0.75, seed=i)
    out = os.path.join(lib, "Variables", "HD219134", "30Nov26", "Ouput")
    os.makedirs(out)
    with open(os.path.join(out, "AAVSO_HD_219134_TG_01-DEC-2026_SHOBS-P.txt"), "w") as fh:
        fh.write("#\n")

    def snapshot():
        return sorted((os.path.relpath(os.path.join(r, f), lib), os.path.getsize(os.path.join(r, f)),
                       os.path.getmtime(os.path.join(r, f))) for r, _d, fs in os.walk(lib) for f in fs)
    before = snapshot()
    cat = catalogue.read(lib)
    check("reading the library changes nothing in it", snapshot() == before)
    labels = sorted((n.target, n.night_label) for n in cat.nights)
    check("the catalog finds every night, dated by its lights (noon to noon), not by its folder's name",
          labels == [("HD219134", "30Nov26"), ("HD219134", "5Oct26"), ("TOI-2046b", "5Oct26")])
    n = next(n for n in cat.nights if n.night_label == "30Nov26")
    check("a results folder spelled 'Ouput' is flagged", catalogue.results_words(n).startswith("⚠ In a folder named Ouput"))
    catalogue.write_note(n.folder, "Thin cloud after 2 am")
    check("a night's note is kept in its folder and found by Find a star",
          [x.night_label for x in catalogue.select(catalogue.read(lib), find="thin cloud")] == ["30Nov26"])
    a_file = os.path.join(lib, "Bias", os.listdir(os.path.join(lib, "Bias"))[0])
    if sys.platform == "win32":                       # Windows: one command line, the path always in quotes
        ok = catalogue.reveal_command(a_file).startswith('explorer /select,"') and \
            catalogue.reveal_command(out) == f'explorer "{os.path.normpath(out)}"'
    elif sys.platform == "darwin":                    # Mac: Finder shows the file selected (open -R)
        ok = catalogue.reveal_command(a_file) == ["open", "-R", os.path.normpath(a_file)]
    else:                                             # Linux: the file's folder opened, never the file
        ok = catalogue.reveal_command(a_file) == ["xdg-open", os.path.dirname(os.path.normpath(a_file))]
    check("a link shows a file's place (its folder, the file selected), never opens the file", ok)


def s3m4_ledger():
    from datetime import date
    import catalogue
    import ledger
    lib = os.path.join(TMP, "W4")                       # the 3c library: HD219134 30Nov26 has an AAVSO report
    cat = catalogue.read(lib)
    n = next(n for n in cat.nights if n.night_label == "30Nov26")
    rs = catalogue.ledger_rows(n)
    check("a night's AAVSO report gets a ledger row, pending, going to AAVSO WebObs (Variables)",
          [(r.result, r.status, r.to) for r in rs] == [("AAVSO report", ledger.PENDING, "AAVSO WebObs")])
    check("the Pending filter finds it", n.night_label in [x.night_label for x in catalogue.select(
        cat, results="Pending (not sent yet)")])
    ledger.change(n.folder, catalogue.result_kinds(n), n.work, [rs[0].key], ledger.SENT, day=date(2026, 12, 2),
                  ref="WebObs test")
    n = next(x for x in catalogue.read(lib).nights if x.night_label == "30Nov26")
    check("Mark sent is kept in the night folder (night_ledger.json) and read back",
          os.path.isfile(os.path.join(n.folder, ledger.LEDGER_FILE)) and not catalogue.is_pending(n)
          and catalogue.sent_words(n) == "AAVSO ✔")
    kinds = catalogue.result_kinds(n)
    rs = ledger.add(n.folder, kinds, n.work, "Times of maximum", to="AAVSO campaign team", status=ledger.SENT)
    ledger.change(n.folder, kinds, n.work, [rs[0].key], ledger.NOT_PLANNED)
    rs = ledger.rows(n.folder, kinds, ledger.read(n.folder), n.work)
    check("a row added by hand is kept; Not planned keeps a result out of Pending",
          [(r.result, r.status) for r in rs] == [("AAVSO report", ledger.NOT_PLANNED),
                                                 ("Times of maximum", ledger.SENT)]
          and catalogue.sent_words(next(x for x in catalogue.read(lib).nights if x.night_label == "30Nov26"))
          == "campaign ✔")
    newer = '{"format": 2, "rows": []}'
    with open(os.path.join(n.folder, ledger.LEDGER_FILE), "w", encoding="utf-8") as fh:
        fh.write(newer)
    try:
        ledger.add(n.folder, kinds, n.work, "x")
        kept = False
    except ledger.Unreadable:
        kept = open(os.path.join(n.folder, ledger.LEDGER_FILE)).read() == newer
    check("a ledger written by a newer SHOBS-DATA is left alone", kept)
    with open(os.path.join(n.folder, ledger.LEDGER_FILE), "w", encoding="utf-8") as fh:
        fh.write("{damaged")
    n = next(x for x in catalogue.read(lib).nights if x.night_label == "30Nov26")
    try:
        ledger.change(n.folder, catalogue.result_kinds(n), n.work, [rs[0].key], ledger.PENDING)
        wrote = True
    except ledger.Unreadable:
        wrote = False
    check("a damaged ledger file is said so and never written over",
          bool(n.ledger_problem) and not wrote
          and open(os.path.join(n.folder, ledger.LEDGER_FILE)).read() == "{damaged")


def s3m6_sky():
    """1.3.0: the Sky map's sums and bundled chart (no window, no internet)."""
    from datetime import datetime, timezone
    import skymap
    h = {"NAXIS1": 6248, "NAXIS2": 4176, "CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRVAL1": 122.4153,
         "CRVAL2": 44.4595, "CRPIX1": 2941.26, "CRPIX2": 1947.35, "CD1_1": 6.4722e-05, "CD1_2": -3.6531e-05,
         "CD2_1": 3.6607e-05, "CD2_2": 6.4703e-05, "RA": 122.89797, "DEC": 44.370099, "XPIXSZ": 3.76,
         "FOCALLEN": 2900, "ROTATOR": 209.5}
    when = datetime(2026, 12, 12, 8, 44, tzinfo=timezone.utc)
    fp = skymap.footprint(h, when)
    check("a plate-solved frame is placed by its solve, centered on the frame (not on CRVAL), 28' x 19'",
          fp["by"] == "solve" and 0.5 < float(skymap.separation(fp["ra"], fp["dec"], 122.4153, 44.4595)) * 60 < 2
          and abs(fp["w"] * 60 - 27.9) < 0.3 and abs(fp["h"] * 60 - 18.6) < 0.3)
    mount = skymap.footprint({k: v for k, v in h.items() if not k.startswith(("C", "A_", "B_"))}, when)
    check("without a solve, the mount's position of date is brought to J2000 (within 3' of the solve)",
          mount["by"] == "mount" and float(skymap.separation(mount["ra"], mount["dec"], fp["ra"], fp["dec"])) * 60 < 3)
    ra, dec, mag = skymap.load_bright()
    lines, mw = skymap.load_lines(), skymap.load_milky_way()
    check("the bundled sky chart reads: stars to magnitude 8, constellation figures, Milky Way",
          len(ra) > 40000 and mag.max() <= 8.0 and len(lines["names"]) == 89 and mw.shape == (360, 720))
    v = skymap.View(300, 160)
    x, y, _ = v.forward(10.0, 20.0)
    r, d, ok = v.inverse(x, y)
    check("the map's projection goes there and back", bool(ok) and float(skymap.separation(r, d, 10.0, 20.0)) < 1e-6)


def s3m7_as_flats():
    """1.4.0 (#7): lights the camera saved as flats."""
    import numpy as np
    from astropy.io import fits
    import fitsinfo
    import ingest
    from tests import asflat_synth as A
    src, lib = os.path.join(TMP, "asflatE"), os.path.join(TMP, "asflatW")
    made = A.night_15dec(src)
    A.library(lib)
    before = {p: open(p, "rb").read() for p in made["hd"][:3]}
    plan = ingest.scan(src, lib, ask_vsx=lambda _n: None)
    tx = plan.type_fixes[0] if plan.type_fixes else None
    check("30 frames labeled Flat found as lights of HD219134, every sign agreeing, ticked",
          tx is not None and tx.on and tx.agree and tx.n == 30 and tx.filed_as == "HD219134")
    hd = next((g for g in plan.groups if g.kind == "target" and g.label == "HD219134"), None)
    check("filed on the 15 Dec night with its own dawn flats (58.3 ms, by focus)",
          hd is not None and ingest.night_name(hd.night, "start") == "15Dec26" and hd.count("light") == 30
          and {round(f.exptime, 4) for f in hd.flats} == {0.0583})
    res = ingest.run(plan)
    lights = os.path.join(lib, "Variables", "HD219134", "15Dec26", "Lights")
    names = sorted(os.listdir(lights)) if os.path.isdir(lights) else []
    check("copied and proven, named Light_…", not res.failed and len(names) == 30
          and all(n.startswith("Light_750.0ms_") for n in names))
    h = fitsinfo.read_header(os.path.join(lights, names[0])) if names else {}
    check("the copy says IMAGETYP Light, ORIGTYPE Flat, OBJECT HD219134",
          h.get("IMAGETYP") == "Light" and h.get("ORIGTYPE") == "Flat" and h.get("OBJECT") == "HD219134")
    orig = os.path.join(src, "Autorun", "Flat", "Flat_" + names[0][len("Light_"):]) if names else ""
    check("the pixels are the original's, and the originals are unchanged",
          bool(names) and np.array_equal(fits.getdata(os.path.join(lights, names[0])), fits.getdata(orig))
          and all(open(p, "rb").read() == b for p, b in before.items()))
    plan2 = ingest.scan(src, lib, ask_vsx=lambda _n: None, type_choice={made["hd"][0]: False})
    sets = [st.label() for g in plan2.groups if g.kind == "target" for st in ingest.flat_sets(g.flats)]
    check("unticked: they stay flats, apart from the 58.3 ms set (split by exposure)",
          not plan2.type_fixes[0].on and any("58.3 ms" in s for s in sets) and any("0.75 s" in s for s in sets))


def s3n_lco():
    """1.4.2 (#15): two LCO telescopes' runs of one star on one night, each with its own calibration, packed as delivered."""
    import fitsinfo
    import ingest
    from tests import lco_sample
    src, lib = os.path.join(TMP, "lco"), os.path.join(TMP, "W_lco")
    os.makedirs(src)
    os.makedirs(os.path.join(lib, "Variables", "TOI-1469"))
    kinds = (("EXPOSE", "2026-12-20T02:20:27", "e", 210), ("BIAS", "2026-12-20T00:01:00", "b", 1),
             ("SKYFLAT", "2026-12-20T13:26:48", "f", 734), ("SKYFLAT", "2026-12-21T00:15:00", "f", 58))
    for scope, cam in (("0m4-14", "sq31"), ("0m4-15", "sq41")):
        for kind, when, c, num in kinds:
            lco_sample.write(os.path.join(src, f"elp-{cam}-20261219-{num:04d}-{c}00.fits.fz"), OBSTYPE=kind, TELESCOP=scope,
                             INSTRUME=cam, **{"DATE-OBS": when})
    plan = ingest.scan(src, lib, ask_vsx=lambda _n: None)
    rows = {os.path.relpath(g.folder, lib).replace(os.sep, "/"): g for g in plan.groups}
    check("two telescopes, two rows, each in its own folder",
          sorted(rows) == ["Variables/TOI-1469/LCO/Texas sq31/19Dec26", "Variables/TOI-1469/LCO/Texas sq41/19Dec26"],
          ", ".join(rows))
    check("each with its own bias, and its dusk flats apart from its dawn flats", all(
        g.count("bias") == 1 and sorted(ingest._sub(g, f) for f in g.flats) == ["Flats", "Flats dusk"] and
        {f.lco for f in g.frames + g.flats} == {g.lco} for g in plan.groups))
    res = ingest.run(plan)
    made = os.path.join(lib, "Variables", "TOI-1469", "LCO", "Texas sq31", "19Dec26", "Lights")
    names = os.listdir(made) if os.path.isdir(made) else []
    same = names and open(os.path.join(made, names[0]), "rb").read() == open(os.path.join(src, names[0]), "rb").read()
    check("copied packed (.fits.fz), byte for byte, and proven", not res.failed and len(res.verified_sources) == 8 and bool(same))
    check("read back from the packed copy", bool(names) and fitsinfo.frame_kind(fitsinfo.read_header(
        os.path.join(made, names[0]))) == "light")


def s4_window():
    if os.name != "nt" and not os.environ.get("DISPLAY"):
        say("  (no display here: skipped)")
        return
    import data_app
    app = data_app.App(testing=True)
    try:
        app.update()
        check("window opens on the first-run page", app.page_index == data_app.SETTINGS_PAGE)
        for i in range(len(data_app.PAGES)):
            app.prefs["library"] = TMP
            app.show_page(i)
            app.update()
        check("every page shows", True)
    finally:
        app.destroy()


def s3m5_quality():
    import numpy as np
    from astropy.io import fits
    from datetime import timedelta
    import qc
    import shobs_profile as sp
    check("shobs_profile.py is the shared 1.2.0 copy and checks itself",
          sp.SHOBS_PROFILE_VERSION == "1.2.0" and sp.self_check() == [], ", ".join(sp.self_check()))
    folder = os.path.join(TMP, "qcW", "Variables", "Star", "2Dec26")
    lights = os.path.join(folder, "Lights")
    os.makedirs(lights)
    rng = np.random.default_rng(1)
    ny, nx, scale = 120, 160, 2.0 / 3600
    sx, sy, sf = rng.uniform(8, nx - 8, 30), rng.uniform(8, ny - 8, 30), 10 ** rng.uniform(3.6, 5.0, 30)
    yy, xx = np.mgrid[0:ny, 0:nx]
    t = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)
    paths = []
    for i in range(24):
        flip = i >= 12
        dim = 1.0 if 4 <= i < 8 else 0.0
        img = np.full((ny, nx), 800.0)
        for x, y, f in zip(sx, sy, sf * 10 ** (-0.4 * dim)):
            x, y = (nx - 1 - x, ny - 1 - y) if flip else (x, y)
            img += f / (2 * np.pi * 1.1 ** 2) * np.exp(-0.5 * (((xx - x) / 1.1) ** 2 + ((yy - y) / 1.1) ** 2))
        h = fits.Header()
        sg = -1 if flip else 1
        h.update({"CTYPE1": "RA---TAN", "CTYPE2": "DEC--TAN", "CRVAL1": 42.05, "CRVAL2": 50.88,
                  "CRPIX1": (nx + 1) / 2, "CRPIX2": (ny + 1) / 2, "CD1_1": -scale * sg, "CD2_2": scale * sg,
                  "CD1_2": 0.0, "CD2_1": 0.0, "EXPTIME": 60.0, "DATE-OBS": t.strftime("%Y-%m-%dT%H:%M:%S"),
                  "IMAGETYP": "Light", "OBJECT": "Star"})
        p = os.path.join(lights, f"Light_{i:04d}.fit")
        fits.PrimaryHDU(rng.poisson(img).astype(np.uint16), h).writeto(p)
        paths.append(p)
        t += timedelta(minutes=30 if i == 11 else 2)
    before = {p: open(p, "rb").read() for p in paths}
    res = qc.check(paths, "Star", {}, ask=lambda _n: None)
    lost = [f["starlight_lost_mag"] for f in res["frames"]]
    check("four clouded frames found, about 1 mag each", res["n_cloud"] == 4 and
          all(abs(v - 1.0) < 0.15 for v in lost[4:8]), str([round(v, 2) for v in lost]))
    check("the meridian flip is named, not taken for cloud", res["gaps"] and res["gaps"][0]["meridian_flip"])
    check("verdict Worth reducing (4 of 24 cloud-hit is under the default 20 %)", res["verdict"] == qc.OK,
          res["verdict"])
    qc.write(folder, res)
    check("the results file reads back", qc.read(folder)["verdict"] == res["verdict"])
    check("the frames were not changed", all(open(p, "rb").read() == b for p, b in before.items()))
    check("nothing else written into the night folder", sorted(os.listdir(folder)) == ["Lights", qc.RESULT_NAME])
    check("J-names give the target's place", qc.coords_from_name("2MASS J02481220+5052548") is not None)


def s5_yours():
    import json
    p = os.path.join(REAL_DATA, "data_settings.json")
    if not os.path.isfile(p):
        say("  (no SHOBS-DATA settings yet: the first run asks for the library)")
        return
    try:
        with open(p, encoding="utf-8") as fh:
            s = json.load(fh)
    except (OSError, ValueError) as exc:
        say(f"  settings unreadable: {exc}")
        return
    lib = s.get("library") or ""
    say(f"  library: {lib or '(not chosen)'}" + ("" if not lib or os.path.isdir(lib) else "  (not reachable now)"))
    if lib and os.path.isdir(lib):
        for sub in ("Exoplanet", "Variables", "Discovery", "Darks", "Bias"):
            d = os.path.join(lib, sub)
            say(f"    {sub}: " + (f"{len(os.listdir(d))} item(s)" if os.path.isdir(d) else "not there yet"))


def _downloads() -> str:
    """Fable review X-5 (as SHOBS-P and SHOBS-SCHED): the user's Downloads folder, Windows' Downloads known folder even
    when it was moved to another drive; else ~/Downloads, else the home folder."""
    if os.name == "nt":
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]
            u = uuid.UUID("{374DE290-123F-4565-9164-39C4925E467B}")      # FOLDERID_Downloads
            g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8).from_buffer_copy(u.bytes[8:]))
            buf = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0:
                path = buf.value
                ctypes.windll.ole32.CoTaskMemFree(buf)
                if path and os.path.isdir(path):
                    return path
        except Exception:
            pass
    p = os.path.join(os.path.expanduser("~"), "Downloads")
    return p if os.path.isdir(p) else os.path.expanduser("~")


def s6_shared():
    import shared_check
    problems = shared_check.check()
    check("shared files match shared_manifest.json", problems == [], "; ".join(problems))


def main() -> None:
    import settings
    say(f"SHOBS-DATA self-test, version {settings.APP_VERSION}, {time.strftime('%Y-%m-%d %H:%M')}")
    section("1  Environment", s1_environment)
    section("2  Names and nights", s2_names)
    section("3  A whole ingest (synthetic SSD and library)", s3_ingest)
    section("3b M2: fixing what the capture got wrong", s3m2_fix)
    section("3c M3: the catalog", s3m3_catalogue)
    section("3d M4: the ledger", s3m4_ledger)
    section("3e M5: the quality check", s3m5_quality)
    section("3f 1.3.0: the Sky map", s3m6_sky)
    section("3g 1.4.0: lights saved as flats", s3m7_as_flats)
    section("3h 1.4.2: Las Cumbres Observatory frames", s3n_lco)
    section("4  The window", s4_window)
    section("5  Your settings and library (read only)", s5_yours)
    section("6  The shared files", s6_shared)


def finish() -> int:
    """Kit 1.0.3 contract (Fable review X-5): a 'RESULT: ...' last line and exit 0 all passed, 10 some checks failed,
    11 the test itself crashed; the launchers read both. The log goes beside this file and to the Downloads folder."""
    say("")
    say("RESULT: " + ("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED: " + "; ".join(FAILS)))
    text = OUT.getvalue()
    for path in (os.path.join(HERE, "selftest_log.txt"), os.path.join(_downloads(), "SHOBS-DATA_selftest_log.txt")):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        except OSError:
            pass
    shutil.rmtree(TMP, ignore_errors=True)
    return 0 if not FAILS else (11 if "crash" in FAILS else 10)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        say("")
        say("CRASHED:")
        say(traceback.format_exc())
        FAILS.append("crash")
    code = finish()
    if code == 0:
        sys.exit(0)
    if code == 11:
        sys.exit(11)
    sys.exit(10)
