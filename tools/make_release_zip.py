"""Builds the SHOBS-DATA release zip (1.1.0, Fable review DATA-16 / X-7; from SHOBS-P's and SHOBS-FLUX's tool).

    python3 tools/make_release_zip.py [OUT.zip] [--src REPO] [--top shobs_data]

Zips the app files of the repository into one top folder (shobs_data/) and stores Unix permissions with each file,
so the Linux and Mac launchers (*.sh, *.command) stay executable when the zip is unpacked with Archive Utility on a
Mac or unzip on Linux (0755 for those, 0644 for the rest). Windows ignores them.

What goes in: the files git tracks (git is required), minus what is for developers only: docs/ (the manual goes out
as its own PDF), tools/, .github/, .gitignore, .gitattributes, and run-time leftovers (__pycache__, *.pyc,
selftest_log.txt). tests/ GOES IN: the self-test builds its synthetic SSD, library and star fields with
tests/synth.py (sections 3 to 3e), so a zip without it would fail its own self-test on a healthy install.

It refuses to build when:
  * an app file (*.py, *.sh, *.command, *.ps1, *.bat, requirements.txt, shared_manifest.json, tests/*.py) is not
    tracked by git, or is tracked but changed and not committed (the zip would not be the commit);
  * a shared file differs from shared_manifest.json (the self-test's own check would fail: run the build kit's
    sync_shared.py, never edit the file here), or the manifest names a file the zip does not hold;
  * tests/synth.py, tests/asflat_synth.py (1.4.0) or tests/__init__.py is missing, or a Sky map data file (skydata/,
    1.3.0);
  * README.md's versions paragraph (**Version X**) or CITATION.cff does not carry settings.APP_VERSION, or
    CITATION.cff's date-released is not today (the release day).
The list of files is printed, so check it against the previous release before attaching the zip.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import zipfile

TOP_DIRS_OUT = {"docs", "tools", ".github", ".git", "__pycache__"}
FILES_OUT = {".gitignore", ".gitattributes", "selftest_log.txt"}
PATTERNS_OUT = ("*.pyc", "*.log", "*.zip", "*~", ".DS_Store")
EXECUTABLE = ("*.sh", "*.command")
APP_PATTERNS = ("*.py", "*.sh", "*.command", "*.ps1", "*.bat", "requirements.txt", "shared_manifest.json")
SELFTEST_NEEDS = ("tests/__init__.py", "tests/synth.py",
                  "tests/lco_sample.py",        # 1.4.2: section 3h's LCO frames
                  "tests/asflat_synth.py",       # 1.4.0: section 3g's night of lights saved as flats
                  # 1.3.0: the Sky map's offline chart and its licenses
                  "skydata/sky_stars.bin.gz", "skydata/sky_lines.json", "skydata/sky_milkyway.bin.gz",
                  "skydata/README.md")


def git_files(src: str, *extra: str) -> list[str] | None:
    """git ls-files in src (paths with forward slashes), or None when src is not a git checkout / git is missing."""
    try:
        out = subprocess.run(["git", "-C", src, "ls-files", "-z"] + list(extra), capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [n for n in out.decode("utf-8").split("\0") if n]


def is_app_file(rel: str) -> bool:
    parts = rel.split("/")
    if len(parts) == 1:
        return any(fnmatch.fnmatch(rel, p) for p in APP_PATTERNS)
    return parts[0] == "tests" and len(parts) == 2 and rel.endswith(".py")


def untracked_app_files(src: str) -> list[str]:
    others = git_files(src, "--others", "--exclude-standard") or []
    return sorted(n for n in others if is_app_file(n))


def changed_app_files(src: str) -> list[str]:
    return sorted(n for n in (git_files(src, "--modified") or []) if is_app_file(n))


def wanted(rel: str) -> bool:
    parts = rel.split("/")
    if parts[0] in TOP_DIRS_OUT or "__pycache__" in parts:
        return False
    name = parts[-1]
    if len(parts) == 1 and name in FILES_OUT:
        return False
    return not any(fnmatch.fnmatch(name, p) for p in PATTERNS_OUT)


def app_version(src: str) -> str:
    with open(os.path.join(src, "settings.py"), encoding="utf-8") as fh:
        for line in fh:
            m = re.match(r'APP_VERSION = "([^"]+)"', line)
            if m:
                return m.group(1)
    return ""


def gate(src: str, names: list) -> list[str]:
    """Every reason the zip of `names` would not be a working release ([] when it would)."""
    problems = []
    for need in SELFTEST_NEEDS:
        if need not in names:
            problems.append(f"{need} is not in the zip: the app or its self-test needs it")
    sys.path.insert(0, src)
    try:
        import shared_check
        for text in shared_check.check(src):
            problems.append(text + ": the zip's self-test would fail. Run the build kit's sync_shared.py on this "
                                   "folder (shobs-build-kit), never edit the file here")
    except Exception as exc:
        problems.append(f"the shared-files check could not run ({exc})")
    finally:
        sys.path.remove(src)
    try:
        with open(os.path.join(src, "shared_manifest.json"), encoding="utf-8") as fh:
            rows = [r.get("file") for r in json.load(fh).get("files") or []]
        problems += [f"shared_manifest.json lists {r}, which the zip does not hold" for r in rows if r not in names]
    except (OSError, ValueError) as exc:
        problems.append(f"shared_manifest.json can't be read ({exc})")
    ver = app_version(src)
    if not ver:
        problems.append("settings.py has no APP_VERSION line")
    else:
        with open(os.path.join(src, "README.md"), encoding="utf-8") as fh:
            head = fh.read(3000)
        with open(os.path.join(src, "CITATION.cff"), encoding="utf-8") as fh:
            cff = fh.read()
        if f"**version {ver}**" not in head.lower():
            problems.append(f"README.md does not open its versions with **Version {ver}** (bump it for the release)")
        if not re.search(rf'^version:\s*"?{re.escape(ver)}"?\s*$', cff, re.M):
            problems.append(f"CITATION.cff's version is not {ver} (bump it for the release)")
    return problems


def release_day(src: str) -> list[str]:
    """Review R1-12: CITATION.cff's date-released is the day the release is built (set it on release day)."""
    import datetime
    with open(os.path.join(src, "CITATION.cff"), encoding="utf-8") as fh:
        m = re.search(r"^date-released:\s*(\S+)", fh.read(), re.M)
    today = datetime.date.today().isoformat()
    if not m or m.group(1).strip("'\"") != today:
        return [f"CITATION.cff's date-released is {m.group(1) if m else 'missing'}, not today ({today}): set it to "
                "the release day"]
    return []


def main() -> int:
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", nargs="?", default="SHOBS-DATA_release.zip", help="zip to write (default SHOBS-DATA_release.zip)")
    ap.add_argument("--src", default=here, help="the repository folder (default: the one this tool is in)")
    ap.add_argument("--top", default="shobs_data", help="top folder inside the zip")
    args = ap.parse_args()

    src = os.path.abspath(args.src)
    tracked = git_files(src)
    if not tracked:
        print("%s is not a git checkout (or git is missing): the zip is built from git's list of files only." % src)
        return 2
    bad = [f"{n} is not tracked by git, so it would be left out of the zip. Commit it (or delete it)."
           for n in untracked_app_files(src)]
    bad += [f"{n} has changes that are not committed: the zip would not be the commit. Commit them first."
            for n in changed_app_files(src)]
    names = sorted(n for n in tracked if wanted(n) and os.path.isfile(os.path.join(src, n)))
    if "data_app.py" not in names:
        print("data_app.py is not in %s: is --src the SHOBS-DATA folder?" % src)
        return 2
    bad += gate(src, names)
    bad += release_day(src)
    if bad:
        for text in bad:
            print("PROBLEM: " + text)
        return 1
    problems = []
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        top = zipfile.ZipInfo(args.top + "/", date_time=time.localtime()[:6])
        top.create_system = 3
        top.external_attr = (0o40755 << 16) | 0x10  # a folder, rwxr-xr-x (+ the MS-DOS folder flag)
        zf.writestr(top, b"")
        for rel in names:
            path = os.path.join(src, rel)
            with open(path, "rb") as fh:
                data = fh.read()
            executable = any(fnmatch.fnmatch(rel.split("/")[-1], p) for p in EXECUTABLE)
            if executable and b"\r\n" in data:
                problems.append(rel + " has Windows (CRLF) line endings: bash cannot run it")
            info = zipfile.ZipInfo(args.top + "/" + rel, date_time=time.localtime(os.path.getmtime(path))[:6])
            info.create_system = 3  # Unix, so unzip and Archive Utility apply the permissions below
            info.external_attr = (0o100000 | (0o755 if executable else 0o644)) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
            print("  %s %s" % ("0755" if executable else "0644", rel))
    print("%d files -> %s (top folder %s/)" % (len(names), os.path.abspath(args.out), args.top))
    for p in problems:
        print("PROBLEM: " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
