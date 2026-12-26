"""SHOBS-DATA M1: verified ingest (the core; no windows here, so tests and the self-test drive it directly).

  scan(source, library, style, step)     → Plan: every FITS frame in the source, sorted by its header into groups
  Plan.replacements()                    → the dark/bias folders whose old set a new set will replace (ask first)
  run(plan, step, cancel, replace=...)   → Result: copy, verify, put in place, then replace old sets as agreed
  delete_originals(paths)                → remove the source files that verified (only after the user says so)

The library (John, 30 Nov 2026), e.g. W:\\ :
  <library>\\Exoplanet|Variables|Discovery\\<target>\\<night>\\Lights and \\Flats   (dark flats go with the flats)
  <library>\\Darks\\<exposure> (e.g. "120 Sec")   and   <library>\\Bias      shared by every night and every kind of work
  <library>\\Unsorted\\<night>\\Flats              flats from a night with no lights to go with
  <library>\\<work>\\<target>\\LCO\\<site camera>\\<night>   1.4.2: a Las Cumbres Observatory run, with its own bias,
                                                 darks and flats (lco_ingest.py)
A night is the LOCAL date at the start of the night, noon to noon: from DATE-OBS (UTC) and the header's site longitude
(SITELONG, local mean solar time), so it is right anywhere in the world; without SITELONG the computer's time zone.
A target already in the library is found by sky position (within MATCH_DEG), then by name, so "HD 219134 b" on the
frames goes into the existing HD219134 folder, wherever it is. A new target goes under its Work guess (lookup.py).
A new dark or bias set REPLACES the old set in its folder (John, 30 Nov 2026), only after the user agrees and only once
every new frame has verified: the new set is copied into a staging folder first, the old set (and SHOBS-P's masters
and TransitLab's Debayered copies made from it) goes to the Recycle Bin, then the new set moves in.
Every copy is verified: size, SHA-256 checksum of the copy read back against the original, the header to its END
card, and the full pixel data (its length from BITPIX/NAXIS, and decoded by Astropy). Originals are never changed."""
from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
import threading
import zipfile
import zlib
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import fitsinfo
import lco_ingest
import lookup
import settings
import shobs_data_link

FITS_EXT = (".fit", ".fits", ".fts") + fitsinfo.FZ_EXT   # 1.4.2 (#15): LCO's fpacked frames, kept packed
SOURCE_EXT = FITS_EXT + fitsinfo.GZ_EXT              # a source may hold MOBS frames gzipped (.FITS.gz)
SKIP_DIRS = {"preview", "live", "thumbnail", "thumbnails", "shobs-p masters", "debayered", "$recycle.bin",
             "system volume information", "_staging_shobs-data",
             # the ASIAIR's own working folders, never the user's frames: the guide camera's dark library (the ASIAIR
             # needs it for guiding, so it must never be copied or offered for deleting) and its stacks
             "guidingdarklibrary", "stacked", "batch_stack_tmp"}
ROOT_SKIP = {"log", "video"}                          # the ASIAIR's logs and videos: skipped at the source's top only
ASIAIR_OWN = {"guidingdarklibrary": "the guide camera's dark library (GuidingDarkLibrary)", "stacked": "Stacked",
              "batch_stack_tmp": "batch_stack_tmp", "log": "log", "video": "Video"}
NEVER_SOURCE = {"guidingdarklibrary", "stacked", "batch_stack_tmp"}   # a source inside one of these is refused
DERIVED_DIRS = ("SHOBS-P masters", "Debayered")      # made from a dark/bias set: replaced with it
WORK_DIRS = lookup.WORKS
MATCH_DEG = 0.3                                       # same target: pointing within this (frames are ~0.5° wide)
# M2 (John, 30 Nov 2026): lights whose pointing is far from the rest of their OBJECT name's lights are filed by where
# they point (ASIAIR Autorun starting a target under the last one's name)
SPLIT_DEG = 1.0                                       # this far from the name's median pointing: not that target
FIX_MATCH_DEG = MATCH_DEG                             # and this close to another target: that target (the same
                                                      # radius that finds a library folder, so the two never disagree)
FLAT_FOCUS_STEPS = settings.FLAT_FOCUS_DEFAULT       # flats go with lights within this many focuser steps (the
                                                      # default; a setting: Settings › Flats, plan.flat_focus)
DARK_TEMP_NOTE = 2.0                                  # darks this many °C off the lights': a plain note
CHUNK = 8 * 1024 * 1024
STAGING = "_staging_SHOBS-DATA"
OUTPUT_DIR = "Output"                                 # each target night folder gets one, empty, for the results
MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def undated_words(n: int) -> str:
    return (f"⚠ {nof(n, 'frame')} with no DATE-OBS (or one that can't be read) {'goes' if n == 1 else 'go'} to an Undated "
            "night folder.")


def nof(n: int, one: str, many: str | None = None) -> str:
    """'1 frame' / '3 frames'."""
    return f"{n} {one if n == 1 else (many or one + 's')}"


def found_words(groups) -> str:
    """What a scan found, by kind, for the status line: '2 targets, 1 dark set and 1 bias set' (John 1 Dec: not
    '4 rows')."""
    words = {"target": ("target", None), "darks": ("dark set", None), "bias": ("bias set", None),
             "flats": ("flat set with no lights", "flat sets with no lights"),
             "precal": ("set of pre-calibrated frames", "sets of pre-calibrated frames")}
    counts: dict = {}
    for g in groups:
        counts[g.kind] = counts.get(g.kind, 0) + 1
    parts = [nof(counts[k], *words[k]) for k in words if counts.get(k)]
    parts += [nof(n, "other row") for k, n in counts.items() if k not in words]
    if not parts:
        return "nothing"
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


# ---- names ----------------------------------------------------------------------------------------------------------
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(name: str, fallback: str = "Unnamed") -> str:
    """A name Windows accepts as one folder or file name: no <>:"/\\|?* or control characters, no trailing dot or
    space, not a reserved device name (CON, NUL, COM1…)."""
    n = _BAD.sub("_", str(name or "")).strip().rstrip(". ")
    if not n:
        n = fallback
    if n.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                                   *(f"LPT{i}" for i in range(1, 10))}:
        n = "_" + n
    if len(n) > 120:                                  # cut the stem, keep the extension (.fit)
        stem, ext = _split_ext(n)
        ext = ext if len(ext) <= 8 else ""
        n = stem[:120 - len(ext)].rstrip(". ") + ext
    return n


def norm_name(name: str) -> str:
    """For matching target names: the shared link file's rule (shobs_data_link.norm_name, 1.2.0), so SHOBS-DATA files a
    target exactly as SHOBS-SCHED and the others look it up ("HD 219134 b", "HD219134" -> "hd219134"; "TOI-2046 b",
    "TOI-2046b" -> "toi2046"; "55 Cnc e" -> "55cnc"; "SN 2024b" and "SN 2024c" stay apart)."""
    return shobs_data_link.norm_name(name)


def exact_name(name: str) -> str:
    """A target name with only case, spaces, hyphens and other punctuation ignored: the planet letter and the TOI/KOI
    candidate number are kept ("TOI-1234.01" -> "toi123401", "TOI-1234.02" -> "toi123402"). 1.2.0 (Fable D120-5): a
    folder of exactly this name is found before the shared rule's looser match, which makes the two candidates one."""
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


SITE = {"utc_offset": None,      # 1.1.0 (DATA-10a): the site's UTC offset in hours from Settings (None: by longitude)
        "night_style": "start"}  # 1.1.0 (DATA-11): the night-name style from Settings, for every name the app shows


def _at_this_site(sitelong) -> bool:
    """Fable review R1-4: the site clock (Settings) is for your own frames. A frame whose longitude puts it more than 3
    hours of solar time from that clock (a MicroObservatory night from Arizona, a friend's frames) keeps its own
    longitude's night. Wrapped round the date line: Samoa's -171.8° is 0.45 h from UTC+13."""
    if sitelong is None or not -180.0 <= sitelong <= 360.0:
        return True
    lon = sitelong - 360.0 if sitelong > 180.0 else sitelong
    diff = abs(lon / 15.0 - SITE["utc_offset"]) % 24.0
    return min(diff, 24.0 - diff) <= 3.0


def day_name(d: date) -> str:
    """A date that is not a night (a ledger's sent date, today): 2026-12-01 for the ISO style, else 1Dec26."""
    return d.isoformat() if SITE["night_style"] == "iso" else night_name(d, "start")


def night_of(when: datetime | None, sitelong: float | None) -> date | None:
    """The night a frame belongs to: the local date at the start of the night (noon to noon). The site's clock is the
    UTC offset set in Settings when there is one (1.1.0, Fable review DATA-10: near the date line, in Samoa or
    Kiritimati, the civil date is a day off the solar one), else the frame's longitude (local mean solar time), else
    the computer's time zone."""
    if when is None:
        return None
    if SITE["utc_offset"] is not None and _at_this_site(sitelong):
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        local = when.astimezone(timezone.utc) + timedelta(hours=SITE["utc_offset"])
        return (local - timedelta(hours=12)).date()
    if sitelong is not None and -180.0 <= sitelong <= 360.0:
        lon = sitelong - 360.0 if sitelong > 180.0 else sitelong
        local = when + timedelta(hours=lon / 15.0)
        return (local - timedelta(hours=12)).date()
    local = when.astimezone()                       # the computer's time zone
    return (local - timedelta(hours=12)).date()


def night_name(d: date, style: str | None = None) -> str:
    """29Nov26 (start: the date the night starts, the default), 29-30Nov26 (both), 2026-11-29 (iso). With no style,
    the one chosen in Settings (1.1.0, Fable review DATA-11: the Catalogue, the Quality list, the ledger and the
    status lines named a night 29Nov26 though the folder on disk said 2026-11-29)."""
    style = style or SITE["night_style"]
    if style == "iso":
        return d.isoformat()
    yy = f"{d.year % 100:02d}"
    if style == "both":
        n = d + timedelta(days=1)
        if n.month == d.month:
            return f"{d.day}-{n.day}{MON[d.month - 1]}{yy}"
        if n.year == d.year:
            return f"{d.day}{MON[d.month - 1]}-{n.day}{MON[n.month - 1]}{yy}"
        return f"{d.day}{MON[d.month - 1]}{yy}-{n.day}{MON[n.month - 1]}{n.year % 100:02d}"
    return f"{d.day}{MON[d.month - 1]}{yy}"


def night_from_folder(name: str) -> date | None:
    """The night an existing night folder holds, in any of the styles (29Nov26, 29-30Nov26, "17-18Oct 26",
    30Nov-1Dec26, 2026-11-29, "15Nov26 MOBS (Joanna)") and as named by hand (29Nov2026, "29 Nov 2026", 20261129,
    29Nov26_run2): the shared link file's reader, so SHOBS-DATA and the apps that read its library agree."""
    return shobs_data_link.night_from_folder(name)


def exposure_folder_name(seconds: float) -> str:
    return f"{seconds:g} Sec"


def _exp_of_folder(name: str) -> float | None:
    m = re.match(r"^\s*(\d+(?:\.\d*)?|\.\d+)\s*(s|sec|secs|seconds?)?\s*$", name, re.I)   # ".75 Sec" too
    return float(m[1]) if m else None


def sep_deg(ra1, dec1, ra2, dec2) -> float:
    r = math.radians
    c = (math.sin(r(dec1)) * math.sin(r(dec2)) + math.cos(r(dec1)) * math.cos(r(dec2)) * math.cos(r(ra1 - ra2)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


# ---- frames ---------------------------------------------------------------------------------------------------------
@dataclass
class Frame:
    path: str
    size: int
    kind: str
    obj: str = ""
    when: datetime | None = None
    night: date | None = None
    exptime: float | None = None
    gain: float | None = None
    temp: float | None = None
    binning: int = 1
    ra: float | None = None
    dec: float | None = None
    rotator: float | None = None
    filter: str = ""
    sitelong: float | None = None
    date_only: bool = False
    offset: float | None = None
    focus: float | None = None
    precal: str = ""             # why it looks already calibrated ("" = raw)
    shot_as: str = ""            # M2: OBJECT as shot, when the pointing says it is another target
    new_obj: str = ""            # M2: the OBJECT its library copy gets ("" = unchanged)
    fixed_from: str = ""         # M2: the row (name) it was moved from
    fix_kind: str = ""           # M2: "carry" or "first" (see NameFix)
    checksum: bool = False       # a CHECKSUM card: its copy stays byte for byte (OBJECT not rewritten)
    mobs: bool = False           # a MicroObservatory frame (its night folder is '<night> MOBS', its darks stay with it)
    imagetyp: str = ""           # 1.4.0 (#7): IMAGETYP as shot ("Flat")
    equinox: float | None = None # 1.4.0: EQUINOX / EPOCH of RA, DEC (None: the ASIAIR's mount position, of date)
    solved: bool = False         # 1.4.0: the pointing is a plate solution's (CRVAL, J2000)
    as_light: bool = False       # 1.4.0 (#7): labeled a flat but filed as a light (lights saved as flats)
    type_obj: str = ""           # 1.4.0: the OBJECT its library copy gets (the header had none; "" = none known)
    type_there: bool = False     # 1.4.0 (Fable 140R3-1): its type-fixed copy is already where it goes
    row_label: str = ""          # 1.4.0: the row of a run with no name (where the run starts: one row for all of it)
    lco: tuple | None = None     # 1.4.2 (#15): (site, telescope, camera) of a Las Cumbres Observatory frame
    session: str = ""            # 1.4.2: "dawn" / "dusk" for an LCO sky flat
    shape: tuple | None = None   # 1.4.2: (NAXIS1, NAXIS2)
    cam: dict | None = None      # 1.4.2 (#13): which camera (fitsinfo.camera_id)
    as_target: object = None     # 1.4.0 (Fable 140R2-2): the library Target the fix chose (None: none), for its row


def frame_from_header(path: str, h: dict, size: int) -> Frame | None:
    kind = fitsinfo.frame_kind(h, path)
    lco = lco_ingest.scope_of(h)                      # 1.4.2 (#15)
    if kind is None and lco and fitsinfo.precalibrated(h):
        kind = "lco"                                  # LCO's bad-pixel mask
    if kind is None:
        return None
    when, dated = fitsinfo.date_obs_info(h)          # dated: a date with no time at all: that date is the night
    ra, dec = fitsinfo.ra_dec(h)
    b = fitsinfo.num(h, "XBINNING", "CCDXBIN")
    lon = fitsinfo.longitude(h, path)
    nx, ny = fitsinfo.num(h, "NAXIS1"), fitsinfo.num(h, "NAXIS2")
    return Frame(path=path, size=size, kind=kind, obj=str(h.get("OBJECT") or "").strip(), when=when,
                 lco=lco, session=lco_ingest.session_of(when, lon) if lco and kind == "flat" else "",
                 shape=(int(nx), int(ny)) if nx and ny else None, cam=fitsinfo.camera_id(h),
                 night=when.date() if dated else lco_ingest.night_of(h, when, lon) if lco else night_of(when, lon), sitelong=lon, date_only=dated,
                 exptime=fitsinfo.num(h, "EXPTIME", "EXPOSURE"), gain=fitsinfo.num(h, "GAIN"),
                 temp=fitsinfo.num(h, "SET-TEMP", "CCD-TEMP"), binning=int(b) if b else 1, ra=ra, dec=dec,
                 rotator=fitsinfo.num(h, "ROTATOR", "ROTANG", "POSANGLE"), filter=str(h.get("FILTER") or "").strip(),
                 offset=fitsinfo.num(h, "OFFSET", "BLKLEVEL"), focus=fitsinfo.num(h, "FOCUSPOS", "FOCPOS"),
                 precal=fitsinfo.precalibrated(h), checksum="CHECKSUM" in h or fitsinfo.is_fz(path), mobs=fitsinfo.is_mobs(h, path),
                 imagetyp=str(h.get("IMAGETYP") or h.get("FRAMETYP") or h.get("FRAME") or "").strip(),
                 equinox=fitsinfo.num(h, "EQUINOX", "EPOCH"),
                 solved=fitsinfo.num(h, "CRVAL1") is not None and str(h.get("CTYPE1", "")).upper().startswith("RA"))


# ---- the library as it is -------------------------------------------------------------------------------------------
@dataclass
class Target:
    work: str
    name: str            # the folder's own name
    path: str
    ra: float | None = None
    dec: float | None = None
    obj: str = ""        # the OBJECT on its lights (how its frames spell it), when known
    ra2000: float | None = None   # 1.4.0: that light's pointing in J2000 (a mount position of date brought back)
    dec2000: float | None = None


def _first_light(folder: str, depth: int = 4) -> str | None:
    """A light frame somewhere in a target folder (Lights folders first), for its pointing."""
    best = None
    for root, dirs, files in os.walk(folder):
        rel = os.path.relpath(root, folder)
        if rel.count(os.sep) >= depth:
            dirs[:] = []
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS)
        fits = sorted(f for f in files if f.lower().endswith(FITS_EXT))
        if not fits:
            continue
        for f in fits[:3]:
            p = os.path.join(root, f)
            try:
                h = fitsinfo.read_header(p)
            except (OSError, fitsinfo.BadFits):
                continue
            if fitsinfo.frame_kind(h, p) == "light":
                if "light" in os.path.basename(root).lower():
                    return p
                best = best or p
                break
    return best


def library_targets(library: str, step=None, cancel=None) -> list[Target]:
    """Every target folder under the library's Exoplanet / Variables / Discovery folders, with its pointing when a
    light frame in it says. Cached per folder in ~/.shobs/data_index.json (re-read when the folder changes)."""
    cache_path = os.path.join(settings.data_dir(), "data_index.json")
    try:
        with open(cache_path, encoding="utf-8") as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}
    out, fresh = [], {}
    folders = []
    for work in WORK_DIRS:
        wdir = os.path.join(library, work)
        try:
            names = sorted(os.listdir(wdir))
        except OSError:
            continue
        for n in names:
            p = os.path.join(wdir, n)
            if os.path.isdir(p) and not n.startswith((".", "_")):
                folders.append((work, n, p))
    for i, (work, n, p) in enumerate(folders):
        if cancel is not None and cancel.is_set():
            return out
        if step:
            step(f"Reading the library: target {i + 1} of {len(folders)}")
        try:
            stamp = os.path.getmtime(p)
        except OSError:
            stamp = 0
        got = cache.get(p)
        if isinstance(got, dict) and got.get("mtime") == stamp and "obj" in got and "j2000" in got:
            ra, dec, obj = got.get("ra"), got.get("dec"), got.get("obj") or ""
            r2, d2 = (got.get("j2000") or (None, None))[:2]
        else:
            ra = dec = r2 = d2 = None
            obj = ""
            lp = _first_light(p)
            if lp:
                try:
                    h = fitsinfo.read_header(lp)
                    ra, dec = fitsinfo.ra_dec(h)
                    obj = str(h.get("OBJECT") or "").strip()
                    r2, d2 = _header_j2000(h)         # 1.4.0 (Fable 140-1): for lights saved as flats
                except (OSError, fitsinfo.BadFits):
                    pass
        fresh[p] = {"mtime": stamp, "ra": ra, "dec": dec, "obj": obj, "j2000": [r2, d2]}
        out.append(Target(work, n, p, ra, dec, obj, r2, d2))
    try:
        settings.write_json(cache_path, fresh)
    except OSError:
        pass
    return out


def match_target(name: str, ra, dec, targets: list[Target]) -> Target | None:
    """The library's folder for this target: a folder of the same name (spaces, hyphens, case and a planet letter
    ignored), else the nearest within MATCH_DEG of its pointing. Name first (M2), so lights left under their name,
    or with a name fix unticked, stay with that name's folder whatever their pointing."""
    key = norm_name(name)
    if key and not name.startswith("RA "):
        ex = exact_name(name)                         # Fable D120-5: TOI-1234.02's own folder before TOI-1234.01's
        for t in targets:
            if exact_name(t.name) == ex:
                return t
        for t in targets:
            if norm_name(t.name) == key:
                return t
        for t in targets:                             # its lights' own name when no folder has it ('Vega field'
            if _is_name(t, key, targets) and (       # whose lights say 'Alpha Lyr'), so a drifted part follows it;
                    ra is None or dec is None or t.ra is None or t.dec is None   # only where the lights point
                    or sep_deg(ra, dec, t.ra, t.dec) <= SPLIT_DEG):          # there (a hand-filed stray is no alias)
                return t
    if ra is not None and dec is not None:
        near = [(sep_deg(ra, dec, t.ra, t.dec), t) for t in targets if t.ra is not None and t.dec is not None]
        near = [x for x in near if x[0] <= MATCH_DEG]
        if near:
            return min(near, key=lambda x: x[0])[1]
    key = norm_name(name)
    if key:
        for t in targets:
            if norm_name(t.name) == key:
                return t
    return None


# ---- the plan -------------------------------------------------------------------------------------------------------
@dataclass
class Group:
    """One row of the Ingest table: a target's night (lights + its flats), a dark set, the bias set, or flats with
    no lights. dest maps each frame kind to the folder its frames go to."""
    kind: str                    # "target" | "darks" | "bias" | "flats" | "precal"
    label: str
    night: date | None = None
    lco: tuple | None = None     # 1.4.2 (#15): an LCO run's (site, telescope, camera)
    spare: set = field(default_factory=set)              # 1.4.2: paths of the dusk flats kept apart from the dawn ones
    blocked: str = ""            # 1.4.2: why this LCO run can't be copied yet (never ticked: raw and reduced would mix)
    filed: str = ""              # 1.4.2: where this LCO run already is in the library, when it is
    work: str = ""               # target rows: Exoplanet / Variables / Discovery
    work_why: str = ""
    existing: Target | None = None
    matched: Target | None = None  # Fable D120R9-4: the library folder the scan found (kept when Work moves it away)
    target_name: str = ""        # the folder name the target goes under
    frames: list = field(default_factory=list)           # Frame (lights; darks; bias; flats-only)
    flats: list = field(default_factory=list)            # target rows: Frame (flats + dark flats)
    folder: str = ""             # the night folder / Darks\\<exp> / Bias / Unsorted\\<night>
    old_set: list = field(default_factory=list)          # darks/bias: what a replacement takes away
    setup_change: str = ""                                # 1.1.0 (DATA-2): what differs, "gain 100 in the new set; gain 0 in the library's"
    leak: str = ""                                        # 1.4.1: darks with light in them: what gives it away
    old_leak: bool = False                                # ... and the library's set they would replace has it too
    old_frames: int = 0                                   # 1.1.0 reshoot nit: the library set's frame count at scan time
    names: dict = field(default_factory=dict)            # source path → file name in the library (unique per folder)
    note: str = ""
    checks: list = field(default_factory=list)           # M2: (short words for the table, the full sentence)
    dark_checks: list = field(default_factory=list)      # M2: the same, for the dark check (redone after a run)
    on: bool = True              # 0.2.0 (John, 1 Dec 2026): the row's Copy tick-box; unticked = left on the source
                                 # (a target row: its lights only; each flat set has its own box, flats_off)
    flats_off: set = field(default_factory=set)          # target rows: FlatSet keys unticked
    night_from_file: bool = False                        # darks/bias with no DATE-OBS: the night is the files' date
    shown: tuple | None = None                            # (frames, flats) before apply_ticks trimmed them (the table)

    def view(self) -> tuple[list, list]:
        return self.shown if self.shown is not None else (self.frames, self.flats)

    def all_checks(self) -> list:
        return self.checks + self.dark_checks
    state: str = "Ready"
    copied: int = 0
    verified: int = 0
    failed: int = 0

    @property
    def files(self) -> int:
        return len(self.frames) + len(self.flats)

    def count(self, kind: str) -> int:
        return sum(1 for f in self.frames + self.flats if f.kind == kind or (kind == "flat" and f.kind == "darkflat"))


@dataclass
class Plan:
    source: str
    library: str
    style: str
    groups: list = field(default_factory=list)
    notes: list = field(default_factory=list)            # plain lines; "⚠ …" for something to look at
    undated_note: str = ""                                # … the one on undated frames (the page counts the ticked ones)
    skipped: list = field(default_factory=list)          # (path, why)
    targets: list = field(default_factory=list)
    levels: dict = field(default_factory=dict)           # 1.4.1: dark/bias frame path → its picture's (level, step) or None
    total_bytes: int = 0
    fixes: list = field(default_factory=list)            # M2: NameFix, the lights filed by pointing
    type_fixes: list = field(default_factory=list)       # 1.4.0 (#7): TypeFix, lights the camera saved as flats
    type_notes: list = field(default_factory=list)       # … and the notes said for them (dropped if the scan is called off)
    flat_focus: float = FLAT_FOCUS_STEPS                 # M2: flats go with lights within this many focuser steps
    site: float | None = None                            # the source's site longitude (its lights' SITELONG)
    cut_short: list = field(default_factory=list)        # M2: (path, why) cut short on the source: stay there
    unzipped: str = ""                                    # a .zip source (MOBS): the working folder it was unpacked to
    library_seen: dict = field(default_factory=dict)      # 1.1.0 (DATA-1): what the scan saw of the library
    cut_leftovers: list = field(default_factory=list)     # 1.2.0: (cut-name folder, whole-name folder) to merge
    cut_stuck: list = field(default_factory=list)         # … holding only files already in the whole name's folder
    cut_two_drives: list = field(default_factory=list)    # … on another drive than the whole name's (move by hand)
    cut_found: list = field(default_factory=list)         # (cut name, night folder, [earlier copies]) under a cut name
    cut_blocked: list = field(default_factory=list)       # (cut folder, whole folder, [files where a night folder goes])
    kept_as_shot: int = 0                                 # lights left as shot: their copies are already there
    as_shot: frozenset = frozenset()                      # Fable D120R4-2: those lights' source paths (fix off per light)
    as_fixed: frozenset = frozenset()                     # Fable D120R7-6: unticked lights whose copies are fixed already
    carry_obj: dict = field(default_factory=dict)         # Fable D120R8-1: carried light -> the OBJECT its own copy has
    kept_fixed: int = 0                                   # … how many of as_fixed (their fix stays on)
    kept_fixed_carry: int = 0                             # Fable D120R8-5: … of them carried lights (not a cut name)

    @property
    def files(self) -> int:
        """Copies to make (a flat that suits two targets is copied twice; two rows of one night folder share it
        once: Fable D120R6-3, D120R7-1)."""
        return len({(folder_key(g), f.path) for g in self.groups for f in g.frames + g.flats})

    @property
    def unique_files(self) -> int:
        return len({f.path for g in self.groups for f in g.frames + g.flats})

    held: set = field(default_factory=set)                # source paths an unticked row still wants (never deleted)
    unsent: int = 0                                       # files left on the source by the ticks

    def replacements(self) -> list:
        return [g for g in self.groups if g.kind in ("darks", "bias") and g.old_set and g.on and g.frames]

    # -- the Copy tick-boxes (John, 1 Dec 2026)
    def chosen(self, g: Group) -> tuple[list, list]:
        """(frames, flats) of g that its ticks send to the library. Every box stands alone (John, 1 Dec 2026): a
        target's box is its lights, each flat set's box is that set."""
        if g.blocked:                                 # 1.4.2 (Fable D142-13): whatever its boxes say
            return [], []
        if g.kind != "target":
            return (list(g.frames), list(g.flats)) if g.on else ([], [])
        off = {id(f) for s in flat_sets(g.flats) if s.key in g.flats_off for f in s.frames}
        return (list(g.frames) if g.on else []), [f for f in g.flats if id(f) not in off]

    def ticked(self) -> list:
        """[(group, frame)] every copy the ticks ask for."""
        out = []
        for g in self.groups:
            fr, fl = self.chosen(g)
            out.extend((g, f) for f in fr + fl)
        return out

    def ticked_unique(self) -> dict:
        """source path → Frame, once each."""
        return {f.path: f for _g, f in self.ticked()}

    def off_ids(self) -> set:
        return {id(g) for g in self.groups if not g.on or (g.kind in ("darks", "bias") and not g.frames)}

    def apply_ticks(self) -> None:
        """Just before copying: each row keeps only what its ticks send; what an unticked row still wants stays on
        the source untouched (held: never offered for deleting, even when a ticked row copied it too)."""
        want = {f.path for g in self.groups for f in g.frames + g.flats}
        keep: dict = {}
        for g in self.groups:
            fr, fl = self.chosen(g)
            keep[id(g)] = (fr, fl)
        sent = {f.path for fr, fl in keep.values() for f in fr + fl}
        for g in self.groups:
            fr, fl = keep[id(g)]
            ids = {id(f) for f in fr + fl}
            dropped = [f.path for f in g.frames + g.flats if id(f) not in ids]
            self.held.update(dropped)                 # added to, never cleared: a second call keeps what the first held
            if g.shown is None:
                g.shown = (list(g.frames), list(g.flats))   # what the table shows, before the ticks trimmed it
            g.frames, g.flats = fr, fl
            if not (fr or fl):
                g.state = "Left on the source"
                g.old_set = []
        self.unsent += len(want - sent)

    def set_work(self, g: Group, work: str) -> None:
        """The user changed a target's Work: it goes under that folder (a matched folder under another Work is then
        not used: the target gets its own folder under the new Work)."""
        if g.kind != "target" or work not in WORK_DIRS:
            return
        for t in [g] + [x for x in self.groups if x is not g and x.kind == "target" and x.night == g.night
                        and row_key(x.label) == row_key(g.label)]:   # its MicroObservatory twin row goes with it
            t.work = work
            t.work_why = "your choice"
            if t.existing is not None and t.existing.work != work:
                t.existing = None
                t.target_name = safe_name(t.label)
            elif t.existing is None and t.matched is not None and t.matched.work == work:
                t.existing = t.matched                # Fable D120R9-4: back to the folder the scan found
                t.work_why, t.target_name = "already in the library", t.matched.name
            self._place(t)
        self.share_notes()                            # Fable D120R8-3: a Work change can part two rows' flats

    def share_notes(self) -> None:
        """A target whose flats also go to another target's folder says so; the note goes again when a Work change
        brings the two back into one folder (Fable D120R8-3)."""
        targets = [g for g in self.groups if g.kind == "target"]
        for g in targets:
            shared = any(o is not g and f in o.flats and folder_key(o) != folder_key(g)
                         for f in g.flats for o in targets)
            if shared and not g.note:
                g.note = SHARED_NOTE
            elif not shared and g.note == SHARED_NOTE:
                g.note = ""

    def _place(self, g: Group) -> None:
        if g.kind != "target":
            return
        base = g.existing.path if g.existing else os.path.join(self.library, g.work, g.target_name)
        if g.lco:                                     # 1.4.2 (#15): <target>\\LCO\\Texas sq31\\<night>
            base = lco_ingest.scope_folder(base, g.lco)
        mobs = any(f.mobs for f in g.frames if f.kind == "light")
        g.folder = os.path.join(base, _night_folder(base, g.night, self.style, mobs))


def _night_folder(target_dir: str, night: date | None, style: str, mobs: bool = False) -> str:
    """The night folder's name: an existing folder for the same night is reused whatever its style (but not one
    of someone else's data, e.g. "15Nov26 MOBS (Joanna)"), else the chosen style. MicroObservatory nights go to
    '<night> MOBS' (John's convention), never into a folder of your own frames, nor yours into theirs."""
    if night is None:
        return "Undated" + (" MOBS" if mobs else "")
    try:
        names = sorted(os.listdir(target_dir))
    except OSError:
        names = []
    for n in names:
        if night_from_folder(n) == night and "(" not in n and ("mobs" in n.lower().split()) == mobs \
                and os.path.isdir(os.path.join(target_dir, n)):
            return n
    return night_name(night, style) + (" MOBS" if mobs else "")


def real(p: str) -> str:
    """A path as the file system sees it: links and subst drives followed, case folded on Windows."""
    return os.path.normcase(os.path.realpath(os.path.abspath(p)))


def inside(child: str, parent: str) -> bool:
    c, p = real(child), real(parent)
    return c == p or c.startswith(p.rstrip("\\/") + os.sep)


LIBRARY_DIRS = (*WORK_DIRS, "Darks", "Bias", "Unsorted")


def source_problem(source: str, library: str) -> str:
    """Why this source can't be read into this library ('' when it can): the source inside the library's own
    folders (Exoplanet, Variables, Discovery, Darks, Bias, Unsorted). A capture folder elsewhere on the same drive
    (W:\\Incoming with the library W:\\) is fine; a library inside the source is left out of the scan."""
    parts = {p.lower() for p in re.split(r"[\\/]+", os.path.normpath(source)) if p}
    own = parts & NEVER_SOURCE
    if own:
        return (f"That is the ASIAIR's own {ASIAIR_OWN[next(iter(own))]} folder, which it needs: SHOBS-DATA never "
                "copies or deletes it. Pick the SSD, the camera's storage or a capture folder.")
    if not library:
        return ""
    if real(source) == real(library):
        return "That is the library itself. Pick the SSD or capture folder."
    for d in LIBRARY_DIRS:
        if inside(source, os.path.join(library, d)):
            return f"That folder is inside the library ({d}). Pick the SSD or capture folder."
    return ""


def list_fits(source: str, library: str = "") -> tuple[list[str], list[tuple[str, str]]]:
    """Every FITS file under source (sorted), and what was skipped (preview/live folders, other files). The library's
    own folders are never read as a source, even when the library is inside it."""
    found, skipped = [], []
    if os.path.isfile(source):
        if {p.lower() for p in re.split(r"[\\/]+", os.path.normpath(source)) if p} & NEVER_SOURCE:
            return [], [(source, "folder skipped")]
        return ([source] if source.lower().endswith(SOURCE_EXT) else []), []
    lib_dirs = {real(os.path.join(library, d)) for d in LIBRARY_DIRS} if library else set()
    for root, dirs, files in os.walk(source):
        keep = []
        for d in sorted(dirs):
            full = os.path.join(root, d)
            if d.lower() in SKIP_DIRS or d.startswith(".") or d.startswith("_Replaced ") or \
                    (d.lower() in ROOT_SKIP and real(root) == real(source)):
                skipped.append((full, "folder skipped"))
            elif lib_dirs and real(full) in lib_dirs:
                skipped.append((full, "the library"))
            else:
                keep.append(d)
        dirs[:] = keep
        for f in sorted(files):
            p = os.path.join(root, f)
            if f.lower().endswith(SOURCE_EXT) and not f.startswith("."):
                found.append(p)
            elif not f.lower().endswith((".part", ".db", ".ini")) and not f.startswith("."):
                skipped.append((p, "not a FITS file"))
    return found, skipped


def _holds_fits(folder: str) -> bool:
    for _r, _d, files in os.walk(folder):
        if any(f.lower().endswith(SOURCE_EXT) for f in files):
            return True
    return False


UNZIP_DIR = "data_unzipped"                           # in SHOBS-DATA's own folder (~/.shobs): a .zip source unpacked


def is_zip(source: str) -> bool:
    return source.lower().endswith(".zip") and os.path.isfile(source)


def human_size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _unzip_base() -> str:
    """This SHOBS-DATA window's own working folder for unpacked zips (one per running copy of the app, so two windows
    never remove each other's)."""
    return os.path.join(settings.data_dir(), UNZIP_DIR, str(os.getpid()))


def unzip_source(zpath: str, cancel=None) -> str:
    """A .zip source (a MicroObservatory delivery) unpacked into SHOBS-DATA's own working folder: only its FITS files
    (.fits / .FITS.gz), each kept inside that folder whatever path the zip gives it. The zip itself is never changed.
    An earlier unpacking is removed first (it is SHOBS-DATA's own copy, never anyone's originals). Two entries that
    would land on one name (differing only in case, slashes or characters Windows can't hold) both arrive, the
    second as "name (2)". Refused before anything is written when the working folder's drive lacks the room."""
    base = _unzip_base()
    clear_unzipped()
    out = os.path.join(base, safe_name(os.path.splitext(os.path.basename(zpath))[0]))
    k = 2
    while os.path.exists(out):                        # a file Windows held open survived the clear: never mix its
        out = os.path.join(base, safe_name(os.path.splitext(os.path.basename(zpath))[0]) + f" ({k})")   # leftovers in
        k += 1
    with zipfile.ZipFile(zpath) as z:
        todo = []
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            parts = [x for x in name.split("/") if x not in ("", ".", "..")]
            if info.is_dir() or not parts or parts[0].lower() == "__macosx" or parts[-1].startswith(".") \
                    or not parts[-1].lower().endswith(SOURCE_EXT):
                continue
            todo.append((info, [safe_name(x) for x in parts]))
        need = sum(i.file_size for i, _p in todo)
        os.makedirs(out, exist_ok=True)
        root = real(out)
        free = shutil.disk_usage(out).free
        if need + (200 << 20) > free:
            clear_unzipped()
            raise OSError(f"not enough room to unpack it in {os.path.dirname(os.path.dirname(base))} "
                          f"({human_size(need)} needed, {human_size(free)} free)")
        used: set = set()
        for info, parts in todo:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            dst = os.path.join(out, *parts)
            stem, ext = _split_ext(parts[-1])
            k = 2
            while os.path.normcase(dst).lower() in used:
                dst = os.path.join(out, *parts[:-1], f"{stem} ({k}){ext}")
                k += 1
            if not real(dst).startswith(root + os.sep):
                continue
            used.add(os.path.normcase(dst).lower())
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with z.open(info) as fi, open(dst, "wb") as fo:
                shutil.copyfileobj(fi, fo, CHUNK)
    return out


def _split_ext(name: str) -> tuple[str, str]:
    """('frame', '.FITS.gz'), ('frame', '.fit'): a .gz keeps its inner extension with it."""
    low = name.lower()
    if low.endswith(".gz"):
        stem, ext = os.path.splitext(name[:-3])
        return stem, ext + name[-3:]
    if low.endswith(fitsinfo.FZ_EXT):                 # 1.4.2: 'frame', '.fits.fz'
        stem, ext = os.path.splitext(name[:-3])
        return stem, ext + name[-3:]
    return os.path.splitext(name)


def clear_unzipped() -> None:
    """This window's unpacked working copy removed."""
    shutil.rmtree(_unzip_base(), ignore_errors=True)


def _pid_running(pid: int) -> bool:
    """A process with this id is running now (Windows: asked without touching it; elsewhere: signal 0)."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE          # a 64-bit handle, never cut to an int
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION: look, never act
        if not h:
            return ctypes.get_last_error() != 87      # only "no such process" is gone; access denied etc.: there
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return True                           # can't tell: keep its folder
            return code.value == 259                  # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError, ValueError):
        return False
    except OSError:
        return True                                   # there, but someone else's
    return True


def clear_stale_unzipped() -> None:
    """At start and exit: this window's copy, and any copy whose SHOBS-DATA window is no longer running (a crash or a
    power cut) removed. Another open window's copy stays however old it is (a reused process id keeps a leftover only
    until that id is free again)."""
    clear_unzipped()
    top = os.path.join(settings.data_dir(), UNZIP_DIR)
    try:
        names = os.listdir(top)
    except OSError:
        return
    for n in names:
        p = os.path.join(top, n)
        try:
            if os.path.islink(p):
                continue
            pid = int(n) if n.isascii() and n.isdigit() and len(n) <= 10 else 0
            if pid == os.getpid() or not _pid_running(pid):
                shutil.rmtree(p, ignore_errors=True)
        except (OSError, OverflowError, ValueError):
            pass


def scan(source: str, library: str, style: str = "start", step=None, ask_vsx=None, cancel=None,
         keep_names: set | None = None, flat_focus: float | None = None, type_choice: dict | None = None) -> Plan:
    """Read every frame's header in source and sort them into groups with their destinations. keep_names: source
    paths of lights the user wants filed by their OBJECT name even where the pointing says otherwise. type_choice
    (1.4.0, #7): the user's ticks in Fixes… for flats that look like lights, by the source path of each run's first
    frame (True: filed as lights); a run not in it gets its own default (ticked only when every sign agrees).
    Lights of a cut name whose earlier copies, with the name as shot, are already in the very folder the fix files
    them in (Fable D120R3-4, D120R4-1/2) are sorted once more with the fix off for those lights alone, from the frames
    already read (nothing is read or unpacked twice)."""
    step = step or (lambda _t: None)
    plan = Plan(source=source, library=library, style=style,
                flat_focus=float(flat_focus) if flat_focus else FLAT_FOCUS_STEPS)
    why = source_problem(source, library)
    if why:
        plan.notes.append("✖ " + why)
        return plan
    if library and not os.path.isdir(library):        # 1.1.0 (DATA-1): a scan without the library would take every
        plan.notes.append(f"✖ {LIBRARY_AWAY.format(library=library)}")   # target for new and every set for empty
        return plan
    if not is_zip(source):
        clear_unzipped()                              # an earlier zip's working copy, never needed again
    else:
        step("Unpacking the zip")
        try:
            plan.unzipped = unzip_source(source, cancel)
        except Cancelled:
            clear_unzipped()                          # a part-unpacked working copy is never left behind
            plan.notes.append("Scan called off.")
            return plan
        except (OSError, zipfile.BadZipFile, RuntimeError, ValueError, zlib.error, EOFError) as exc:
            clear_unzipped()
            plan.notes.append(f"✖ The zip could not be unpacked ({exc.__class__.__name__}: {exc}).")
            return plan
        plan.notes.append("The zip was unpacked into SHOBS-DATA's working folder to be read; the zip itself is never "
                          "changed or deleted.")
    step("Looking for frames")
    paths, skipped = list_fits(plan.unzipped or source, library)
    plan.skipped.extend(skipped)
    frames: list[Frame] = []
    for i, p in enumerate(paths):
        if cancel is not None and cancel.is_set():
            plan.notes.append("Scan called off.")
            if plan.unzipped:
                clear_unzipped()
            return plan
        if i % 10 == 0 or i == len(paths) - 1:
            step(f"Reading headers: {i + 1} of {len(paths)}")
        try:
            size = fitsinfo.gz_size(p) if fitsinfo.is_gz(p) else os.path.getsize(p)   # a .FITS.gz: unpacked
            h, hlen = fitsinfo.read_header_info(p)
            if fitsinfo.is_fz(p) or (lco_ingest.scope_of(h) and not fitsinfo.is_gz(p)):
                need = fitsinfo.file_need(p)          # 1.4.2 (#15): packed, or with its image in an extension
            else:
                need = hlen + fitsinfo.data_bytes(h)
        except fitsinfo.CutShort:
            plan.cut_short.append((p, "the header has no END card"))
            continue
        except fitsinfo.BadFits as exc:
            plan.skipped.append((p, f"unreadable: {exc}"))
            continue
        except OSError as exc:
            plan.skipped.append((p, f"unreadable: {exc}"))
            continue
        if size < need and fitsinfo.is_gz(p):        # the trailer can be wrong (several gzip members, padding)
            size = fitsinfo.gz_length(p)
        if size < need:                               # cut short on the source itself: no copy can be whole
            plan.cut_short.append((p, f"{size:,} of {need:,} bytes"))
            continue
        fr = frame_from_header(p, h, size)
        if fr is None:
            plan.skipped.append((p, "no frame type in the header (IMAGETYP)"))
            continue
        frames.append(fr)
    # ASIAIR writes SITELONG on lights only: flats, darks and bias get the site of the source's own lights (the
    # computer's time zone only when no frame in the source says)
    lons = [round(f.sitelong, 2) for f in frames if f.sitelong is not None and not f.lco]   # 1.4.2: never LCO's site
    if lons:
        site = max(set(lons), key=lons.count)
        plan.site = site
        for f in frames:
            if f.sitelong is None and not f.date_only and not f.lco:
                f.night = night_of(f.when, site)
    frames = lco_ingest.drop_same(frames, plan.skipped)   # 1.4.2 (#15)
    try:
        frames = _drop_same_exposures(plan, frames, step, cancel)
    except Cancelled:
        plan.notes.append("Scan called off.")
        if plan.unzipped:
            clear_unzipped()
        return plan
    plan.total_bytes = sum(f.size for f in frames)
    plan.targets = library_targets(library, step, cancel) if library else []
    if cancel is not None and cancel.is_set():
        plan.notes.append("Scan called off.")
        if plan.unzipped:
            clear_unzipped()
        return plan
    try:
        _lights_as_flats(plan, frames, type_choice or {}, step, cancel)
    except Cancelled:
        _drop_type_fixes(plan)
        plan.notes.append("Scan called off.")
        if plan.unzipped:
            clear_unzipped()
        return plan
    # Fable D120R4-2: what the sorting needs again if some lights turn out to be in the library as shot already
    base_plan, base_frames = copy.deepcopy(plan), copy.deepcopy(frames)
    asked: dict = {}
    ask = ask_vsx or lookup.in_vsx

    resorted = False

    def ask_once(name):                               # Fable D120R5-5: VSX asked once per name, no answer included
        if name not in asked:
            asked[name] = ask(name)
        return asked[name]
    while True:
        _group(plan, frames, ask_once, step, cancel, keep_names or set())
        if cancel is not None and cancel.is_set():
            plan.groups.clear()
            plan.fixes.clear()                        # Fable 140-7: Fixes… is not left live after a called-off scan
            _drop_type_fixes(plan)
            plan.notes.append("Scan called off.")
            if plan.unzipped:
                clear_unzipped()
            return plan
        _name_files(plan)
        _type_copies_there(plan)
        try:
            here = _old_copies_note(plan, step, cancel)
        except Cancelled:
            plan.groups.clear()
            plan.fixes.clear()
            _drop_type_fixes(plan)
            plan.notes.append("Scan called off.")
            if plan.unzipped:
                clear_unzipped()
            return plan
        if not (here["as_shot"] or here["fixed"] or here["carry_diff"]) or resorted:
            break
        plan, frames = copy.deepcopy(base_plan), copy.deepcopy(base_frames)
        plan.as_shot, plan.as_fixed = frozenset(here["as_shot"]), frozenset(here["fixed"])
        plan.carry_obj = dict(here["carry_obj"])
        resorted = True
    try:
        for g in plan.groups:
            if g.kind in ("darks", "bias"):
                g.old_set = old_set(g.folder, g, step, cancel)
                g.setup_change = setup_change(g) if g.old_set else ""
                g.old_frames = old_count(g) if g.old_set else 0
        # Fable D120R4-3: the sweep of an emptied cut-name folder comes before the record of what the scan saw
        busy = [g.folder for g in plan.groups if g.folder]
        plan.cut_leftovers, plan.cut_stuck, plan.cut_two_drives = stuck_leftovers(cut_leftovers(plan), busy,
                                                                                  plan.cut_blocked)
        plan.targets = [t for t in plan.targets if os.path.isdir(t.path)]
        plan.library_seen = library_seen(plan)
        _cut_copies_notes(plan)
    except Cancelled:
        plan.groups.clear()
        plan.fixes.clear()
        _drop_type_fixes(plan)
        plan.notes.append("Scan called off.")
        if plan.unzipped:
            clear_unzipped()
        return plan
    if plan.cut_short:
        names = ", ".join(os.path.basename(p) for p, _w in plan.cut_short[:3])
        more = f" and {len(plan.cut_short) - 3} more" if len(plan.cut_short) > 3 else ""
        one = len(plan.cut_short) == 1
        be, stay = ("is", "It stays") if one else ("are", "They stay")
        plan.notes.append(f"⚠ {nof(len(plan.cut_short), 'file')} {be} cut short on the source itself, so no copy "
                          f"can be whole: {names}{more}. {stay} on the source and {be} listed in Ingest history (on "
                          "the Ingest page).")
    if plan.fixes:
        # Fable D120-12: a name the camera cut short is said as that, not as lights pointing at another target
        n = sum(len(x.paths) for x in plan.fixes if x.on and x.kind != "cut" and not x.library)   # Fable D120R9-3
        if n:
            plan.notes.append(f"{nof(n, 'light')} named for one target but pointing at another "
                              f"{'is' if n == 1 else 'are'} filed by where {'it points' if n == 1 else 'they point'} "
                              "(Fixes… to see or undo).")
        n = sum(len(x.paths) for x in plan.fixes if x.on and x.kind == "cut" and not x.library)
        if n:
            plan.notes.append(f"{nof(n, 'light')} with a name the camera cut short {'is' if n == 1 else 'are'} "
                              "filed under the whole name (Fixes… to see or undo).")
    for cut_dir, whole_dir in plan.cut_leftovers:
        plan.notes.append(f"⚠ Your library has a folder named with a name the camera cut short, {cut_dir}, beside the "
                          f"folder of the whole name, {whole_dir}. Merge cut-name folders… moves its nights into the "
                          "whole name's folder, so the star's nights are all in one place.")
    for cut_dir, whole_dir in plan.cut_two_drives:
        plan.notes.append(f"⚠ Your library has a folder named with a name the camera cut short, {cut_dir}, beside the "
                          f"folder of the whole name, {whole_dir}, on another drive. SHOBS-DATA moves files only "
                          "within one drive: move its nights into the whole name's folder by hand.")
    for cut_dir, whole_dir in plan.cut_stuck:
        plan.notes.append(f"⚠ Your library's folder of a name the camera cut short, {cut_dir}, holds only files that "
                          f"are already in the folder of the whole name, {whole_dir} (the same night under both "
                          "names). Compare them and remove the cut-name folder's copies by hand.")
    for cut_dir, whole_dir, files in plan.cut_blocked:
        one = len(files) == 1
        names = ", ".join(os.path.relpath(x, whole_dir).replace(os.sep, "/") for x in files[:3]) + \
            (f" and {len(files) - 3} more" if len(files) > 3 else "")
        plan.notes.append(f"⚠ Your library's folder of a name the camera cut short, {cut_dir}, cannot be merged whole "
                          f"into the folder of the whole name, {whole_dir}: {'a file stands' if one else 'files stand'} "
                          f"where {'a folder' if one else 'folders'} would go ({names}). Move or rename "
                          f"{'that file' if one else 'those files'}, then scan again.")
    bad = [s for s in plan.skipped if s[1].startswith("unreadable")]
    if bad:
        plan.notes.append(f"⚠ {nof(len(bad), 'FITS file')} could not be read and will not be "
                          f"copied (e.g. {os.path.basename(bad[0][0])}: {bad[0][1][12:]}).")
    untyped = [s for s in plan.skipped if s[1].startswith("no frame type")]
    if untyped:
        plan.notes.append(f"⚠ {nof(len(untyped), 'FITS file')} with no frame type (IMAGETYP) "
                          f"{'is' if len(untyped) == 1 else 'are'} not copied (e.g. {os.path.basename(untyped[0][0])}).")
    previews = sorted({os.path.basename(s[0]) for s in plan.skipped if s[1] == "folder skipped"
                       and os.path.basename(s[0]).lower() in ("preview", "live")})
    if previews:
        plan.notes.append("Preview and live-stack folders are not copied: " + ", ".join(previews) + ".")
    own = [ASIAIR_OWN[k] for k in ASIAIR_OWN if any(
        s[1] == "folder skipped" and os.path.basename(s[0]).lower() == k
        and (k not in ROOT_SKIP or _holds_fits(s[0])) for s in plan.skipped)]
    if own:
        plan.notes.append("The ASIAIR's own folders are left alone (not copied, never deleted): " + ", ".join(own)
                          + ".")
    if any(s[1] == "the library" for s in plan.skipped):
        plan.notes.append("The library is inside this source: its folders were left out.")
    return plan


@dataclass
class NameFix:
    """M2: lights named for one target whose pointing says another (shown in Fixes…; on = filed by pointing)."""
    paths: list
    night: date | None
    shot_as: str                 # the OBJECT on the frames
    filed_as: str                # the row they go to
    new_obj: str                 # the OBJECT their library copies get ("" = no name known: left as shot)
    ra: float
    dec: float
    off_deg: float               # how far from the rest of shot_as
    to_deg: float | None         # how far from the target they are filed with (None = no target matched)
    first: datetime | None = None
    last: datetime | None = None
    on: bool = True
    night_lon: float | None = None   # the site's longitude (for local times in the window)
    kept_obj: int = 0                # frames of it whose OBJECT stays as shot (CHECKSUM, or a name too long to keep)
    kind: str = "carry"              # "carry" (within the night), "first" (the night's first run, from the library) or
                                     # "cut" (1.2.0: a name the camera cut short, filed under its whole name)
    library: bool = False            # Fable D120R4-2: off because these lights are in the library as shot already
                                     # (an earlier ingest with the fix unticked): shown grayed, not to be ticked
    lib_fixed: bool = False          # Fable D120R7-6: on because their copies are fixed already (grayed, ticked)


# ---- 1.4.0 (#7): lights the camera saved as flats --------------------------------------------------------------------
# The ASIAIR left in Flat mode saves a whole night of lights as flats: IMAGETYP Flat, no OBJECT, no site, no plate
# solve (John, 16 Dec 2026: it happens often enough). Each run of flats (one night, one focus, exposures within
# FLAT_SET_EXP_JUMP× of each other, no gap over ASFLAT_GAP_MIN, no jump in pointing) is weighed on four signs; never on
# one alone.
ASFLAT_SPAN_MIN = 20.0            # a run longer than this (minutes): real flats take a few minutes
ASFLAT_GAP_MIN = 30.0             # a gap longer than this (minutes) starts a new run
ASFLAT_POLE_DEC = 85.0            # pointing within this of a pole: parked (where the ASIAIR shoots its flats)
ASFLAT_LEVEL = 0.25               # a picture whose median is under this share of full scale is dark (flats are bright)
ASFLAT_STARS_SIGMA = 15.0         # stars: the brightest pixels this many noise units above the median
ASFLAT_EXP_RATIO = 3.0            # an exposure this many times off the night's other flats
ASFLAT_SAMPLES = 3                # frames of a run whose picture is read (first, middle, last)


@dataclass
class TypeFix:
    """1.4.0 (#7): a run of frames labeled Flat that look like lights (shown in Fixes…; on = filed as lights)."""
    paths: list
    night: date | None
    n: int
    exptime: float | None
    focus: float | None
    first: datetime | None
    last: datetime | None
    ra: float | None                 # where the run starts (J2000)
    dec: float | None
    filed_as: str                    # the target it is filed with as lights (a library target, a name, or the pointing)
    known: bool                      # filed_as is a known target (the library, or this source's own lights there)
    signs: list                      # [(sign, True / False / None, words)] in the order span, picture, pointing, exposure
    agree: bool                      # every sign that could be told says lights (then it is ticked by default)
    on: bool = True
    night_lon: float | None = None
    kept_type: int = 0               # frames whose header stays as shot (a CHECKSUM card)
    pic_read: bool = True            # the picture could be read (False: a .gz, float with no scale, unreadable)

    def why(self) -> str:
        """The short reason, as in '1.6 h of dark sky with stars, 0.75 s'."""
        pic = next((v for k, v, _w in self.signs if k == "picture"), None)
        sky = ("dark sky with stars" if pic else "bright, even light" if pic is False else
               "dark sky (no stars seen)" if self.pic_read else "")
        span = ""
        if self.first and self.last and self.last > self.first:
            h = (self.last - self.first).total_seconds() / 3600.0
            span = f"{h:.1f} h" if h >= 1 else f"{max(1, round(h * 60))} min"
        bits = [(span + " of " + sky) if span and sky else span or sky]
        if self.exptime is not None:
            bits.append(_exp_words(self.exptime))
        return ", ".join(b for b in bits if b)

    def doubt(self) -> str:
        """Why it is not ticked at first: a sign that says flat, or only a picture that can't confirm it."""
        if any(v is False for _k, v, _w in self.signs):
            return "not every sign agrees"
        return "its picture can't confirm it"


def _exp_words(x: float) -> str:
    return f"{x * 1000.0:.1f} ms" if x < 0.1 else f"{x:g} s"


def _runs_of_flats(flats: list) -> list[list]:
    """Flats cut into runs: one night, one focus (FLAT_SET_STEPS), exposures that creep rather than jump (the flat sets'
    FLAT_SET_EXP_JUMP rule, so sky flats are one run), and in time order no gap over ASFLAT_GAP_MIN and no jump in
    pointing over SPLIT_DEG / 2 (two targets shot back to back at one exposure are two runs; a slow drift is one)."""
    by: dict = {}
    for f in flats:
        by.setdefault(f.night, []).append(f)
    out = []
    for fl in by.values():
        for fpart in _focus_sets(fl, FLAT_SET_STEPS):
            for part in _exposure_parts(fpart):
                timed = sorted((f for f in part if f.when is not None), key=lambda f: f.when)
                run: list = []
                for f in timed:
                    if run:
                        p = run[-1]
                        gap = (f.when - p.when).total_seconds() > ASFLAT_GAP_MIN * 60
                        moved = (f.ra is not None and p.ra is not None and f.dec is not None and p.dec is not None
                                 and sep_deg(f.ra, f.dec, p.ra, p.dec) > SPLIT_DEG / 2)
                        if gap or moved:
                            out.append(run)
                            run = []
                    run.append(f)
                if run:
                    out.append(run)
                rest = [f for f in part if f.when is None]
                if rest:
                    out.append(rest)
    return out


def _j2000(f: Frame) -> tuple:
    """A frame's pointing in J2000: a plate solution's and an EQUINOX 2000 position as they are; the ASIAIR's mount
    position (no EQUINOX: the equator and equinox of the date) brought back to J2000, as the Sky map does."""
    return _to_j2000(f.ra, f.dec, f.solved, f.equinox, f.when)


def _to_j2000(ra, dec, solved: bool, equinox, when) -> tuple:
    if ra is None or dec is None:
        return None, None
    if solved:
        return ra, dec
    import skymap
    if equinox is not None:
        return (ra, dec) if abs(equinox - 2000.0) < 0.01 else skymap.to_j2000(ra, dec, year=equinox)
    if when is None:
        return ra, dec
    when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    return skymap.to_j2000(ra, dec, when=when)


def _header_j2000(h: dict) -> tuple:
    """A library light's pointing in J2000 (Fable 140-1: compared with a run's J2000 start, like with like)."""
    ra, dec = fitsinfo.ra_dec(h)
    solved = fitsinfo.num(h, "CRVAL1") is not None and str(h.get("CTYPE1", "")).upper().startswith("RA")
    when, _dated = fitsinfo.date_obs_info(h)
    return _to_j2000(ra, dec, solved, fitsinfo.num(h, "EQUINOX", "EPOCH"), when)


def _picture_sign(run: list) -> tuple:
    """(True: dark sky with stars / False: bright, even light / None: can't tell, words, read) from up to
    ASFLAT_SAMPLES frames of the run (the majority). read: whether any picture could be read at all."""
    idx = sorted({0, len(run) // 2, len(run) - 1})[:ASFLAT_SAMPLES]
    votes, seen = [], []
    for i in idx:
        st = fitsinfo.picture_stats(run[i].path)
        if st is None:
            votes.append(None)
            continue
        dark = st["full"] is None or st["median"] < ASFLAT_LEVEL * st["full"]
        stars = st["noise"] > 0 and (st["top"] - st["median"]) > ASFLAT_STARS_SIGMA * st["noise"]
        bright = st["full"] is not None and st["median"] >= ASFLAT_LEVEL * st["full"]
        votes.append(True if dark and stars else False if bright else None)
        seen.append(st)
    t, fa = votes.count(True), votes.count(False)
    v = True if t * 2 > len(votes) else False if fa * 2 > len(votes) else None
    if not seen:
        return None, "the picture could not be read", False
    st = seen[len(seen) // 2]
    lvl = f"median {st['median']:,.0f}" + (f" of {st['full']:,.0f}" if st["full"] else "")
    words = {True: f"dark sky with stars ({lvl})", False: f"bright, even light, as flats are ({lvl})",
             None: f"dark, but no stars seen ({lvl})"}[v]
    return v, words, True


def _span_sign(run: list) -> tuple:
    whens = [f.when for f in run if f.when is not None]
    if not whens:
        return None, "no time in the header"
    mins = (max(whens) - min(whens)).total_seconds() / 60.0 if len(whens) > 1 else 0.0
    if len(run) == 1:
        return False, "1 frame"
    return mins > ASFLAT_SPAN_MIN, (f"{mins:.0f} min from first to last" if mins >= 1 else
                                    f"{len(run)} frames in under a minute")


def _point_sign(run: list) -> tuple:
    decs = [f.dec for f in run if f.dec is not None]
    if not decs:
        return None, "no pointing in the header"
    d = _median(decs)
    if abs(d) >= ASFLAT_POLE_DEC:
        return False, f"Dec {d:+.1f}° (parked at the pole)"
    pts = [f for f in run if f.ra is not None and f.dec is not None]
    moved = max(sep_deg(pts[0].ra, pts[0].dec, f.ra, f.dec) for f in pts) if pts else 0.0
    return True, f"Dec {d:+.1f}°" + (f", moved {moved:.1f}° during the run" if moved >= 0.1 else "")


def _drop_type_fixes(plan: Plan) -> None:
    """Fable 140-7: a called-off scan keeps no lights-saved-as-flats rows or notes (Fixes… must not stay live)."""
    said = set(plan.type_notes)
    plan.notes = [n for n in plan.notes if n not in said]
    plan.type_fixes.clear()
    plan.type_notes.clear()


def _lights_as_flats(plan: Plan, frames: list, choice: dict, step=None, cancel=None) -> None:
    """Find runs of flats that are really lights (the ASIAIR left in Flat mode) and, where ticked, turn them into
    lights of the target they point at, before anything is sorted. Signs: the run's time span, its picture, its
    pointing, and its exposure against the night's other flats. Ticked by default only when every sign that can be
    told says lights; when the picture says lights but another sign does not (or the picture can't be told but every
    other sign says lights), offered unticked with a ⚠. A picture of bright, even light is never offered."""
    flats = [f for f in frames if f.kind == "flat" and not f.mobs and not f.precal and not f.lco]
    if not flats:
        return
    head = [(run, _span_sign(run), _point_sign(run)) for run in _runs_of_flats(flats)]
    cands = [k for k, (_r, sp, pt) in enumerate(head) if sp[0] or pt[0]]
    pics: dict = {}
    for i, k in enumerate(cands):                     # the pictures first: a bright run is one of the night's flats
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if step:
            step(f"Looking at flats that may be lights: {i + 1} of {len(cands)}")
        pics[k] = _picture_sign(head[k][0])
    plain = [head[k][0] for k in range(len(head)) if k not in pics or pics[k][0] is False]

    def exp_of(run):
        ex = [f.exptime for f in run if f.exptime]
        return _median(ex) if ex else None
    lights_named = [f for f in frames if f.kind == "light" and f.obj and f.ra is not None]
    for k in cands:
        run, span, point = head[k]
        pic = pics[k]
        if pic[0] is False:
            continue
        night = run[0].night
        exp = exp_of(run)
        refs = [e for e in (exp_of(r) for r in plain if r[0].night == night) if e]
        if exp and refs:
            ref = min(refs, key=lambda r: max(exp / r, r / exp))   # the nearest: the jump is never overstated
            ratio = max(exp / ref, ref / exp)
            expo = (ratio > ASFLAT_EXP_RATIO, f"{_exp_words(exp)} against the night's other flats at "
                    f"{_exp_words(ref)} ({ratio:.0f}×)" if ratio >= 1.95 else
                    f"{_exp_words(exp)}, close to the night's other flats ({_exp_words(ref)})")
        else:
            expo = (None, "no other flats that night to compare")
        signs = [("span", span[0], span[1]), ("picture", pic[0], pic[1]), ("pointing", point[0], point[1]),
                 ("exposure", expo[0], expo[1])]
        told = [v for _k, v, _w in signs if v is not None]
        others = [v for k2, v, _w in signs if k2 != "picture" and v is not None]
        if pic[0] is None and (len(others) < 2 or not all(others)):
            continue                                  # can't see the picture: only when everything else says lights
        agree = pic[0] is True and all(told)
        # where it points when it STARTS (where the telescope was sent; the mount's position can creep during an
        # unguided run, 0.5° in 1.6 h on 15 Dec 2026), in J2000, against the library's lights in J2000 too
        order = sorted((f for f in run if f.when is not None), key=lambda f: f.when) + \
            [f for f in run if f.when is None]
        start = next((f for f in order if f.ra is not None and f.dec is not None), None)
        ra, dec = _j2000(start) if start is not None else (None, None)
        own_obj = next((f.obj for f in order if f.obj), "")
        name, obj, known, row = "", "", False, ""
        target = None
        if own_obj:                                   # Fable 140-15: an OBJECT on the frames is their name
            name = own_obj
            target = match_target(own_obj, start.ra if start else None, start.dec if start else None, plan.targets)
            known = target is not None or any(norm_name(f.obj) == norm_name(own_obj) for f in lights_named)
        elif ra is not None:
            near = [(sep_deg(ra, dec, t.ra2000, t.dec2000), t) for t in plan.targets
                    if t.ra2000 is not None and t.dec2000 is not None]
            near = [x for x in near if x[0] <= MATCH_DEG]
            if near:
                t = target = min(near, key=lambda x: x[0])[1]
                name, known = t.name, True
                obj = _lib_label(t, plan.targets)     # Fable 140-6: the OBJECT its lights carry
                if not t.obj and t.name.startswith("RA "):
                    obj = ""                          # Fable 140R2-1: a pointing label is never written as OBJECT
            else:
                own = [(sep_deg(ra, dec, *_j2000(f)), f.obj) for f in lights_named if f.night == night]
                own = [x for x in own if x[0] <= MATCH_DEG]
                if own:
                    name = obj = min(own, key=lambda x: x[0])[1]
                    known = True
        if not name:                                  # Fable 140-2: one row for the whole run, by where it starts
            row = pointing_label(ra, dec) if ra is not None else "Unnamed target"
        whens = [f.when for f in run if f.when is not None]
        fix = TypeFix(paths=[f.path for f in run], night=night, n=len(run), exptime=exp,
                      focus=_median([f.focus for f in run if f.focus is not None]) if any(
                          f.focus is not None for f in run) else None,
                      first=min(whens) if whens else None, last=max(whens) if whens else None, ra=ra, dec=dec,
                      filed_as=(target.name if target is not None else name) or row, known=known, signs=signs,
                      agree=agree, night_lon=plan.site,
                      pic_read=pic[2])
        key = run[0].path
        fix.on = bool(choice[key]) if key in choice else agree
        plan.type_fixes.append(fix)
        if fix.on:
            for f in run:
                f.kind = "light"
                f.as_light = True
                f.as_target = target
                if not f.obj:
                    if name:
                        f.obj = name
                    else:
                        f.row_label = row
                    f.type_obj = obj if obj and fitsinfo.card_holds(obj) else ""
            fix.kept_type = sum(1 for f in run if f.checksum)
    for fx in plan.type_fixes:
        one = fx.n == 1
        what = (f"of {fx.filed_as}" if fx.known else f"at {fx.filed_as} (no known target there)")
        n = nof(fx.n, "frame")
        lit = "a light" if one else "lights"
        if fx.on:
            line = (f"{n} labeled Flat {'looks' if one else 'look'} like {lit} {what} ({fx.why()}): filed as {lit} "
                    "(Fixes… to see or undo).")
        elif fx.agree:                                # every sign said lights; the user unticked it
            line = (f"{n} labeled Flat {'looks' if one else 'look'} like {lit} {what} ({fx.why()}), but "
                    f"{'stays a flat' if one else 'stay flats'} as unticked in Fixes….")
        else:
            line = (f"⚠ {n} labeled Flat may be {lit} {what} ({fx.why()}), but {fx.doubt()}, so "
                    f"{'it stays a flat' if one else 'they stay flats'}: Fixes… to file {'it' if one else 'them'} "
                    f"as {lit}.")
        plan.notes.append(line)
        plan.type_notes.append(line)


def _center(frames) -> tuple[float, float] | tuple[None, None]:
    """The median pointing of frames (RA unwrapped around the first frame's, so 359.9° and 0.1° are neighbours)."""
    pos = [(f.ra, f.dec) for f in frames if f.ra is not None and f.dec is not None]
    if not pos:
        return None, None
    r0 = pos[0][0]
    ras = sorted(((r - r0 + 180.0) % 360.0) - 180.0 + r0 for r, _d in pos)
    decs = sorted(d for _r, d in pos)
    return ras[len(ras) // 2] % 360.0, decs[len(decs) // 2]


def pointing_label(ra: float, dec: float) -> str:
    return f"RA {ra:.2f} Dec {dec:+.2f}"


def row_key(label: str) -> str:
    """Rows of one night merge by this: the name without spaces, hyphens and case, except a pointing label, which
    keeps its sign ("RA 100.00 Dec +20.00" and "… -20.00" are two places)."""
    return label if label.startswith("RA ") else norm_name(label)


def _lib_for(name: str, targets: list) -> "Target | None":
    """The library's target of this name: by folder name, else by its lights' OBJECT (a folder named 'Vega field'
    whose lights say 'Alpha Lyr')."""
    key = norm_name(name)
    if not key:
        return None
    with_pos = [t for t in targets if t.ra is not None and t.dec is not None]
    ex = exact_name(name)                             # Fable D120-5: the exact name first
    return (next((t for t in with_pos if exact_name(t.name) == ex), None)
            or next((t for t in with_pos if norm_name(t.name) == key), None)
            or next((t for t in with_pos if t.obj and norm_name(t.obj) == key), None))


def _is_name(t: "Target", key: str, targets: list) -> bool:
    """Target t is the one called key: by folder name, or by its lights' OBJECT when no folder has that name (a
    folder whose first light carries another target's name, filed by hand, is not that target)."""
    if norm_name(t.name) == key:
        return True
    return bool(t.obj and norm_name(t.obj) == key and not any(norm_name(u.name) == key for u in targets))


def _lib_label(t: "Target", targets: list) -> str:
    """The name a fixed light gets for a library target: its lights' own OBJECT when that is the folder's name or an
    alias no other folder has (a folder 'Vega field' whose lights say 'Alpha Lyr': 'Alpha Lyr'), else the folder name."""
    if t.obj and (norm_name(t.obj) == norm_name(t.name)
                  or not any(norm_name(u.name) == norm_name(t.obj) for u in targets)):
        return t.obj
    return t.name


FIRST_CENTRED_DEG = FIX_MATCH_DEG / 2              # a night's first run moves onto a library target only this close
OWN_NEARER_DEG = 0.05                                 # the name's own library place this much nearer: its own field
CARRY_GAP_MIN = 60                                    # a carried-over name follows its run within this (minutes)
ANCHOR_MIN = 3                                        # a name's place is set by a run of at least this many lights


def _segments(frames: list) -> list[list]:
    """The night's lights in time order, cut into segments: a new segment where the OBJECT name changes or the
    telescope moved more than SPLIT_DEG / 2 from the frame before (dithering, a flip's re-centring and a mosaic's
    small steps stay in one segment)."""
    out: list[list] = []
    for f in sorted(frames, key=lambda x: x.when):
        if out and norm_name(out[-1][-1].obj) == norm_name(f.obj) and \
                sep_deg(f.ra, f.dec, out[-1][-1].ra, out[-1][-1].dec) <= SPLIT_DEG / 2:
            out[-1].append(f)
        else:
            out.append([f])
    return out


def _known_target_at(plan: Plan, ra, dec, name_key: str, segs, cen, skip: set, label_of: dict):
    """The target really at (ra, dec) for lights carrying name_key: another name's own lights there that night,
    else a library target of another name (FIX_MATCH_DEG). (deg, row label, new OBJECT) or None."""
    hit = None
    for j, x in enumerate(segs):
        if j in skip or norm_name(x[0].obj) == name_key:
            continue
        dd = sep_deg(ra, dec, cen[j][0], cen[j][1])
        if dd <= FIX_MATCH_DEG and (hit is None or dd < hit[0]):
            hit = (dd, label_of.get(row_key(x[0].obj), x[0].obj), x[0].obj)
    if hit is None:
        for t in plan.targets:
            if t.ra is None or t.dec is None or _is_name(t, name_key, plan.targets):
                continue
            dd = sep_deg(ra, dec, t.ra, t.dec)
            if dd <= FIX_MATCH_DEG and (hit is None or dd < hit[0]):
                tonight = next((label_of[k] for k in label_of if not k.startswith("RA ")
                                and _is_name(t, k, plan.targets)), None)
                lab = tonight or _lib_label(t, plan.targets)
                hit = (dd, lab, lab)
    return hit


def _name_fixes(plan: Plan, rows: dict, keep: set) -> None:
    """Lights filed by where they point when the ASIAIR Autorun carried the last target's name over to the next one
    (October 2026: all 420 HD 219134 lights of a night named HAT-P-23 b). The fingerprint: the telescope moved more
    than SPLIT_DEG, but the name did not change. Each night, in time order (named lights only):
      1. CARRY-OVER: a segment of name A that comes within CARRY_GAP_MIN after a segment of A, and is more than
         SPLIT_DEG from A's ANCHOR (A's last segment of at least ANCHOR_MIN lights that was not itself carried, and
         does not sit on a known target of another name). It moves only onto the target known to be at its place:
         another name's own lights there that night, else a library target of another name (FIX_MATCH_DEG). Not when
         the library or another night of this source puts A at that place. With no known target there it stays under
         A, and a ⚠ says to check it (a mosaic or a second field of A looks the same).
      2. THE NIGHT'S FIRST SEGMENT (a name carried over from the last session): moved only onto a library target of
         another name at its place, when the library's own A is more than SPLIT_DEG away and nothing else was shot
         there that night.
    Nothing else moves; whatever stays is filed under its own name."""
    nights: dict = {}
    for key, g in rows.items():
        nights.setdefault(g.night, []).append(key)
    by_name_all: dict = {}
    for g in rows.values():
        for f in g.frames:
            if f.obj and f.ra is not None and f.dec is not None and not f.as_light:
                by_name_all.setdefault(norm_name(f.obj), []).append(f)
    # what another night can vouch for ("A is here"): only runs that could be A's own place (at least ANCHOR_MIN
    # lights, not on a library target of another name, not where another name was shot that night), so one
    # night's carried run never vouches for another night's
    own_all: dict = {}
    for _n, ks in nights.items():
        fr = [f for k in ks for f in rows[k].frames   # 1.4.0: lights saved as flats are filed by where they point
              if f.obj and f.ra is not None and f.dec is not None and f.when is not None and not f.as_light]
        sgs = _segments(fr)
        cs = [_center(x) for x in sgs]
        for i, x in enumerate(sgs):
            a = norm_name(x[0].obj)
            if len(x) < ANCHOR_MIN:
                continue
            before = [j for j in range(i) if norm_name(sgs[j][0].obj) == a]
            if before and (x[0].when - sgs[before[-1]][-1].when).total_seconds() <= CARRY_GAP_MIN * 60 and \
                    sep_deg(cs[i][0], cs[i][1], cs[before[-1]][0], cs[before[-1]][1]) > SPLIT_DEG:
                continue                              # carried-looking itself: the same ⚠ as on a one-night source
            if any(not _is_name(t, a, plan.targets) and t.ra is not None and t.dec is not None
                   and sep_deg(cs[i][0], cs[i][1], t.ra, t.dec) <= FIX_MATCH_DEG for t in plan.targets):
                continue
            if any(norm_name(y[0].obj) != a and sep_deg(cs[i][0], cs[i][1], cs[j][0], cs[j][1]) <= FIX_MATCH_DEG
                   for j, y in enumerate(sgs)):
                continue
            own_all.setdefault(a, []).extend(x)
    moves_out = []
    for night, keys in nights.items():
        frames = [f for k in keys for f in rows[k].frames
                  if f.obj and f.ra is not None and f.dec is not None and f.when is not None and not f.as_light]
        label_of = {row_key(rows[k].label): rows[k].label for k in keys}
        segs = _segments(frames)
        cen = [_center(sg) for sg in segs]

        def on_other_target(i):
            a = norm_name(segs[i][0].obj)
            return any(not _is_name(t, a, plan.targets) and t.ra is not None and t.dec is not None
                       and sep_deg(cen[i][0], cen[i][1], t.ra, t.dec) <= FIX_MATCH_DEG for t in plan.targets)

        def other_here(i):                            # a known target of another name at segment i's place
            a = norm_name(segs[i][0].obj)
            return on_other_target(i) or any(
                norm_name(x[0].obj) != a and sep_deg(cen[i][0], cen[i][1], cen[j][0], cen[j][1]) <= FIX_MATCH_DEG
                for j, x in enumerate(segs))

        carried: dict = {}                            # segment index → (how far from the name's places, kind)
        places: dict = {}                             # name → [(ra, dec)] its places so far tonight (anchors)
        seen: dict = {}                               # name → [(ra, dec)] every earlier run of it tonight (not carried)
        early: dict = {}
        last_seen: dict = {}                          # name → index of its latest segment
        for i, sg in enumerate(segs):
            a = norm_name(sg[0].obj)
            prev = last_seen.get(a)
            last_seen[a] = i
            known = places.get(a)
            own = bool(known)
            if not known:                             # no run of its own tonight yet: the library's folder of it,
                lib0 = _lib_for(sg[0].obj, plan.targets)   # when tonight's earlier runs agree or are plainly mis-named
                ok = lib0 and all(sep_deg(r, d, lib0.ra, lib0.dec) <= SPLIT_DEG or oth
                                  for (r, d), oth in early.get(a, []))
                known = [(lib0.ra, lib0.dec)] if ok else []
            if prev is not None and known and \
                    (sg[0].when - segs[prev][-1].when).total_seconds() <= CARRY_GAP_MIN * 60:
                off = min(sep_deg(cen[i][0], cen[i][1], r, d) for r, d in known)
                been = any(sep_deg(cen[i][0], cen[i][1], r, d) <= SPLIT_DEG for r, d in seen.get(a, []))
                if off > SPLIT_DEG and not been:      # far from EVERY place the name had tonight
                    lib = _lib_for(sg[0].obj, plan.targets)
                    here = (lib and sep_deg(cen[i][0], cen[i][1], lib.ra, lib.dec) <= SPLIT_DEG) or any(
                        f.night != night and sep_deg(cen[i][0], cen[i][1], f.ra, f.dec) <= SPLIT_DEG
                        for f in own_all.get(a, []))
                    if not here:
                        carried[i] = (off, "carry")
                        continue
            early.setdefault(a, []).append((cen[i], other_here(i)))
            # a run on another known target, far from the name's own places tonight, is no place of the name
            lib1 = _lib_for(sg[0].obj, plan.targets)
            first_like = (i == 0 and lib1 is not None and on_other_target(i)
                          and sep_deg(cen[i][0], cen[i][1], lib1.ra, lib1.dec) > SPLIT_DEG)
            if not (first_like or (own and other_here(i) and min(
                    sep_deg(cen[i][0], cen[i][1], r, d) for r, d in known) > SPLIT_DEG)):
                seen.setdefault(a, []).append(cen[i])
            if len(sg) >= ANCHOR_MIN and not on_other_target(i):
                places.setdefault(a, []).append(cen[i])
        # the night's first segment: a name carried over from the last session (library only)
        if segs:                                      # (segment 0 has no run before it to be carried from)
            a = norm_name(segs[0][0].obj)
            lib = _lib_for(segs[0][0].obj, plan.targets)
            if lib and sep_deg(cen[0][0], cen[0][1], lib.ra, lib.dec) > SPLIT_DEG:
                others_here = any(norm_name(x[0].obj) != a and j not in carried and sep_deg(
                    cen[0][0], cen[0][1], cen[j][0], cen[j][1]) <= FIX_MATCH_DEG for j, x in enumerate(segs) if j)
                kt = _known_target_at(plan, cen[0][0], cen[0][1], a, [], [], set(), label_of)
                # the weakest evidence (the library only), so the lights must be centred on that target, not merely
                # in its field (a polluted library folder of the name, with another target beside its real field)
                # strict only when the name is shot again later tonight (its own field may be beside that target);
                # a night that never comes back to the name keeps the full 0.3° (the October case)
                again = any(norm_name(x[0].obj) == a for x in segs[1:])
                if not others_here and kt and kt[0] <= (FIRST_CENTRED_DEG if again else FIX_MATCH_DEG):
                    carried[0] = (sep_deg(cen[0][0], cen[0][1], lib.ra, lib.dec), "first")
        # the night's first segment far from every place its name has (tonight's own runs of it, else the library),
        # with no known target there: nothing can move it, but it must not pass silently (John's manual shots,
        # 3 Dec 2026: a light named for the last session's target, 31° from that target, went by with no word)
        first_far = None
        if segs and 0 not in carried:
            a = norm_name(segs[0][0].obj)
            refs = [cen[j] for j, x in enumerate(segs) if j and j not in carried and norm_name(x[0].obj) == a
                    and len(x) >= ANCHOR_MIN]
            if not refs:
                lib = _lib_for(segs[0][0].obj, plan.targets)
                refs = [(lib.ra, lib.dec)] if lib else []
            if refs and _known_target_at(plan, cen[0][0], cen[0][1], a, segs, cen, set(carried), label_of) is None:
                off = min(sep_deg(cen[0][0], cen[0][1], r, d) for r, d in refs)
                if off > SPLIT_DEG and not any(f.path in keep for f in segs[0]):
                    first_far = (a, segs[0][0].obj, len(segs[0]), off)
        prev_hit: dict = {}
        stay: dict = {}                               # name → [name as shot, lights, farthest] left with a ⚠
        for i in sorted(carried):
            off, kind = carried[i]
            sg = segs[i]
            a = norm_name(sg[0].obj)
            hit = _known_target_at(plan, cen[i][0], cen[i][1], a, segs, cen, set(carried), label_of)
            p = prev_hit.get(a)                       # a carried run that moved on a little: same target as its part
            if hit is None and p and p[0] == i - 1 and sep_deg(cen[i][0], cen[i][1], p[2], p[3]) <= SPLIT_DEG:
                hit = (sep_deg(cen[i][0], cen[i][1], p[2], p[3]),) + tuple(p[1][1:])
            if hit is None:
                stay.setdefault(a, [sg[0].obj, 0, off])
                stay[a][1] += len(sg)
                stay[a][2] = max(stay[a][2], off)
                continue
            prev_hit[a] = (i, hit, cen[i][0], cen[i][1])
            moves_out.append((sg, sg[0].obj, hit[1], hit[2], cen[i][0], cen[i][1], off, hit[0], kind))
        if first_far is not None:
            a, name, n, far = first_far
            g = rows.get((night, row_key(name)))
            if g is not None:
                one = n == 1
                g.checks.append(("⚠ lights at another place",
                                 f"⚠ {nof(n, 'light')} named {name} at the start of the night {'was' if one else 'were'} "
                                 f"shot {far:.1f}° from where {name} is shot later that night (or your library has "
                                 "it), with no known target there: the ASIAIR may have kept the last session's target "
                                 f"name (or it is a second field or a mosaic of {name}). "
                                 f"{'It stays' if one else 'They stay'} under {name}: check {'it' if one else 'them'}."))
        for a, (name, n, far) in stay.items():
            g = rows.get((night, row_key(name)))
            if g is not None:
                one = n == 1
                g.checks.append(("⚠ lights at another place",
                                 f"⚠ {nof(n, 'light')} named {name} {'was' if one else 'were'} shot more than "
                                 f"{SPLIT_DEG:g}° (up to {far:.1f}°) from where {name} was shot before (or your "
                                 f"library has it), within the hour, "
                                 "with no known target there: the ASIAIR may have kept the last target's name (or it "
                                 f"is a second field or a mosaic of {name}). {'It stays' if one else 'They stay'} "
                                 f"under {name}: check {'it' if one else 'them'}."))
        # lights that stay under their name although they sit on another known target, while their name is shot
        # (or kept in the library) more than SPLIT_DEG away: nothing showed which is right, so a ⚠ to check them
        warned: set = set()
        for i in sorted(range(len(segs)), key=lambda k: (len(segs[k]), k)):   # a name's smaller runs first: the ⚠
            sg = segs[i]                                                       # names the odd ones out, not its main run
            a = norm_name(sg[0].obj)
            if i in carried or a in warned or any(f.path in keep for f in sg):
                continue
            hit = _known_target_at(plan, cen[i][0], cen[i][1], a, segs, cen, set(carried), label_of)
            if hit is None:
                continue
            lib = _lib_for(sg[0].obj, plan.targets)
            lib_far = lib is not None and sep_deg(cen[i][0], cen[i][1], lib.ra, lib.dec) > SPLIT_DEG
            mine = [j for j, x in enumerate(segs) if j != i and j not in carried and norm_name(x[0].obj) == a
                    and not (lib_far and sep_deg(cen[i][0], cen[i][1], cen[j][0], cen[j][1]) <= SPLIT_DEG and
                             _known_target_at(plan, cen[j][0], cen[j][1], a, segs, cen, set(carried), label_of))]
            far = [sep_deg(cen[i][0], cen[i][1], cen[j][0], cen[j][1]) for j in mine if len(segs[j]) >= ANCHOR_MIN]
            if not far and lib is None:               # a short run of the name just before counts when nothing else does
                far = [sep_deg(cen[i][0], cen[i][1], cen[j][0], cen[j][1]) for j in mine if j < i and
                       (sg[0].when - segs[j][-1].when).total_seconds() <= CARRY_GAP_MIN * 60]
            lib_d = sep_deg(cen[i][0], cen[i][1], lib.ra, lib.dec) if lib else None
            if lib_d is not None and lib_d < hit[0] - OWN_NEARER_DEG:
                continue                              # two library targets share this field: it is the name's own
            # tonight's own runs of the name decide; the library only when there are none (it may be polluted)
            if far:
                elsewhere = min(far) > SPLIT_DEG
            else:
                elsewhere = lib_d is not None and lib_d > SPLIT_DEG
            if elsewhere:
                far = far or [lib_d]
                g = rows.get((night, row_key(sg[0].obj)))
                if g is not None:
                    warned.add(a)
                    one = len(sg) == 1
                    g.checks.append(("⚠ lights on another target",
                                     f"⚠ {nof(len(sg), 'light')} named {sg[0].obj} {'was' if one else 'were'} "
                                     f"shot at {hit[1]}'s place, {min(far):.1f}° from where {sg[0].obj} is otherwise; "
                                     f"nothing showed which name is right, so {'it stays' if one else 'they stay'} "
                                     f"under {sg[0].obj}: check {'it' if one else 'them'}."))
    taken = {id(f) for m in moves_out for f in m[0]}
    cuts = _cut_name_moves(plan, rows, taken)
    # Fable D120-9: lights carried onto a cut name's run go where that run goes (its whole name), when its fix is on,
    # so one star is never split over the cut and the whole name
    whole_of = {row_key(c[1]): c[2] for c in cuts                     # Fable D120R5-2: nor a run kept as shot
                if not any((f.path in keep and f.path not in plan.as_fixed) or f.path in plan.as_shot
                           for f in c[0])}
    # Fable D120R6-1: lights carried onto a run kept as shot go to that run's row (the whole name's, where its copies
    # were found), keeping the OBJECT they got before (the cut name)
    kept_of = {row_key(c[1]): c[2] for c in cuts if any(f.path in plan.as_shot for f in c[0])}
    for i, m in enumerate(moves_out):
        w = whole_of.get(row_key(m[2]))
        if w:
            moves_out[i] = m[:2] + (w, w) + m[4:]
        elif kept_of.get(row_key(m[2])):              # Fable D120R7-4: the OBJECT their own copies have
            kw = kept_of[row_key(m[2])]
            moves_out[i] = m[:2] + (kw, kw) + m[4:]
    # Fable D120R8-1/R8-2: a carried light whose own copy is in the library (written by a name fix) keeps that
    # copy's OBJECT, whatever row it sat in on the first pass and whichever lights of its run are unticked
    cut_rows = {row_key(c[1]) for c in cuts} | {row_key(c[2]) for c in cuts}
    for i, m in enumerate(moves_out):
        objs = {plan.carry_obj[f.path] for f in m[0] if f.path in plan.carry_obj}
        if len(objs) == 1 and row_key(m[2]) in cut_rows:
            moves_out[i] = m[:3] + (next(iter(objs)),) + m[4:]
    moves_out.extend(cuts)
    _apply_fixes(plan, rows, keep, moves_out)


SHARED_NOTE = "Flats shared with another target that night (copied to each)."
CUT_LEN = 20                                          # the ASIAIR keeps this many characters of an OBJECT name


def is_cut_of(shot: str, whole: str) -> bool:
    """shot is whole cut short by the ASIAIR: 1.2.0 (John, 13 Dec 2026, Fable D120-7) the name as shot is exactly
    CUT_LEN characters (19 when the 20th was a space the FITS card drops) and is, letter for letter, the start of the
    longer whole name. 'HD 219134' is not 'HD 219134 comp' cut short, nor 'TIC 123456789' 'TIC 123456789.01'."""
    shot, whole = str(shot or "").strip(), str(whole or "").strip()
    if not shot or len(whole) <= len(shot) or not whole.startswith(shot):
        return False
    return len(shot) == CUT_LEN or (len(shot) == CUT_LEN - 1 and whole[CUT_LEN - 1] == " ")


def cut_leftovers(plan: "Plan") -> list:
    """Library folders named with a cut name beside the folder of its whole name (a Discovery folder made before
    1.2.0 filed cut names under the whole name): [(cut folder, whole folder)], offered for merging (John, 13 Dec
    2026). Only a pair whose pointings agree (or one with no light yet)."""
    out = []
    for c in plan.targets:
        whole = [t for t in plan.targets if t is not c and is_cut_of(c.name, t.name)]
        if len(whole) != 1:
            continue
        w = whole[0]
        if None not in (c.ra, c.dec, w.ra, w.dec) and sep_deg(c.ra, c.dec, w.ra, w.dec) > SPLIT_DEG:
            continue
        out.append((c.path, w.path))
    return out


def _sweep_empty(folder: str) -> None:
    """Remove the empty folders in folder, deepest first, and folder itself when it is empty: never a file."""
    for root, _dirs, _files in sorted(os.walk(folder), key=lambda x: -len(x[0])):
        try:
            os.rmdir(root)
        except OSError:
            pass


def _inside(path: str, folder: str) -> bool:
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def stuck_leftovers(pairs: list, busy=(), blocked: list | None = None) -> tuple[list, list, list]:
    """Fable D120R2-5: (pairs a merge can still move something from, pairs holding only files already in the whole
    name's folder: those need a look by hand, and are not offered again, pairs on two drives: by hand too).
    A cut-name folder with nothing left in it is swept, unless a row of the scan goes into it (busy). blocked, when
    given, gets (cut folder, whole folder, [files standing where a night folder would go]) (Fable D120R5-3)."""
    go, stuck, drives = [], [], []
    for c, w in pairs:
        movable, clash, block = merge_plan(c, w)
        try:
            other = os.stat(c).st_dev != os.stat(w).st_dev     # Fable D120R3-3: a merge only renames
        except OSError:
            other = False
        if other and (movable or clash or block):
            drives.append((c, w))
            continue
        if block and blocked is not None:
            blocked.append((c, w, _blocking(c, w)))
        if movable:
            go.append((c, w))
        elif clash and not block:                     # Fable D120R6-4: the blocked note says it until moved
            stuck.append((c, w))
        elif block:
            pass                                      # its own note (Fable D120R5-3)
        elif not any(_inside(b, c) for b in busy):    # Fable D120R3-6: nothing left in it: its empty folders go
            _sweep_empty(c)
    return go, stuck, drives


def _cut_name_moves(plan: Plan, rows: dict, taken: set) -> list:
    """1.2.0 (John, 12 Dec 2026, nit 4): the ASIAIR cuts a long OBJECT short ('2MASS J02481220+5052548' is shot as
    '2MASS J02481220+5052'), so the night was filed as a new Discovery target and its quality check could not place
    the star. Lights whose name is cut (is_cut_of: exactly 20 characters, the literal start of the longer name) of
    exactly one longer name (a library target's folder or its lights' OBJECT, or another row that night) go to that
    target, and their library copies get its whole name as OBJECT (the cut name kept as ORIGOBJ), as a name fix the
    user can untick in Fixes…. The pointings must agree when both are known (a folder made by hand with no light
    yet has none). A library folder of the cut name itself (left from before 1.2.0) does not stop it: its nights are
    offered for merging into the whole name's folder (cut_leftovers)."""
    out = []
    by_night: dict = {}
    for key, g in rows.items():
        by_night.setdefault(g.night, []).append(key)
    for key, g in list(rows.items()):
        if g.kind != "target" or not g.label or g.label.startswith("RA "):
            continue
        cut = norm_name(g.label)
        fr = [f for f in g.frames if id(f) not in taken and norm_name(f.obj) == cut and not f.as_light]
        if not fr:
            continue
        shots = {str(f.obj or "").strip() for f in fr}
        cands: dict = {}                              # the target (Fable D120-17) → (whole name, ra, dec)
        for t in plan.targets:
            for nm in (t.name, t.obj):
                if nm and all(is_cut_of(sh, nm) for sh in shots):
                    cands.setdefault(("lib", t.path), (nm.strip(), t.ra, t.dec))
                    break
        for k2 in by_night.get(g.night, []):
            o = rows[k2]
            if o is g or o.kind != "target" or o.label.startswith("RA "):
                continue
            if all(is_cut_of(sh, o.label) for sh in shots):
                ora, odec = _center(o.frames)
                lib = next((t for t in plan.targets if exact_name(t.name) == exact_name(o.label)), None)
                cands.setdefault(("lib", lib.path) if lib else ("row", row_key(o.label)), (o.label, ora, odec))
        if len(cands) != 1:
            continue                                  # none, or more than one name it could be: left as shot
        whole, tra, tdec = next(iter(cands.values()))
        if norm_name(whole) == cut:
            continue                                  # Fable D120R2-9: one name to the shared rule ('… b'): no cut
        # a library folder that is this name under another folder name (its lights say it), and is not the whole
        # name's: the library knows the name as it is, so it is not cut
        if any(_is_name(t, cut, plan.targets) and exact_name(t.name) != exact_name(g.label)
               and not any(is_cut_of(sh, t.name) for sh in shots) for t in plan.targets):
            continue
        cra, cdec = _center(fr)
        d = sep_deg(cra, cdec, tra, tdec) if None not in (cra, cdec, tra, tdec) else None
        if d is not None and d > SPLIT_DEG:
            continue                                  # the pointing disagrees: a name alone moves nothing
        out.append((fr, g.label, whole, whole, cra, cdec, d or 0.0, d, "cut"))
    return out


def _split_as_shot(plan: Plan, moves: list) -> list:
    """Fable D120R4-2: a run whose lights are partly in the library as shot already is two fixes: those lights (off,
    the library decides) and the rest (as the user chose), so new lights of the same run still get their fix."""
    out = []
    for m in moves:
        cl = m[0]
        lib = [f for f in cl if f.path in plan.as_shot]
        fixed = [f for f in cl if f.path in plan.as_fixed and f.path not in plan.as_shot]   # Fable D120R7-6
        rest = [f for f in cl if f.path not in plan.as_shot and f.path not in plan.as_fixed]
        if lib:
            out.append((lib,) + tuple(m[1:]) + ("shot",))
        if fixed:
            out.append((fixed,) + tuple(m[1:]) + ("fixed",))
        if rest:
            out.append((rest,) + tuple(m[1:]) + ("",))
    return out


def _apply_fixes(plan: Plan, rows: dict, keep: set, moves: list) -> None:
    plan.kept_as_shot = plan.kept_fixed = plan.kept_fixed_carry = 0
    for cl, shot_as, filed, new_obj, cra, cdec, off, to_deg, kind, lib_kind in _split_as_shot(plan, moves):
        library = lib_kind == "shot"
        night = cl[0].night
        if not fitsinfo.card_holds(new_obj or ""):
            new_obj = ""                              # a name a header card cannot hold whole
        whens = [f.when for f in cl if f.when is not None]
        on = lib_kind == "fixed" or (not library and not any(f.path in keep for f in cl))
        if library:
            plan.kept_as_shot += len(cl)
        if lib_kind == "fixed" and kind == "cut":
            plan.kept_fixed += len(cl)
        elif lib_kind == "fixed":
            plan.kept_fixed_carry += len(cl)
        holds = {id(f) for f in cl if new_obj and not f.checksum and fitsinfo.card_holds(f.obj)}
        fix = NameFix(paths=[f.path for f in cl], night=night, shot_as=shot_as, filed_as=filed, new_obj=new_obj,
                      ra=cra, dec=cdec, off_deg=off, to_deg=to_deg,
                      first=min(whens) if whens else None, last=max(whens) if whens else None, on=on,
                      night_lon=next((f.sitelong for f in cl if f.sitelong is not None), None),
                      kept_obj=len(cl) - len(holds) if new_obj else 0, kind=kind, library=bool(lib_kind),
                      lib_fixed=lib_kind == "fixed")
        plan.fixes.append(fix)
        if library:                                   # Fable D120R5-1: filed where the as-shot copies were found
            ids = {id(f) for f in cl}                 # (the whole name's night folder), OBJECT left as shot, so the
            src = rows.get((night, row_key(shot_as)))  # copy finds them there; one row with the rest of the run
            if src is not None:
                src.frames = [f for f in src.frames if id(f) not in ids]
            for f in cl:                              # Fable D120R6-4: the ingest log says OBJECT is as shot
                f.shot_as, f.new_obj, f.fix_kind = f.obj, "", "cut"
            k2 = (night, row_key(filed))
            dest = rows.get(k2)
            if dest is None:
                dest = rows[k2] = Group(kind="target", label=filed, night=night)
            dest.frames.extend(cl)
            continue
        if not on:
            continue
        ids = {id(f) for f in cl}
        src = rows.get((night, row_key(shot_as)))
        if src is not None:
            src.frames = [f for f in src.frames if id(f) not in ids]
        for f in cl:
            f.shot_as = f.obj
            f.new_obj = new_obj if id(f) in holds else ""
            f.fixed_from = shot_as
            f.fix_kind = kind
        k2 = (night, row_key(filed))
        dest = rows.get(k2)
        if dest is None:
            dest = rows[k2] = Group(kind="target", label=filed, night=night)
        dest.frames.extend(cl)
    for key in [k for k, g in rows.items() if not g.frames]:
        del rows[key]
    for g in rows.values():
        cut = [f for f in g.frames if f.fixed_from and f.fix_kind == "cut"]
        if cut:                                       # 1.2.0 (nit 4): a name the camera cut short
            n = len(cut)
            one = n == 1
            names = ", ".join(sorted({f.fixed_from for f in cut}))
            kept = [f for f in cut if not f.new_obj]
            cp = "copy" if one else "copies"
            how = (f"OBJECT set to the whole name in the library {cp}, the cut name kept as ORIGOBJ" if not kept else
                   "OBJECT left as shot (a CHECKSUM card, or a name a header card cannot hold whole)"
                   if len(kept) == n else
                   f"OBJECT set to the whole name in the library copies, the cut name kept as ORIGOBJ ({len(kept)} "
                   "left as shot: a CHECKSUM card)")
            g.checks.append((f"{n} name{'' if one else 's'} fixed",
                             f"{nof(n, 'light')} named {names} (the camera cut the name short) "
                             f"{'is' if one else 'are'} filed with {g.label}; {how}."))
        moved = [f for f in g.frames if f.fixed_from and f.fix_kind != "cut"]
        if not moved:
            continue
        n = len(moved)
        names = ", ".join(sorted({f.fixed_from for f in moved}))
        one = n == 1
        kept = [f for f in moved if not f.new_obj]
        if not kept:
            how = " (OBJECT fixed in the library copy, the old name kept as ORIGOBJ)."
        elif len(kept) == n:
            how = (" (OBJECT left as shot: a CHECKSUM card, or a name a header card cannot hold whole; SHOBS-P will "
                   "show the old name for it).")
        else:
            how = (f" (OBJECT fixed in the library copy, the old name kept as ORIGOBJ; {len(kept)} left as shot "
                   "because of a CHECKSUM card or a name a card cannot hold whole).")
        first = all(f.fix_kind == "first" for f in moved)
        why = (f"the night's first {'light' if one else 'lights'}, still under the last session's name; your library "
               f"has {names} elsewhere" if first else
               f"more than {SPLIT_DEG:g}° from the {names} lights just before (the ASIAIR kept the last target's name)")
        g.checks.append((f"{n} name{'' if one else 's'} fixed",
                         f"{nof(n, 'light')} named {names} {'was' if one else 'were'} shot here, {why}, so "
                         f"{'it is' if one else 'they are'} filed with {g.label}{how}"))


def _same_frame(a: str, b: str, sample: int = 1 << 20) -> bool:
    """Two files are the same exposure: same DATE-OBS, same pixel-data size, and the same first and last megabyte of
    pixel data (each read from its own header's length, so a copy whose header was repaired in place, as the October
    fixer did, still counts). Quick: never the whole file."""
    try:
        ha, la = fitsinfo.read_header_info(a)
        hb, lb = fitsinfo.read_header_info(b)
        if str(ha.get("DATE-OBS")) != str(hb.get("DATE-OBS")):
            return False
        if fitsinfo.is_fz(a) or fitsinfo.is_fz(b):     # 1.4.2: a packed frame's copy is the same file, byte for byte
            return os.path.getsize(a) == os.path.getsize(b) and _same_bytes(a, b)
        n = fitsinfo.data_bytes(ha)
        if n != fitsinfo.data_bytes(hb) or n == 0:
            return False
        with fitsinfo.open_frame(a) as fa, fitsinfo.open_frame(b) as fb:   # a .FITS.gz read through gzip
            for off in (0, max(0, n - sample)):        # forward only (a gzip stream seeks forward cheaply)
                fa.seek(la + off)
                fb.seek(lb + off)
                if fa.read(min(sample, n)) != fb.read(min(sample, n)):
                    return False
        return True
    except (OSError, EOFError, zlib.error, fitsinfo.BadFits):
        return False


def _type_copies_there(plan: Plan) -> None:
    """1.4.0 (Fable 140R2-1): a light saved as a flat whose type-fixed copy is already where it goes (an earlier
    ingest of the same source) keeps the OBJECT that copy has, so the copy is found there again, not refused as a
    different file (the target's folder renamed since, or its lights' OBJECT spelled otherwise now)."""
    for g in plan.groups:
        if g.kind != "target":
            continue
        for f in g.frames:
            if not f.as_light:
                continue
            there = _dest_for(g, f, False)
            if not os.path.isfile(there):
                continue
            if f.checksum:                            # Fable 140R4-1: its copy is byte for byte, header as shot
                f.type_there = _same_frame(there, f.path)
                continue
            try:
                h = fitsinfo.read_header(there)
            except (OSError, fitsinfo.BadFits):
                continue
            if "ORIGTYPE" in h and _same_frame(there, f.path):
                have = str(h.get("OBJECT") or "").strip()
                f.type_obj = have if have and fitsinfo.card_holds(have) else ""
                f.type_there = True
    _as_flat_checks(plan)


def _as_flat_checks(plan: Plan) -> None:
    """1.4.0 (#7): each row's check for its lights saved as flats, said once every copy's OBJECT is settled (Fable
    140R3-1: after _type_copies_there, so a copy already in the library is never said to get an OBJECT it lacks)."""
    for g in plan.groups:
        if g.kind != "target":
            continue
        tf = [f for f in g.frames if f.as_light]
        if not tf:
            continue
        n = len(tf)
        one = n == 1
        new = [f for f in tf if not f.type_there]
        there = n - len(new)
        kept = [f for f in new if f.checksum]
        renamed = sum(1 for f in new if _frame_name(f) != _library_name(f.path))
        objs = sorted({f.type_obj for f in new if f.type_obj and not f.checksum})
        bits = []
        if len(kept) < len(new):
            bits.append("IMAGETYP set to Light in the library " + ("copy" if len(new) == 1 else "copies")
                        + ", the type as shot kept as ORIGTYPE")
        if renamed:
            bits.append("the file name Flat_… made Light_…")
        if objs:
            bits.append("OBJECT set to " + ", ".join(objs))
        if kept:
            k = len(kept)
            bits.append("the header left as shot (a CHECKSUM card)" if k == n else
                        f"{k} with a CHECKSUM card keep{'s' if k == 1 else ''} the header as shot")
        if there:
            bits.append(("already in the library" if there == n else f"{there} already in the library")
                        + ", as filed before (OBJECT as it is there)")
        g.checks.append((f"{n} light{'' if one else 's'} shot as flat{'' if one else 's'}",
                         f"{nof(n, 'frame')} labeled Flat {'is' if one else 'are'} filed as "
                         f"{'a light' if one else 'lights'} of {g.label} (the camera was left in Flat mode); "
                         f"{'; '.join(bits)}."))


def _as_shot_copy(path: str, shot_as: str) -> bool:
    """Fable D120R4-1: a library copy that carries the name as shot (OBJECT unchanged, no ORIGOBJ), not one an
    ordinary fixed ingest made (OBJECT the whole name, the cut name kept as ORIGOBJ)."""
    try:
        h = fitsinfo.read_header(path)
    except (OSError, EOFError, zlib.error, fitsinfo.BadFits):
        return False
    return "ORIGOBJ" not in h and str(h.get("OBJECT", "")).strip() == (shot_as or "").strip()


def _copy_in(folders: list, path: str):
    """The library copy of the source frame path in the first of these night folders that holds one (also the
    "name (2).fit" an earlier ingest may have used), else False."""
    stem, ext = os.path.splitext(safe_name(_library_name(path)))
    for folder in folders:
        if not folder:
            continue
        for j in range(1, 10):
            there = os.path.join(folder, "Lights", f"{stem}{ext}" if j == 1 else f"{stem} ({j}){ext}")
            if _same_frame(there, path):
                return there
    return False


def _unticked_as_shot(plan: Plan, step=None, cancel=None, carry_obj: dict | None = None) -> tuple[set, set]:
    """Fable D120R5-5: lights of a cut-name fix the user unticked whose copies with the name as shot are already in
    the whole name's folder: they stay a grayed row whatever the tick of the rest of the run. Also (Fable D120R7-6)
    those whose copies there are fixed already (OBJECT the whole name, ORIGOBJ the cut name): their fix stays on, as
    the library has it. Also (Fable D120R8-5) lights carried onto another target's run, fix unticked, whose copies are
    already in that target's folder from an ingest with the fix on: their fix stays on too, so the same exposures are
    never filed a second time under the name they were shot with. Returns (as shot, fixed)."""
    out: set = set()
    fixed: set = set()
    by_path = {f.path: f for g in plan.groups for f in g.frames}
    fxs = [fx for fx in plan.fixes if not fx.on and not fx.library]
    # a run carried onto a cut name is filed under the whole name (Fable D120-9): look for its copies there
    whole = {row_key(c.shot_as): c.filed_as for c in plan.fixes if c.kind == "cut"}
    todo, k = sum(len(fx.paths) for fx in fxs), 0
    for fx in fxs:
        goes_to = whole.get(row_key(fx.filed_as), fx.filed_as) if fx.kind != "cut" else fx.filed_as
        t = match_target(goes_to, fx.ra, fx.dec, plan.targets)
        for p in fx.paths:
            if cancel is not None and cancel.is_set():     # Fable D120R6-5
                raise Cancelled()
            k += 1
            if step and (k % 10 == 0 or k == todo):
                step(f"Looking for earlier copies under the old name: {k} of {todo}")
            if t is None:
                continue
            f = by_path.get(p)
            if f is None:
                continue
            folder = os.path.join(t.path, _night_folder(t.path, fx.night, plan.style, f.mobs))
            same = _copy_in([folder], p)
            if not same:
                continue
            if fx.kind != "cut":                      # Fable D120R8-5: a carried light filed there by its fix:
                obj = _copy_object(same, f.obj)       # its copy has the target's OBJECT (ORIGOBJ the name as shot),
                if any(obj and (obj == x or is_cut_of(obj, x)) for x in {fx.new_obj, fx.filed_as, goes_to} - {""}) or \
                        (f.checksum and not obj and _as_shot_copy(same, f.obj)):   # or, with a CHECKSUM card, as shot
                    fixed.add(p)
                    if obj and carry_obj is not None:  # the OBJECT its copy has decides (Fable D120R8-1)
                        carry_obj[p] = obj
            elif _as_shot_copy(same, f.obj):
                out.add(p)
            elif _fixed_copy(same, f.obj, fx.filed_as):
                fixed.add(p)
    return out, fixed


def _fixed_copy(path: str, shot_as: str, whole: str) -> bool:
    """Fable D120R7-6: a library copy an ordinary fixed ingest made (OBJECT the whole name, ORIGOBJ the cut name)."""
    try:
        h = fitsinfo.read_header(path)
    except (OSError, EOFError, zlib.error, fitsinfo.BadFits):
        return False
    return str(h.get("ORIGOBJ", "")).strip() == (shot_as or "").strip() and \
        str(h.get("OBJECT", "")).strip() == (whole or "").strip()


def _copy_object(path: str, shot_as: str) -> str:
    """Fable D120R8-1: the OBJECT of a carried light's library copy, when a fix wrote it (ORIGOBJ the name as shot)."""
    try:
        h = fitsinfo.read_header(path)
    except (OSError, EOFError, zlib.error, fitsinfo.BadFits):
        return ""
    if str(h.get("ORIGOBJ", "")).strip() != (shot_as or "").strip():
        return ""
    return str(h.get("OBJECT", "")).strip()


def _old_copies_note(plan: Plan, step=None, cancel=None) -> dict:
    """A light now filed by its pointing may already be in the library under its old name (ingested before M2, or
    with the fix unticked): that copy stays where it is, so a ⚠ says so (it would join that target's reduction).
    Returns the source paths of cut-name lights whose copy with the name as shot is already in the very folder the
    fix files them in (Fable D120R3-4, also when their fix is unticked: D120R5-5): the scan sorts again with the fix
    off for those lights, filed in that folder (D120R5-1). Returns {"as_shot": those, "fixed": unticked lights whose
    copies there are fixed already (D120R7-6), "carry_obj": carried lights whose own copies there were written by a
    name fix -> the OBJECT those copies have (D120R7-4, D120R8-1), "carry_diff": those of them whose copy's OBJECT is
    not the one planned (the scan sorts again)}."""
    carry_obj: dict = {}
    carry_diff: set = set()
    by_label = {(g.night, row_key(g.label), any(x.mobs for x in g.frames)): g
                for g in plan.groups if g.kind == "target"}
    found: dict = {}
    here: set = set()                                 # Fable D120R3-4: earlier copies in the folder they go to now
    todo = sum(1 for g in plan.groups for f in g.frames if f.fixed_from)
    k = 0
    for g in plan.groups:
        for f in g.frames:
            if not f.fixed_from:
                continue
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            k += 1
            if step and (k % 10 == 0 or k == todo):
                step(f"Looking for earlier copies under the old name: {k} of {todo}")
            old = by_label.get((g.night, row_key(f.fixed_from), f.mobs))
            folder = old.folder if old else ""
            if not folder:
                t = match_target(f.fixed_from, None, None, plan.targets)
                if t is not None:
                    folder = os.path.join(t.path, _night_folder(t.path, g.night, plan.style, f.mobs))
            if f.fix_kind != "cut" and g.folder:       # Fable D120R7-4
                mine = _copy_in([g.folder], f.path)
                o = _copy_object(mine, f.shot_as or f.obj) if mine else ""       # Fable D120R8-1
                if o and (o == g.label or is_cut_of(o, g.label) or is_cut_of(g.label, o)):
                    carry_obj[f.path] = o
                    if f.new_obj and o != f.new_obj:
                        carry_diff.add(f.path)
            # Fable D120R6-2: the folder its fix files it in first, on its own: an as-shot copy there decides
            if f.fix_kind == "cut" and g.folder:
                mine = _copy_in([g.folder], f.path)
                if mine and _as_shot_copy(mine, f.obj):
                    here.add(f.path)
                    continue
            # Fable D120R5-1: a cut-name light is also looked for in the folder its fix files it in (the whole name's
            # folder, which the cut name leads to only while that folder's first light says the cut name)
            same = _copy_in([folder] + ([g.folder] if f.fix_kind == "cut" and g.folder else []), f.path)
            if same:
                folder = os.path.dirname(os.path.dirname(same))
            if same and f.fix_kind == "cut" and g.folder and \
                    os.path.normcase(os.path.normpath(folder)) == os.path.normcase(os.path.normpath(g.folder)):
                if _as_shot_copy(same, f.obj if f.obj else f.fixed_from):
                    here.add(f.path)                  # already where the fix files it, with the name as shot
                continue                              # (a fixed copy, Fable D120R4-1: the copy finds it as it is)
            if same:
                found.setdefault((f.fixed_from, folder, f.fix_kind == "cut"), []).append(same)
    for (name, folder, cut), fl in found.items():
        one = len(fl) == 1
        names = ", ".join(os.path.basename(x) for x in fl[:3]) + (f" and {len(fl) - 3} more" if len(fl) > 3 else "")
        if cut:                                      # the note is written once the leftover folders are known
            plan.cut_found.append((name, folder, fl, names))
            continue
        plan.notes.append(f"⚠ {nof(len(fl), 'light')} now filed by {'its' if one else 'their'} pointing "
                          f"{'is' if one else 'are'} already in {folder} under {name} (from an earlier ingest, the same "
                          f"exposures: {names}). That copy is left as it is: remove {'it' if one else 'them'} "
                          f"by hand so {name}'s reduction does not use the wrong frames.")
    shot, fixed = _unticked_as_shot(plan, step, cancel, carry_obj)
    return {"as_shot": here | shot, "fixed": fixed, "carry_obj": carry_obj,
            "carry_diff": carry_diff}


def _cut_copies_notes(plan: Plan) -> None:
    """Earlier copies under a cut name (Fable D120-12, D120R3-4/5): the Merge button named only where it is offered."""
    if plan.kept_as_shot:
        n = plan.kept_as_shot
        plan.notes.append(f"{nof(n, 'light')} with a name the camera cut short {'is' if n == 1 else 'are'} already in "
                          "the whole name's folder with the name as shot (an earlier ingest with the fix unticked, a "
                          "merged night, or a CHECKSUM card), so "
                          f"the fix is left off for {'it' if n == 1 else 'them'} and the copy finds "
                          f"{'it' if n == 1 else 'them'} there (Fixes… shows {'it' if n == 1 else 'them'}).")
    if plan.kept_fixed:                               # Fable D120R7-6
        n = plan.kept_fixed
        plan.notes.append(f"{nof(n, 'light')} with a name the camera cut short {'is' if n == 1 else 'are'} already in "
                          "the whole name's folder under the whole name (an earlier ingest with the fix on), so the "
                          f"fix stays on for {'it' if n == 1 else 'them'} and the copy finds "
                          f"{'it' if n == 1 else 'them'} there (Fixes… shows {'it' if n == 1 else 'them'}).")
    if plan.kept_fixed_carry:                         # Fable D120R8-5
        n = plan.kept_fixed_carry
        plan.notes.append(f"{nof(n, 'light')} filed by {'its' if n == 1 else 'their'} pointing "
                          f"{'is' if n == 1 else 'are'} already in the library with the target "
                          f"{'it was' if n == 1 else 'they were'} shot at (an earlier ingest with the fix on), so the fix stays on for "
                          f"{'it' if n == 1 else 'them'} and the copy finds {'it' if n == 1 else 'them'} there "
                          f"(Fixes… shows {'it' if n == 1 else 'them'}).")
    offered = {os.path.normcase(os.path.normpath(c)) for c, _w in plan.cut_leftovers}
    for name, folder, fl, names in plan.cut_found:
        one = len(fl) == 1
        head = (f"⚠ {nof(len(fl), 'light')} now filed under the whole name {'is' if one else 'are'} already in "
                f"{folder} under the cut name {name} (from an earlier ingest, the same exposures: {names}). ")
        if os.path.normcase(os.path.normpath(os.path.dirname(folder))) in offered:
            plan.notes.append(head + "Merge cut-name folders… moves that folder's nights into the whole name's "
                              "folder (scan again after it), or remove the copies by hand.")
        else:
            plan.notes.append(head + f"Compare them and remove {'that copy' if one else 'those copies'} by hand.")


def _focus_ok(a, b, tol: float = FLAT_FOCUS_STEPS) -> bool:
    return a.focus is None or b.focus is None or abs(a.focus - b.focus) <= tol


def _suits(flat, light, tol: float = FLAT_FOCUS_STEPS) -> bool:
    return (flat.rotator is None or light.rotator is None or _angle_close(light.rotator, flat.rotator)) \
        and _focus_ok(flat, light, tol)


def _own_flats(g, tol: float) -> bool:
    """The target has flats (not dark-flats) from its own night that suit its lights (camera angle and focus)."""
    return any(x.kind == "flat" and x.night == g.night and any(_suits(x, light, tol) for light in g.frames)
               for x in g.flats)


def folder_key(g) -> object:
    """Fable D120R7-1: rows going to one folder are one place (a flat dealt to both is one copy there)."""
    return os.path.normcase(os.path.normpath(g.folder)) if g.folder else id(g)


def _group(plan: Plan, frames: list[Frame], ask_vsx, step, cancel=None, keep: set | None = None) -> None:
    lco = [f for f in frames if f.lco]                # 1.4.2 (#15): LCO's telescopes are sorted on their own
    frames = [f for f in frames if not f.lco]
    # M2: frames already calibrated (or masters) are not raw data: they go to Unsorted, apart from the raw frames
    precal = [f for f in frames if f.precal]
    frames = [f for f in frames if not f.precal]
    lights = [f for f in frames if f.kind == "light"]
    flats = [f for f in frames if f.kind in ("flat", "darkflat")]
    darks = [f for f in frames if f.kind == "dark"]
    bias = [f for f in frames if f.kind == "bias"]
    undated = [f for f in lights + flats + precal if f.night is None]
    if undated:
        plan.undated_note = undated_words(len(undated))
        plan.notes.append(plan.undated_note)
    # lights: one row per (night, target); a target is its OBJECT name, else its pointing
    rows: dict[tuple, Group] = {}
    for f in lights:
        key_name = f.obj or f.row_label or (pointing_label(f.ra, f.dec) if f.ra is not None else "Unnamed target")
        key = (f.night, row_key(key_name))
        g = rows.get(key)
        if g is None:
            g = Group(kind="target", label=key_name, night=f.night)
            rows[key] = g
        g.frames.append(f)
    _name_fixes(plan, rows, keep or set())
    for key in list(rows):                            # MicroObservatory frames never share a row (a night folder)
        g = rows[key]                                 # with your own frames of the same target and night
        theirs = [f for f in g.frames if f.mobs]
        if theirs and len(theirs) < len(g.frames):
            g.frames = [f for f in g.frames if not f.mobs]
            m = Group(kind="target", label=g.label, night=g.night)
            m.frames = theirs
            if any(f.fixed_from for f in theirs):     # a name fix that moved some of its frames: said on both rows
                m.checks = list(g.checks)
            rows[key + ("mobs",)] = m
    looked: dict[str, tuple[str, str]] = {}
    for g in rows.values():
        ras = [f.ra for f in g.frames if f.ra is not None]
        decs = [f.dec for f in g.frames if f.dec is not None]
        ra = sorted(ras)[len(ras) // 2] if ras else None
        dec = sorted(decs)[len(decs) // 2] if decs else None
        g.existing = g.matched = match_target(g.label, ra, dec, plan.targets)
        if g.frames and all(f.as_light for f in g.frames):   # 1.4.0 (Fable 140R2-2): the fix's own choice of target
            g.existing = g.matched = g.frames[0].as_target
        if g.existing:
            g.work, g.work_why, g.target_name = g.existing.work, "already in the library", g.existing.name
        else:
            if g.label not in looked:
                if cancel is not None and cancel.is_set():
                    return
                step(f"Guessing the kind of work for {g.label}")
                if any(f.mobs for f in g.frames) and not lookup.looks_like_planet(g.label) \
                        and not lookup.looks_like_host(g.label):
                    # MicroObservatory nights reach you through Exoplanet Watch: transits (changeable, as any guess)
                    looked[g.label] = ("Exoplanet", "a MicroObservatory (Exoplanet Watch) night")
                else:
                    looked[g.label] = lookup.guess_work(g.label, ask_vsx)
            g.work, g.work_why = looked[g.label]
            g.target_name = safe_name(g.label)
        plan._place(g)
    # flats go with the night's targets shot at the same camera angle (ROTATOR, mod 180: a flip keeps the angle)
    by_night: dict = {}
    for g in rows.values():
        if not any(x.mobs for x in g.frames):         # MicroObservatory delivers its nights without flats
            by_night.setdefault(g.night, []).append(g)
    loose: dict = {}
    off_angle: set = set()
    off_focus: set = set()
    for f in flats:
        cands = by_night.get(f.night, [])
        if f.rotator is not None and cands:
            same = [g for g in cands if any(x.rotator is None or _angle_close(x.rotator, f.rotator)
                                            for x in g.frames)]
            if same:
                cands = same
            else:
                off_angle.update(id(g) for g in cands)    # no target that night at the flats' angle
        if f.focus is not None and cands:               # M2: and at the lights' focus (a defocused campaign's own)
            same = [g for g in cands if any(_suits(f, x, plan.flat_focus) for x in g.frames)]
            if same:
                cands = same
            elif not any(id(g) in off_angle for g in cands):
                off_focus.update(id(g) for g in cands)
        if cands:
            for g in cands:
                g.flats.append(f)
        else:
            loose.setdefault(f.night, []).append(f)
    for g in rows.values():
        if id(g) in off_angle:
            g.note = "⚠ Its flats are at another camera angle than its lights."
        elif id(g) in off_focus:
            g.note = f"⚠ Its flats are at another focus than its lights (more than {plan.flat_focus:,.0f} steps)."
    # flats from a night with no lights (shot at dawn after a session, or in daylight before the next): with the
    # targets at the same camera angle the night before, else the night after, in this source
    # each such flat on its own, as same-night flats are (an in-focus and a defocused set the next afternoon both
    # find their lights; a focus run in small steps is not held back whole)
    left: dict = {}                                   # night → [(flats of one focus set, targets at its angle only)]
    for night, fl in list(loose.items()):
        if night is None or by_night.get(night):
            continue
        rest, near_of = [], {}
        for f in fl:
            joined = False
            near_all = []
            for other in (night - timedelta(days=1), night + timedelta(days=1)):
                near = [g for g in by_night.get(other, []) if any(
                    f.rotator is None or x.rotator is None or _angle_close(x.rotator, f.rotator) for x in g.frames)]
                near_all.extend(near)
                cands = [g for g in near if any(_suits(f, x, plan.flat_focus) for x in g.frames)]
                if f.focus is None:                   # M5 (was 0.4.1): a flat with no FOCUSPOS can't show it suits a
                    cands = [g for g in cands         # night that has its own good flats: those are what it needs
                             if not _own_flats(g, plan.flat_focus)]
                if cands:
                    for g in cands:
                        g.flats.append(f)
                        g.note = g.note or (f"Its flats are from the night of {night_name(night, plan.style)} "
                                            "(no lights that night).")
                    joined = True
                    break
            if not joined:
                rest.append(f)
                near_of[id(f)] = near_all
        if rest:
            loose[night] = rest
            left[night] = [(part, list({id(g): g for f in part for g in near_of[id(f)]}.values()))
                           for part in _focus_sets(rest, plan.flat_focus)]
        else:
            del loose[night]
    targets = sorted(rows.values(), key=lambda g: (g.night or date.min, g.label.lower()))
    _nearest_flats(targets)
    plan.groups.extend(targets)
    plan.share_notes()
    for night, fl in sorted(loose.items(), key=lambda x: x[0] or date.min):
        folder = os.path.join(plan.library, "Unsorted", night_name(night, plan.style) if night else "Undated")
        note = "No lights that night: kept in Unsorted."
        said = []
        for part, near in left.get(night, []):
            foc = [f.focus for f in part if f.focus is not None]
            off = list({id(g): g for g in near}.values())
            if not (off and foc):
                continue
            mid = round(_median(foc))
            for g in off:
                lf = [x.focus for x in g.frames if x.focus is not None]
                at = f" (its lights are at {round(_median(lf)):,})" if lf else ""
                said.append(f"{nof(len(part), 'flat')} at focus {mid:,} {'is' if len(part) == 1 else 'are'} more "
                            f"than {plan.flat_focus:,.0f} steps from {g.label}{at}")
                g.checks.append(("flats at another focus",
                                 f"The flats of {night_name(night, plan.style)} at focus {mid:,} are more than "
                                 f"{plan.flat_focus:,.0f} steps from these lights, so they were not used (kept in "
                                 "Unsorted)."))
        if said:
            note = "No lights that night, and " + "; ".join(dict.fromkeys(said)) + ". Kept in Unsorted."
        plan.groups.append(Group(kind="flats", label="Flats with no lights that night", night=night, frames=fl,
                                 folder=folder, note=note))
    _focus_note(plan, targets)
    for g in targets:
        if any(f.mobs for f in g.frames):             # MicroObservatory delivers no flats: nothing to say
            continue
        if not g.flats and not any(c[0] == "flats at another focus" for c in g.checks):
            g.checks.insert(0, ("no flats", "No flats for this night in this source."))
    # MicroObservatory darks come with their night's lights (another camera than yours): they stay with that night,
    # in its Darks folder, and never go to (or replace) the library's Darks
    mobs_darks = [f for f in darks if f.mobs]
    darks = [f for f in darks if not f.mobs]
    mobs_rows = [g for g in targets if any(x.mobs for x in g.frames)]
    loose_md: dict = {}
    for f in mobs_darks:
        cands = [g for g in mobs_rows if g.night == f.night]
        if not cands and f.night is not None:
            cands = [g for g in mobs_rows if g.night in (f.night - timedelta(days=1), f.night + timedelta(days=1))]
        if cands:
            for g in cands:
                g.frames.append(f)
        else:
            loose_md.setdefault(f.night, []).append(f)
    for g in mobs_rows:
        nd = g.count("dark")
        if nd and not g.note:                          # a plain note (the Checks column keeps '✔ its own darks')
            g.note = (f"Its {nof(nd, 'MicroObservatory dark')} {'goes' if nd == 1 else 'go'} with this night (its "
                      "Darks folder), not to your library's Darks.")
    for night, fl in sorted(loose_md.items(), key=lambda x: x[0] or date.min):
        nm = (night_name(night, plan.style) if night else "Undated") + " MOBS"
        plan.groups.append(Group(kind="flats", label="MOBS darks with no lights", night=night, frames=fl,
                                 folder=os.path.join(plan.library, "Unsorted", nm, "Darks"),
                                 note="No MicroObservatory lights for these darks here: kept in Unsorted."))
    # darks: one set per exposure; bias: one set
    by_exp: dict = {}
    for f in darks:
        by_exp.setdefault(round(f.exptime, 3) if f.exptime is not None else None, []).append(f)
    for exp, fl in sorted(by_exp.items(), key=lambda x: (x[0] is None, x[0] or 0)):
        folder = _dark_folder(plan.library, exp)
        g = Group(kind="darks", label=_set_label("Darks", exp, fl), night=_last_night(fl), frames=fl, folder=folder)
        _night_or_file_date(g)
        g.note = _mixed_note(fl)
        plan.groups.append(g)
    if bias:
        folder = os.path.join(plan.library, "Bias")
        g = Group(kind="bias", label=_set_label("Bias", None, bias), night=_last_night(bias), frames=bias,
                  folder=folder)
        _night_or_file_date(g)
        g.note = _mixed_note(bias)
        plan.groups.append(g)
    by_pc: dict = {}
    for f in precal:
        by_pc.setdefault(f.night, []).append(f)
    for night, fl in sorted(by_pc.items(), key=lambda x: x[0] or date.min):
        folder = os.path.join(plan.library, "Unsorted", night_name(night, plan.style) if night else "Undated",
                              "Pre-calibrated")
        why = fl[0].precal
        plan.groups.append(Group(kind="precal", label="Pre-calibrated frames", night=night, frames=fl, folder=folder,
                                 checks=[("already calibrated",
                                          f"Already calibrated ({why}), so not filed as raw frames: kept in "
                                          "Unsorted.")]))
    if lco:
        lco_ingest.group(plan, lco, ask_vsx, step, cancel)
        if cancel is not None and cancel.is_set():
            return
    _dark_checks(plan, step=step)
    if any(g.kind in ("darks", "bias") for g in plan.groups):
        _warm_levels(plan, step, cancel)


FLAT_SET_STEPS = 20                                   # flats within this many focuser steps (same exposure) are one set


@dataclass
class FlatSet:
    """One set of flats for a target row (John, 1 Dec 2026: each set its own row with its own tick-box)."""
    key: tuple
    frames: list
    focus: float | None
    exptime: float | None
    night: date | None
    span: tuple | None = None

    def label(self) -> str:
        # 1.4.0: '0.75 s' as everywhere else (ms below 0.1 s); a range in one unit, the shorter end's (Fable 140-16)
        ms = bool(self.span) and self.span[0] < 0.1

        def t(x):
            return f"{x * 1000.0:.1f} ms" if ms else _exp_words(x)
        bits = []
        if self.frames and self.frames[0].session:    # 1.4.2 (#15): LCO's dawn or dusk sky flats
            bits.append(self.frames[0].session)
        if self.focus is not None:
            bits.append(f"focus {round(self.focus):,}")
        if self.span and t(self.span[0]) != t(self.span[1]):
            bits.append(f"{t(self.span[0])} to {t(self.span[1])}")
        elif self.exptime is not None:
            bits.append(t(self.exptime))
        dark = all(f.kind == "darkflat" for f in self.frames)
        return ("Dark flats" if dark else "Flats") + (f" ({', '.join(bits)})" if bits else "")


FLAT_SET_EXP_JUMP = 3.0                               # 1.4.0 (#7): a set splits where its exposures jump this much


def _exposure_parts(fl: list) -> list[list]:
    """1.4.0 (#7, John's scan of 16 Dec 2026: 58.3 ms and 750 ms flats at one focus made one '225 flats' set): flats
    split where their sorted exposures jump by more than FLAT_SET_EXP_JUMP×. Sky flats whose exposure creeps up as the
    sky brightens stay one set; frames with no exposure go with the first part."""
    known = sorted((f for f in fl if f.exptime), key=lambda f: f.exptime)
    parts: list[list] = []
    for f in known:
        if parts and f.exptime <= parts[-1][-1].exptime * FLAT_SET_EXP_JUMP:
            parts[-1].append(f)
        else:
            parts.append([f])
    rest = [f for f in fl if not f.exptime]
    if not parts:
        return [rest] if rest else []
    parts[0].extend(rest)
    return parts


def flat_sets(flats: list) -> list[FlatSet]:
    """A row's flats split into sets: same night, focus within FLAT_SET_STEPS (sky flats whose exposure grows as
    the sky brightens stay one set; dark flats go with the flats of their focus), and (1.4.0) no exposure jump over
    FLAT_SET_EXP_JUMP×. Ordered by night, then focus, then exposure."""
    by: dict = {}
    for f in flats:
        by.setdefault((f.night, f.lco and (f.lco, f.session, f.filter)), []).append(f)
    out = []
    for (night, lco), fl in by.items():
        for fpart in _focus_sets(fl, FLAT_SET_STEPS):
            for part in ([fpart] if lco else _exposure_parts(fpart)):   # an LCO sky set is one set
                foc = [f.focus for f in part if f.focus is not None]
                fmed = _median(foc) if foc else None
                ex = [f.exptime for f in part if f.exptime is not None and f.kind == "flat"] or \
                    [f.exptime for f in part if f.exptime is not None]
                emed = _median(ex) if ex else None
                out.append(FlatSet(key=(night, round(fmed) if fmed is not None else None,
                                        round(emed, 4) if emed is not None else None) + ((lco,) if lco else ()),
                                   frames=part, focus=fmed,
                                   exptime=emed, night=night, span=(min(ex), max(ex)) if ex else None))
    out.sort(key=lambda s: (s.night or date.min, s.focus if s.focus is not None else -1e9, s.exptime or 0))
    return out


def _lights_focus(g: Group):
    foc = [f.focus for f in g.frames if f.focus is not None]
    return _median(foc) if foc else None


def _nearest_flats(targets: list) -> None:
    """John (1 Dec 2026): when more than one flat set suits a target, it gets the set NEAREST its lights' focus (two
    dawn sets 125 steps apart, one in focus and one defocused, both inside the window: each target its own). A set
    shared only when it is the nearest for each. A set no target finds nearest stays with the target it is nearest to,
    so no flat is ever dropped."""
    lost: dict = {}                                   # id(flat set's first frame) → (set, [(distance, target)])
    for g in targets:
        lf = _lights_focus(g)
        known = [st for st in flat_sets(g.flats) if st.focus is not None]   # every night's sets it was given (its
        drop = set()                                                         # own dawn set and a joined one too)
        if lf is not None and len(known) >= 2:
            best = min(abs(st.focus - lf) for st in known)
            for st in known:
                d = abs(st.focus - lf)
                if d > best + FLAT_SET_STEPS:
                    drop.update(id(f) for f in st.frames)
                    for f in st.frames:
                        lost.setdefault(id(f), (f, []))[1].append((d, g))
        if drop:
            g.flats = [f for f in g.flats if id(f) not in drop]
    held = {id(f) for g in targets for f in g.flats}
    for k, (f, cands) in lost.items():                # each flat on its own: none may end up in no row
        if k in held:
            continue                                  # another target took it as part of its nearest set
        _d, g = min(cands, key=lambda x: x[0])
        g.flats.append(f)
        held.add(k)


def _median(vals):
    v = sorted(vals)
    return v[len(v) // 2]


def _focus_sets(flats: list, tol: float = FLAT_FOCUS_STEPS) -> list[list]:
    """Flats split where their focus jumps by more than tol steps (flats with no FOCUSPOS: a set of their
    own)."""
    known = sorted((f for f in flats if f.focus is not None), key=lambda f: f.focus)
    sets: list[list] = []
    for f in known:
        if sets and f.focus - sets[-1][-1].focus <= tol:
            sets[-1].append(f)
        else:
            sets.append([f])
    none = [f for f in flats if f.focus is None]
    return sets + ([none] if none else [])


def _focus_note(plan: Plan, targets: list) -> None:
    """A plain note when one night's flats were shot at two or more focus settings and went to lights at each
    (from where they really went)."""
    by_night: dict = {}
    for g in targets:
        for f in g.flats:
            if f.focus is not None:
                by_night.setdefault(f.night, {})[id(f)] = f
    for night, d in sorted(by_night.items(), key=lambda x: x[0] or date.min):
        sets = _focus_sets(list(d.values()), plan.flat_focus)
        if len(sets) < 2:
            continue
        words = " and ".join(f"{nof(len(x), 'flat')} at focus {round(_median([f.focus for f in x])):,}" for x in sets)
        plan.notes.append(f"Flats of {night_name(night, plan.style) if night else 'an undated night'}: {words}; "
                          f"each set went with the lights within {plan.flat_focus:,.0f} steps of its focus.")


def _first_frame(folder: str) -> Frame | None:
    try:
        names = sorted(n for n in os.listdir(folder) if n.lower().endswith(FITS_EXT))
    except OSError:
        return None
    for n in names[:5]:
        p = os.path.join(folder, n)
        try:
            fr = frame_from_header(p, fitsinfo.read_header(p), 0)
        except (OSError, fitsinfo.BadFits):
            continue
        if fr is not None:
            return fr
    return None


def _dark_sets(plan: Plan, exclude: set | None = None) -> list:
    """Every dark set the lights could be calibrated with: [(exposure, "new" | "library", a frame describing it)],
    one entry per camera setup in a set (a set that mixes gains is judged by the frames that match, not its first).
    This ingest's new set of an exposure stands in for the library's (it replaces it), unless it is in exclude
    (kept out or failed: then the library's set is what there is)."""
    out, have = [], set()
    for g in plan.groups:
        if g.kind == "darks" and g.frames and g.frames[0].exptime is not None and id(g) not in (exclude or set()):
            e = round(g.frames[0].exptime, 3)
            seen = set()
            for f in g.frames:
                k = _setup(f)
                if k not in seen:
                    seen.add(k)
                    out.append((e, "new", f))
            have.add(e)
    base = os.path.join(plan.library, "Darks") if plan.library else ""
    try:
        names = sorted(os.listdir(base)) if base else []
    except OSError:
        names = []
    for n in names:
        e = _exp_of_folder(n)
        if e is None or round(e, 3) in have or not os.path.isdir(os.path.join(base, n)):
            continue
        fr = _first_frame(os.path.join(base, n))
        if fr is not None:
            out.append((round(e, 3), "library", fr))
    return out


def _bias_info(plan: Plan, exclude: set | None = None) -> list:
    """The bias frames the lights could use: [("new" | "library", a frame)], one per camera setup."""
    for g in plan.groups:
        if g.kind == "bias" and g.frames and id(g) not in (exclude or set()):
            out, seen = [], set()
            for f in g.frames:
                k = _setup(f)
                if k not in seen:
                    seen.add(k)
                    out.append(("new", f))
            return out
    fr = _first_frame(os.path.join(plan.library, "Bias")) if plan.library else None
    return [("library", fr)] if fr is not None else []


def _same_setup(a: Frame, b: Frame) -> list:
    """What differs between two frames' camera setups (gain, offset, binning)."""
    out = [w for w in ("gain", "offset", "binning")
           if getattr(a, w) is not None and getattr(b, w) is not None and getattr(a, w) != getattr(b, w)]
    if fitsinfo.other_camera(a.cam, b.cam):           # 1.4.2 (#13): never another camera's, whatever its settings
        out.append("camera")
    return out


def _cam_name(f: Frame) -> str:
    return (f.cam or {}).get("name") or "a camera its headers do not name"


def _num_words(v) -> str:
    return "?" if v is None else f"{v:g}"


# 1.4.1 (22 Dec 2026): two dark sets shot in daylight passed the dark check (exposure, gain and temperature matched):
# 60 s darks at 10,000 to 33,600 and 0.15 s darks at 521, over a bias of 501. A capped camera's own dark signal is far
# under these limits when it is cooled; a warm, uncooled one can really reach several counts a second, so there the
# limit is loose and the words leave both causes open.
LEAK_COUNTS = 10.0                                    # the darks this far over the bias (or two of the camera's counts),
LEAK_RATES = ((-5.0, 1.0), (10.0, 3.0))               # and over this many counts a second: (up to this °C, counts/s)
LEAK_RATE_WARM = 10.0                                 # ... warmer than that, or no temperature in the header
LEAK_OVER_OLD = 20.0                                  # over the library's own set of that exposure (or 3 camera counts)
LEAK_LOOK = 3                                         # frames looked at in each set (first, middle, last)


def _setup(f: Frame) -> tuple:
    return (f.gain, f.offset, f.binning, _cam_key(f))


def _cam_key(f: Frame):
    """1.4.2 (#13): the camera as part of a setup: its model, else color or mono, else nothing told."""
    c = f.cam or {}
    return c.get("model") or c.get("color")


def _level(plan: Plan, path: str, look: bool = True):
    """(level, step) of a dark or bias frame's picture (fitsinfo.picture_level), read once per plan; None if it can't be
    read. look False (the window's own thread): only what the scan has already read."""
    if path not in plan.levels and look:
        plan.levels[path] = fitsinfo.picture_level(path)
    return plan.levels.get(path)


def _levels(plan: Plan, frames: list, look: bool = True) -> list:
    """The (level, step) of up to LEAK_LOOK frames of a set, spread over it."""
    if not frames:
        return []
    idx = sorted({round(k * (len(frames) - 1) / max(1, LEAK_LOOK - 1)) for k in range(LEAK_LOOK)})
    return [v for v in (_level(plan, frames[i].path, look) for i in idx) if v is not None]


def _mid(values: list) -> float:
    return sorted(values)[len(values) // 2]


def light_in_darks(plan: Plan, frames: list, bias: list, old: Frame | None = None, look: bool = True) -> tuple[str, str]:
    """(what gives the light away, why it could not be told) for darks of one exposure and one camera setup; both '' for
    a set that looks dark. Compared with the bias of exactly that setup, with the library's own set of that exposure (old) at
    about the same temperature, and, with neither, frame against frame."""
    if not frames or frames[0].exptime is None:
        return "", ""
    first, exp = frames[0], float(frames[0].exptime)
    got = _levels(plan, frames, look)
    if not got:
        return "", "their level cannot be compared (.gz, floating-point or unreadable files)" if look else ""
    lo, hi, one = min(v for v, _s in got), max(v for v, _s in got), max(s for _v, s in got)
    temps = [f.temp for f in frames if f.temp is not None]
    temp = _mid(temps) if temps else None
    rate = next((r for t, r in LEAK_RATES if temp is not None and temp <= t), LEAK_RATE_WARM)
    limit = max(LEAK_COUNTS, 2.0 * one, rate * exp)
    warm = " (or it is a warm camera's own dark current)" if rate == LEAK_RATE_WARM else ""
    level = f"{hi:,.0f}" if hi - lo < 0.05 * max(hi, 1.0) else f"{lo:,.0f} to {hi:,.0f}"
    base = _levels(plan, [b for b in bias if _setup(b) == _setup(first)], look)
    zero = _mid([v for v, _s in base]) if base else None
    if zero is not None and hi - zero > limit:
        return f"they read {level}, the bias {zero:,.0f}{warm}", ""
    # (the old set only for a well cooled camera: a warm one's dark current moves more than this in 2 °C)
    was = _level(plan, old.path, look) if temp is not None and temp <= LEAK_RATES[0][0] and old is not None and _setup(old) == _setup(first) and old.exptime is not None \
        and abs(old.exptime - exp) < 1e-3 and old.temp is not None \
        and abs(old.temp - temp) <= DARK_TEMP_NOTE else None
    if was is not None and hi - was[0] > max(LEAK_OVER_OLD, 3.0 * one, 0.3 * exp):
        return f"they read {level}, the library's own {exp:g} s darks {was[0]:,.0f}", ""
    if zero is None and was is None:
        if hi - lo > 2.0 * limit:
            return f"their levels run from {lo:,.0f} to {hi:,.0f} within the set", ""
        return "", "there is no bias at their gain and offset to compare them with"
    return "", ""


def _bias_frames(plan: Plan, exclude: set | None = None) -> list:
    """The bias frames a dark can be compared with: this ingest's and, for a setup it has none of, the library's first."""
    out = [f for g in plan.groups if g.kind == "bias" and id(g) not in (exclude or set()) for f in g.frames]
    fr = _first_frame(os.path.join(plan.library, "Bias")) if plan.library else None
    if fr is not None and not any(_setup(f) == _setup(fr) for f in out):
        out.append(fr)
    return out


def _by_setup(frames: list) -> dict:
    out: dict = {}
    for f in frames:
        out.setdefault(_setup(f), []).append(f)
    return out


def _new_dark_levels(plan: Plan, exclude: set | None, bias: list, look: bool, step=None) -> dict:
    """1.4.1: the level check of the darks coming in, on their rows. Returns {(exposure, setup): what gives the light away}
    for the sets the targets would use."""
    leaks: dict = {}
    rows = [g for g in plan.groups if g.kind == "darks" and g.frames]
    for n, g in enumerate(rows, 1):
        if step is not None:
            step(f"Looking for light in the darks: set {n} of {len(rows)}")
        g.dark_checks, g.leak, g.old_leak = [], "", False
        old = _first_frame(g.folder)
        why = []
        for setup, frames in _by_setup(g.frames).items():
            leak, untold = light_in_darks(plan, frames, bias, old, look)
            if leak:
                g.leak = g.leak or leak
                if frames[0].exptime is not None and id(g) not in (exclude or set()):
                    leaks[(round(frames[0].exptime, 3), setup)] = leak
            elif untold:
                why.append(untold)
        if g.leak:
            g.old_leak = old is not None and bool(light_in_darks(plan, [old], bias, None, look)[0])
            g.dark_checks.append(("⚠ light in the darks", f"⚠ Light got into these darks: {g.leak}. Do not calibrate with "
                                  "them: untick the row, cover the telescope, and shoot them again in the dark."))
        elif why:
            g.dark_checks.append(("level not checked", f"Not checked for light in them: {why[0]}."))
    return leaks


def _warm_levels(plan: Plan, step=None, cancel=None) -> None:
    """1.4.1: read the levels of the library's own bias and darks once, during the scan: the ticks in the table check the
    darks again on the window's own thread, which must not wait for a drive."""
    if step is not None:
        step("Looking for light in the darks: the library's sets")
    todo = [fr for _w, fr in [("library", _first_frame(os.path.join(plan.library, "Bias")))]
            + [(w, d) for _x, w, d in _dark_sets(plan, {id(g) for g in plan.groups}) if w == "library"] if fr is not None]
    for fr in todo:
        if cancel is not None and cancel.is_set():
            return
        _level(plan, fr.path)


def _dark_checks(plan: Plan, exclude: set | None = None, look: bool = True, step=None) -> None:
    """M2: can each target's lights be calibrated? SHOBS-P takes the bias off and scales a dark from another exposure
    (L − B − (D − B)·tL/tD), so darks at the lights' own exposure are not needed: a dark set at the same gain, offset
    and binning plus a matching bias set is enough. A ⚠ only when nothing can calibrate them right; a temperature
    some degrees off is a plain note; a match is a quiet ✔ (table only). 1.4.1: darks with light in them are a ⚠ too.
    look False: no picture is read (the window's own thread; the scan has read them)."""
    sets = None
    bias = None
    levels = _bias_frames(plan, exclude) if any(g.kind in ("darks", "target") for g in plan.groups) else []
    leaks = _new_dark_levels(plan, exclude, levels, look, step)
    for g in plan.groups:
        if g.kind != "target":
            continue
        g.dark_checks = []
        lights = [f for f in g.frames if f.kind == "light"]
        if g.lco:                                     # 1.4.2 (#15): an LCO run: only its own telescope's
            g.dark_checks = lco_ingest.checks(g)
            continue
        if any(f.mobs for f in lights):               # a MicroObservatory night: only its own darks can calibrate it
            own = [f for f in g.frames if f.kind == "dark"]
            exps = sorted({round(f.exptime, 3) for f in lights if f.exptime is not None})
            e = " and ".join(f"{x:g} s" for x in exps) or "its"
            if own:
                g.dark_checks.append(("✔ its own darks", f"✔ The {e} lights calibrate with the "
                                      f"{nof(len(own), 'MicroObservatory dark')} delivered with them."))
            else:
                g.dark_checks.append(("⚠ no MOBS darks", f"⚠ No MicroObservatory darks came with the {e} lights, "
                                      "and your own darks are from another camera. Ask for the night's darks "
                                      "before reducing it."))
            continue
        combos = {}
        for f in lights:
            if f.exptime is not None:
                combos.setdefault((round(f.exptime, 3), f.gain, f.offset, f.binning), f)
        if lights and not combos:
            g.dark_checks.append(("darks not checked", "Its lights have no exposure time in the header (EXPTIME), so "
                                                        "the darks could not be checked."))
        for (exp, gain, offset, binning), lf in sorted(combos.items(), key=lambda x: x[0][0]):
            if sets is None:
                sets, bias = _dark_sets(plan, exclude), _bias_info(plan, exclude)
            e = f"{exp:g} s"
            fits_ = [(x, w, d) for x, w, d in sets if not _same_setup(lf, d)]
            exact = next(((x, w, d) for x, w, d in fits_ if abs(x - exp) < 1e-6), None)
            bias_ok = any(not _same_setup(lf, bfr) for _w, bfr in bias)
            if exact:
                x, where, d = exact
                used, short = f"{'the new' if where == 'new' else 'the library'} {e} darks", f"✔ {e} darks"
            elif fits_ and bias_ok:
                longer = [t for t in fits_ if t[0] >= exp]
                x, where, d = min(longer or fits_, key=lambda t: abs(t[0] - exp))
                used = f"{'the new' if where == 'new' else 'the library'} {x:g} s darks scaled, with the bias"
                short = f"✔ bias + {x:g} s darks"
            else:
                why = []
                if fits_ and not bias_ok and any(_same_setup(lf, b) == ["camera"] for _w, b in bias):
                    theirs = next(_cam_name(b) for _w, b in bias if _same_setup(lf, b) == ["camera"])
                    why.append(f"no {e} darks, and the bias at these settings is from another camera ({theirs}); these "
                               f"lights are from {_cam_name(lf)}")
                elif not sets:
                    why.append("there are no darks in the library or in this source")
                elif not fits_ and any(_same_setup(lf, d) == ["camera"] for _x, _w, d in sets):
                    theirs = " and ".join(sorted({_cam_name(d) for _x, _w, d in sets if _same_setup(lf, d) == ["camera"]}))
                    why.append(f"the darks at these settings are from another camera ({theirs}); these lights are from "
                               f"{_cam_name(lf)}")
                elif not fits_:
                    have = sorted({f"gain {_num_words(d.gain)}, offset {_num_words(d.offset)}" for _x, _w, d in sets})
                    why.append(f"no darks at gain {_num_words(gain)}, offset {_num_words(offset)}, binning {binning} "
                               f"(the darks there are {'; '.join(have)})")
                else:
                    why.append(f"no {e} darks, and no bias at gain {_num_words(gain)}, offset {_num_words(offset)} "
                               "to scale another exposure's")
                g.dark_checks.append(("⚠ no darks to calibrate", f"⚠ Nothing to calibrate the {e} lights right: "
                                 f"{why[0]}. Shoot or ingest a matching set before reducing this night."))
                continue
            leak = leaks.get((x, _setup(d)), "") if where == "new" else light_in_darks(plan, [d], levels, None, look)[0]
            if leak:
                g.dark_checks.append(("⚠ light in the darks", f"⚠ The {e} lights would be calibrated with {used}, and light "
                                      f"got into those darks: {leak}. Shoot them again in the dark before reducing this "
                                      "night."))
                continue
            untold = ("" if fitsinfo.other_camera(lf.cam, d.cam) is False else   # 1.4.2 (#13): said quietly, no ⚠
                      " Their headers do not say whether both are from one camera.")
            if lf.temp is not None and d.temp is not None and abs(lf.temp - d.temp) > DARK_TEMP_NOTE:
                g.dark_checks.append((f"darks {abs(lf.temp - d.temp):.0f} °C off",
                                 f"The {e} lights are at {lf.temp:g} °C; {used} are at {d.temp:g} °C.{untold}"))
            else:
                g.dark_checks.append((short, f"✔ The {e} lights calibrate with {used}.{untold}"))


def _angle_close(a: float, b: float, tol: float = 2.0) -> bool:
    d = abs((a - b) % 180.0)
    return min(d, 180.0 - d) <= tol


def _night_or_file_date(g: Group) -> None:
    """John (1 Dec 2026): a dark or bias row shows the night it was shot (DATE-OBS, the newest night of the set); a
    set with no DATE-OBS at all shows its files' date instead, marked as such."""
    if g.night is not None:
        return
    ts = []
    for f in g.frames:
        try:
            ts.append(os.path.getmtime(f.path))
        except OSError:
            pass
    if ts:
        g.night = night_of(datetime.fromtimestamp(max(ts), timezone.utc), None)
        g.night_from_file = g.night is not None


def _last_night(frames):
    ns = [f.night for f in frames if f.night]
    return max(ns) if ns else None


def _set_label(what: str, exp, frames) -> str:
    bits = []
    if exp is not None:
        bits.append(f"{exp:g} s")
    gains = {f.gain for f in frames if f.gain is not None}
    temps = {f.temp for f in frames if f.temp is not None}
    if len(gains) == 1:
        bits.append(f"gain {next(iter(gains)):g}")
    if len(temps) == 1:
        bits.append(f"{next(iter(temps)):g} °C")
    return what + (f" ({', '.join(bits)})" if bits else "")


def _mixed_note(frames) -> str:
    gains = {f.gain for f in frames if f.gain is not None}
    temps = {f.temp for f in frames if f.temp is not None}
    bins = {f.binning for f in frames}
    cams = {}                                         # 1.4.2 (#13)
    for f in frames:
        if (f.cam or {}).get("model"):
            cams.setdefault(f.cam["model"], f.cam["name"])
    if len(cams) > 1:
        return (f"⚠ This set mixes cameras ({' and '.join(cams[k] for k in sorted(cams))}): copy one camera's at a time, "
                "or the lights of one are calibrated with the other's.")
    mixed = [w for w, s in (("gains", gains), ("temperatures", temps), ("binnings", bins)) if len(s) > 1]
    return f"⚠ This set mixes {' and '.join(mixed)}." if mixed else ""


def _dark_folder(library: str, exp) -> str:
    base = os.path.join(library, "Darks")
    if exp is None:
        return os.path.join(base, "Unknown exposure")
    try:
        for n in sorted(os.listdir(base)):
            e = _exp_of_folder(n)
            if e is not None and abs(e - exp) < 1e-6 and os.path.isdir(os.path.join(base, n)):
                return os.path.join(base, n)          # "180 sec" or "120 Sec": the folder already there
    except OSError:
        pass
    return os.path.join(base, exposure_folder_name(exp))


def old_set(folder: str, g: "Group", step=None, cancel=None) -> list[str]:
    """What a new dark/bias set replaces in folder: every FITS file there that is not identical to the incoming frame
    of that name (a same-named file with other content belongs to the old set too), and the folders made from the
    old set (SHOBS-P masters, Debayered). When the incoming set is exactly what is there already, nothing is replaced
    (its masters stay). Names compare as the file system does (case on Windows) and as the frames will be named."""
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    by_name = {os.path.normcase(g.names.get(f.path) or safe_name(_library_name(f.path))): f for f in g.frames}
    old_fits, derived, same = [], [], 0
    pairs = [n for n in names if os.path.normcase(n) in by_name and n.lower().endswith(FITS_EXT)]
    k = 0
    for n in names:
        p = os.path.join(folder, n)
        if os.path.isfile(p) and n.lower().endswith(FITS_EXT):
            f = by_name.get(os.path.normcase(n))
            if f is not None:
                k += 1
                if step:
                    step(f"Comparing the {g.kind} with the library: {k} of {len(pairs)}")
            if f is not None and _identical(f.path, p, cancel):
                same += 1
            else:
                old_fits.append(p)
        elif os.path.isdir(p) and n in DERIVED_DIRS:
            derived.append(p)
    if not old_fits and same == len(by_name) and same:
        return []                                     # the same set again: nothing to replace
    if not old_fits and not derived:
        return []
    return old_fits + derived


def _identical(a: str, b: str, cancel=None) -> bool:
    """a (a source frame, maybe a .FITS.gz) holds exactly the bytes of b (a library file, always unpacked)."""
    try:
        if os.path.samefile(a, b):
            return False                              # one file, not two copies
        if fitsinfo.is_gz(a) and not fitsinfo.is_gz(b):
            want, n = _gz_sha256(a, cancel)           # compared unpacked, as the copy is stored
            return os.path.getsize(b) == n and sha256_file(b, cancel) == want
        return os.path.getsize(a) == os.path.getsize(b) and sha256_file(a, cancel) == sha256_file(b, cancel)
    except (OSError, EOFError, zlib.error):
        return False


def old_count(g: Group) -> int:
    """How many frames the library's set in g's folder has now: every FITS file there, the ones identical to new
    frames too (a card holding 30 of the library's 50 darks is a smaller set). Derived folders not counted."""
    try:
        return sum(1 for n in os.listdir(g.folder) if n.lower().endswith(FITS_EXT)
                   and os.path.isfile(os.path.join(g.folder, n)))
    except OSError:
        return sum(1 for p in g.old_set if p.lower().endswith(FITS_EXT))


def _setup_of(frames) -> dict:
    """The camera setup most of these frames were shot at: gain, offset, binning and set-point temperature (None where
    no frame says)."""
    out = {}
    for key in ("gain", "offset", "binning", "temp"):
        vals = [getattr(f, key) for f in frames if getattr(f, key) is not None]
        if key == "temp":
            vals = [round(v) for v in vals]
        out[key] = max(set(vals), key=vals.count) if vals else None
    return out


def setup_words(su: dict) -> str:
    parts = []
    if su.get("gain") is not None:
        parts.append(f"gain {su['gain']:g}")
    if su.get("offset") is not None:
        parts.append(f"offset {su['offset']:g}")
    if su.get("binning") not in (None, 1):
        parts.append(f"bin {su['binning']}")
    if su.get("temp") is not None:
        parts.append(f"{su['temp']:g} °C")
    if su.get("camera_name"):
        parts.insert(0, su["camera_name"])
    if su.get("size"):
        parts.append(f"{su['size'][0]}×{su['size'][1]}")
    return ", ".join(parts) or "an unknown setup"


def setup_change(g: Group) -> str:
    """1.1.0 (Fable review DATA-2): '' when the new set was shot at the library set's gain, offset, binning and (within
    DARK_TEMP_NOTE) temperature; else what differs, in words, for each set. A set at another setup serves other lights, so replacing
    it is always asked (an observer with two gains or a summer and a winter set-point keeps both on purpose)."""
    olds = []
    for p in [p for p in g.old_set if p.lower().endswith(FITS_EXT) and os.path.isfile(p)][:8]:
        try:
            f = frame_from_header(p, fitsinfo.read_header(p), 0)
        except Exception:                                 # a damaged old frame: judged from the others
            continue
        if f is not None:
            olds.append(f)
    if not olds or not g.frames:
        return ""
    new, old = _setup_of(g.frames), _setup_of(olds)
    new.update(_camera_of([f.path for f in g.frames]))     # Fable review R1-5: another camera or frame size too
    old.update(_camera_of([f.path for f in olds]))
    keys = [k for k in ("gain", "offset", "binning", "size")
            if new[k] is not None and old[k] is not None and new[k] != old[k]]
    other = fitsinfo.other_camera(new["camera"], old["camera"])   # 1.4.2 (#13): one camera under two programs' names
    if other or (other is None and new["camera_name"] and old["camera_name"]   # is one camera; can't be told: asked,
                 and new["camera_name"].lower() != old["camera_name"].lower()):   # as before
        keys.insert(0, "camera")
    if new["temp"] is not None and old["temp"] is not None and abs(new["temp"] - old["temp"]) > DARK_TEMP_NOTE:
        keys.append("temp")
    if not keys:
        return ""
    # 1.1.0 reshoot nit: only what differs is named ("gain 100 in the new set; gain 0 in the library's"), as the
    # manual shows; the rest of the setup is the same and only buried the difference
    if "camera" in keys or "size" in keys:             # another camera or frame size: name the cameras too
        keys.append("camera_name")
    def pick(su: dict) -> dict:
        out = {k: (su.get(k) if k in keys else None) for k in ("gain", "offset", "temp", "camera_name", "size")}
        # Fable RS-1: when the binning differs, both sides say it (bin 1 too; setup_words skips a plain 1)
        out["binning"] = f"{su['binning']}" if "binning" in keys else 1
        return out
    return f"{setup_words(pick(new))} in the new set; {setup_words(pick(old))} in the library's"


def _camera_of(paths: list) -> dict:
    """The camera (INSTRUME) and frame size (NAXIS1 x NAXIS2) most of these frames (up to 8 read) say."""
    cams, sizes, ids = [], [], {}
    for p in paths[:8]:
        try:
            h = fitsinfo.read_header(p)
        except Exception:
            continue
        c = str(h.get("INSTRUME") or "").strip()
        if c:
            cams.append(c)
            ids.setdefault(c, fitsinfo.camera_id(h))
        try:
            sizes.append((int(h["NAXIS1"]), int(h["NAXIS2"])))
        except (KeyError, TypeError, ValueError):
            pass
    pick = (lambda v: max(set(v), key=v.count) if v else None)
    cam = pick(cams)
    return {"camera": ids.get(cam), "camera_name": cam, "size": pick(sizes)}


def replaces_quietly(g: Group) -> bool:
    """John (1 Dec 2026): a new dark/bias set replaces the library's set without asking only when it has at least as
    many frames as the old one (one stray dark never replaces a 50-frame set unasked). 1.1.0 (DATA-2): and only when
    it was shot at the same setup (gain, offset, binning, temperature)."""
    return len(g.frames) >= old_frames(g) and not g.setup_change and not g.leak   # 1.4.1: nor a set with light in it


def old_frames(g: Group) -> int:
    """Fable RS-3: the library set's frame count as the scan saw it (the table's State, the question and the quiet
    replacement all go by it; a library changed since the scan stops the copy anyway, DATA-1)."""
    return g.old_frames if g.old_frames else old_count(g)


def describe_old_set(paths: list[str], sitelong: float | None = None) -> str:
    """'51 darks from 6 Oct 2026, with SHOBS-P masters' for the replacement question."""
    fits = [p for p in paths if os.path.isfile(p)]
    dirs = [os.path.basename(p) for p in paths if os.path.isdir(p)]
    when = ""
    d = None
    if fits:                                          # the night the set was shot (its frames' DATE-OBS, as the
        order = sorted(fits)                          # table's Night column says), else the files' date; a
        mid = len(order) // 2                         # damaged frame is passed over (the next one is tried)
        order = order[mid:] + order[:mid][::-1]
        for p in order[:20]:
            try:
                h = fitsinfo.read_header(p)
                t, _date_only = fitsinfo.date_obs_info(h)
                if t is not None:
                    lon = fitsinfo.longitude(h, p)
                    d = night_of(t, lon if lon is not None else sitelong)   # the site, as the Night column
                    break
            except Exception:                         # BadFits, OSError, a header that won't parse: try the next
                continue
        if d is None:
            try:
                ts = sorted(os.path.getmtime(p) for p in fits)
                d = datetime.fromtimestamp(ts[len(ts) // 2]).date()
            except (OSError, ValueError, OverflowError):
                d = None
    if d is not None:
        when = f" shot {d.day} {MON[d.month - 1]} {d.year}"
    if not fits and not dirs:
        return "the old set (already gone)"
    s = nof(len(fits), "frame") + when if fits else "no frames"
    if dirs:
        s += ", with " + " and ".join(dirs)
    return s


def _name_files(plan: Plan) -> None:
    """Each frame's file name in its folder: its own name made Windows-safe; two different frames that would get the
    same name in one folder (two capture runs both numbering from 0001) keep both, the second as "name (2).fit"."""
    renamed = 0
    per_folder: dict = {}                             # Fable D120R8-4: names are used per folder, not per row
    for g in plan.groups:
        used, given = per_folder.setdefault(folder_key(g), ({}, {}))
        for f in g.frames + g.flats:
            sub = _sub(g, f)
            if (sub, f.path) in given:                # the same frame reached by two rows of one folder: one name
                g.names[f.path] = given[(sub, f.path)]
                continue
            name = safe_name(_frame_name(f))
            key = (sub, name.lower())
            taken = (key in used and used[key] != f.path) or _taken_by_another(g, f, sub, name)
            mine = _own_numbered_copy(g, f, sub, name, taken)   # Fable D120R9-1, R10-1: its copy is "name (k)"
            if mine and (sub, mine.lower()) not in used:
                name = mine
                key = (sub, name.lower())
            elif taken:
                stem, ext = _split_ext(name)
                k = 2
                while ((sub, f"{stem} ({k}){ext}".lower()) in used
                       or _taken_by_another(g, f, sub, f"{stem} ({k}){ext}")):
                    k += 1
                name = f"{stem} ({k}){ext}"
                key = (sub, name.lower())
                renamed += 1
            used[key] = f.path
            given[(sub, f.path)] = name
            g.names[f.path] = name
    if renamed:
        plan.notes.append(f"{nof(renamed, 'frame')} {'shares' if renamed == 1 else 'share'} a file name with another "
                          "frame going to the same folder, or with a different file already there: both are kept, "
                          "the new one as \"name (2).fit\".")


def _own_numbered_copy(g: Group, f: Frame, sub: str, name: str, taken: bool = False) -> str:
    """Fable D120R9-1: this same exposure is already in the folder as "name (k).fit" (an earlier ingest named it apart
    from a frame that was then left on the source): keep that name. Looked for also when the plain name is taken by
    another frame (Fable D120R10-1: three sets of one name, the middle one gone, the third is already "(3)")."""
    if g.kind in ("darks", "bias") or not g.folder:
        return ""
    stem, ext = _split_ext(name)
    if not taken and os.path.isfile(os.path.join(g.folder, sub, name)):
        return ""
    for k in range(2, 10):
        there = os.path.join(g.folder, sub, f"{stem} ({k}){ext}")
        if os.path.isfile(there) and _same_frame(there, f.path):
            return f"{stem} ({k}){ext}"
    return ""


def _taken_by_another(g: Group, f: Frame, sub: str, name: str) -> bool:
    """1.1.0 (Fable review DATA-8): the night folder already holds a different file under this name (a second capture
    program numbering from 0001 again, the night coming in from two sources). Dark and bias sets are not renamed:
    their folder is compared as a whole set (old_set). The copy of this same frame (an earlier ingest) is not
    'another': it is found again as already there."""
    if g.kind in ("darks", "bias") or not g.folder:
        return False
    there = os.path.join(g.folder, sub, name)
    try:
        if not os.path.isfile(there):
            return False
        if os.path.samefile(f.path, there):
            return False
        # Another exposure only when both say when they were taken and the times differ (Fable review R1-1: a library
        # copy whose header was touched after ingest, by a plate solver say, is the same exposure: it must not be
        # filed a second time as "name (2)"). Can't tell: keep the name; the copy then refuses to overwrite a
        # different file (✖, nothing added), as before 1.1.0.
        a, b = _exposure_time(f.path), _exposure_time(there)
        return a is not None and b is not None and a != b
    except Exception:
        return False


def _exposure_time(p: str):
    """When a frame was taken, to the second (DATE-OBS, else DATE-OBS + TIME-OBS), or None."""
    h = fitsinfo.read_header(p)
    t, date_only = fitsinfo.date_obs_info(h)
    if t is None or date_only:
        return None
    return t.replace(microsecond=0)


def group_site(g: Group, plan: Plan | None = None) -> float | None:
    """The site longitude a dark/bias group's frames were dated with (their own, or the source's lights')."""
    for f in g.frames:
        if f.sitelong is not None:
            return f.sitelong
    return plan.site if plan is not None else None


def _drop_same_exposures(plan: Plan, frames: list, step=None, cancel=None) -> list:
    """X.FITS beside X.FITS.gz (a delivery partly unpacked already) is one exposure: only one copy goes in, the
    unpacked one, with a note. Same-named frames with other content are all kept (named apart later)."""
    by: dict = {}
    for f in frames:
        by.setdefault((os.path.normcase(os.path.dirname(f.path)), _library_name(f.path).lower()), []).append(f)
    gone: list = []
    pairs = [fl for fl in by.values() if len(fl) > 1]
    for i, fl in enumerate(pairs):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if step and (i % 10 == 0 or i == len(pairs) - 1):
            step(f"Comparing same-named frames: {i + 1} of {len(pairs)}")
        fl = sorted(fl, key=lambda f: fitsinfo.is_gz(f.path))      # the unpacked one first
        keep: list = []
        for f in fl:
            if any(_same_bytes(k.path, f.path) for k in keep):
                gone.append(f.path)
            else:
                keep.append(f)
    if not gone:
        return frames
    more = f" and {len(gone) - 3} more" if len(gone) > 3 else ""
    plan.notes.append(f"{nof(len(gone), 'frame')} {'is' if len(gone) == 1 else 'are'} the same exposure as another "
                      f"file of the same name beside {'it' if len(gone) == 1 else 'them'} (e.g. X.FITS and X.FITS.gz), "
                      f"so only one copy goes in: {', '.join(os.path.basename(p) for p in gone[:3])}{more}.")
    out = set(gone)
    return [f for f in frames if f.path not in out]


def _same_bytes(a: str, b: str) -> bool:
    """a and b hold the same frame once unpacked (a .FITS.gz is compared by its unpacked bytes)."""
    def digest(p):
        return _gz_sha256(p)[0] if fitsinfo.is_gz(p) else sha256_file(p)
    try:
        return digest(a) == digest(b)
    except (OSError, EOFError, zlib.error):
        return False


SUBFOLDER = {"light": "Lights", "flat": "Flats", "darkflat": "Flats"}


def _sub(g: "Group", f: Frame) -> str:
    """The subfolder of g's folder f goes to: Lights / Flats, and a MOBS night's own darks to its Darks folder (a
    MicroObservatory camera's darks never go to the library's Darks, which hold your own camera's)."""
    if g.kind == "precal":
        return ""
    if g.lco and f.kind != "light":                   # 1.4.2 (#15): an LCO run keeps its own calibration
        return (lco_ingest.REDUCED_DIR if f.kind == "lco" else lco_ingest.DUSK_DIR if f.path in g.spare else
                {"bias": "Bias", "dark": "Darks"}.get(f.kind, "Flats"))
    if g.kind == "target" and f.kind == "dark":
        return "Darks"
    return SUBFOLDER.get(f.kind, "")


def _frame_name(f: Frame) -> str:
    """A frame's file name in the library: _library_name, and a light the camera saved as a flat (1.4.0, #7, John 16 Dec
    2026) named Light_… instead of Flat_…, so it reads as what it is."""
    name = _library_name(f.path)
    if f.as_light and name[:5].lower() == "flat_":
        name = "Light_" + name[5:]
    return name


def _library_name(path: str) -> str:
    """A frame's file name in the library: a .FITS.gz is stored unpacked (WASP-43…FITS), as SHOBS-P reads it."""
    name = os.path.basename(path)
    return name[:-3] if fitsinfo.is_gz(name) else name


# ---- copying and verifying ------------------------------------------------------------------------------------------
class Cancelled(Exception):
    pass


class Timer:
    """1.2.0 (SHOBS-DATA #5, 'measure first'): seconds and bytes per part of the work, for one line in data.log after
    each copy, so every real night measures its own drives (the source, the library). Thread-safe (1.2.0–1.4.0's
    delete read the copy and the original side by side; 1.4.1 #8 reads nothing at deleting, so only the copy uses it)."""

    def __init__(self):
        self.parts: dict[str, list] = {}
        self._lock = threading.Lock()

    def add(self, part: str, seconds: float, nbytes: int = 0) -> None:
        with self._lock:
            got = self.parts.setdefault(part, [0.0, 0])
            got[0] += seconds
            got[1] += nbytes

    def words(self) -> str:
        out = []
        for part, (secs, nbytes) in self.parts.items():
            mb = nbytes / 1e6
            out.append(f"{part} {secs:.1f} s" + (f", {mb:,.0f} MB, {mb / secs:,.0f} MB/s" if nbytes and secs > 0
                                                  else ""))
        return "; ".join(out)


def sha256_file(path: str, cancel=None, timer: "Timer | None" = None, part: str = "") -> str:
    h = hashlib.sha256()
    t0, n = time.perf_counter(), 0
    with open(path, "rb") as fh:
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            b = fh.read(CHUNK)
            if not b:
                break
            n += len(b)
            h.update(b)
    if timer is not None:
        timer.add(part, time.perf_counter() - t0, n)
    return h.hexdigest()


def verify_fits(data: bytes) -> str:
    """'' when data is a whole FITS frame (header to END, all its pixel data, decodes), else why not. Astropy's
    warnings (a non-ASCII header byte, no final padding) are not failures: the copy is already proven identical to
    the original byte for byte, and the pixel data is all there."""
    try:
        head, hlen = fitsinfo.parse_header_bytes(data)
        need = fitsinfo.data_bytes(head)
    except fitsinfo.BadFits as exc:
        return str(exc)
    if not need:
        return _verify_extensions(data)
    if len(data) - hlen < need:
        return f"pixel data cut short ({len(data) - hlen:,} of {need:,} bytes)"
    if need:
        try:
            import warnings
            from astropy.io import fits
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with fits.open(io.BytesIO(data), memmap=False) as hdul:
                    arr = hdul[0].data
                    if arr is None or arr.size * abs(int(head.get("BITPIX"))) // 8 != need:
                        return "pixel data does not decode to the header's size"
        except Exception as exc:
            return f"pixel data does not decode ({type(exc).__name__}: {exc})"
    return ""


def _verify_extensions(data: bytes) -> str:
    """1.4.2 (#15): '' when a file whose image is not in its first HDU (an fpacked LCO frame) is whole: every HDU there
    to its last byte, and every image decoding to the size its header gives. A file with no image at all is as good as
    it was before 1.4.2: nothing to decode."""
    try:
        for i, (_h, _start, end) in enumerate(fitsinfo.walk_hdus(io.BytesIO(data))):
            if end - len(data) >= fitsinfo.BLOCK:
                return f"cut short in part {i + 1} of the file ({len(data):,} of {end:,} bytes)"
    except (fitsinfo.BadFits, ValueError, TypeError, KeyError) as exc:
        return f"part of the file can't be read ({exc})"
    try:
        import warnings
        from astropy.io import fits
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with fits.open(io.BytesIO(data), memmap=False) as hdul:
                for x in hdul:
                    if not isinstance(x, (fits.ImageHDU, fits.CompImageHDU)):
                        continue
                    shape = tuple(int(x.header.get(f"NAXIS{k}", 0)) for k in range(int(x.header.get("NAXIS", 0)), 0, -1))
                    if shape and (x.data is None or x.data.shape != shape):
                        return "pixel data does not decode to the header's size"
    except Exception as exc:
        return f"pixel data does not decode ({type(exc).__name__}: {exc})"
    return ""


def fixed_bytes(src: str, new_obj: str, old_obj: str, cancel=None, typ: tuple | None = None) -> tuple[bytes, str]:
    """M2: the library copy of src with OBJECT fixed (fitsinfo.set_object) and the original's SHA-256. The pixel data
    must come through byte for byte: proven here, so a fixed copy is as safe as a plain one.
    typ (1.4.0, #7) = (new IMAGETYP, IMAGETYP as shot, OBJECT to add or ""): a light the camera saved as a flat
    (fitsinfo.set_type); new_obj and old_obj are then not used."""
    if typ:
        return _type_fixed_bytes(src, typ, cancel)
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    with fitsinfo.open_frame(src) as fh:
        data = fh.read()
    if not fitsinfo.is_gz(src) and os.path.getsize(src) != len(data):
        raise OSError("the original changed while it was read")
    why = verify_fits(data)
    if why:
        raise OSError(f"the original: {why}")
    _h, hlen = fitsinfo.parse_header_bytes(data)
    out = fitsinfo.set_object(data, new_obj, old_obj)
    _h2, hlen2 = fitsinfo.parse_header_bytes(out)
    if out[hlen2:] != data[hlen:]:
        raise OSError("fixing OBJECT would change the pixel data (not done)")
    # the header too: every card but OBJECT (and a long OBJECT's CONTINUE cards) and the new ORIGOBJ is unchanged
    def rest(cards):
        keep, skip = [], False
        for c in cards:
            k = c[:8].strip().upper()
            if k == "OBJECT":
                skip = True
                continue
            if skip and k == "CONTINUE":
                continue
            skip = False
            if k != "ORIGOBJ":
                keep.append(c)
        return keep
    before, after = fitsinfo.header_cards(data), fitsinfo.header_cards(out)
    if rest(after) != rest(before):
        raise OSError("fixing OBJECT would change other header cards (not done)")
    orig_b = [c for c in before if c[:8].strip().upper() == "ORIGOBJ"]
    orig_a = [c for c in after if c[:8].strip().upper() == "ORIGOBJ"]
    if (orig_b and orig_a != orig_b) or (not orig_b and len(orig_a) != 1):
        raise OSError("the ORIGOBJ card did not come out right (not done)")
    if not orig_b and fitsinfo.parse_header_bytes(out)[0].get("ORIGOBJ") != old_obj:
        raise OSError("ORIGOBJ does not hold the old name whole (not done)")
    want_obj = fitsinfo._value(fitsinfo._card("OBJECT", new_obj).decode("ascii")[10:])
    if fitsinfo.parse_header_bytes(out)[0].get("OBJECT") != want_obj:
        raise OSError("the fixed OBJECT did not read back (not done)")
    return out, hashlib.sha256(data).hexdigest()


def _type_fixed_bytes(src: str, typ: tuple, cancel=None) -> tuple[bytes, str]:
    """1.4.0 (#7): the library copy of src with IMAGETYP set (the type as shot kept as ORIGTYPE, OBJECT added when the
    header had none), proven as fixed_bytes proves a name fix: the pixel data byte for byte, every other card
    unchanged, and the new cards reading back."""
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    new_type, old_type, obj = typ
    with fitsinfo.open_frame(src) as fh:
        data = fh.read()
    if not fitsinfo.is_gz(src) and os.path.getsize(src) != len(data):
        raise OSError("the original changed while it was read")
    why = verify_fits(data)
    if why:
        raise OSError(f"the original: {why}")
    h0, hlen = fitsinfo.parse_header_bytes(data)
    out = fitsinfo.set_type(data, new_type, old_type, obj)
    h1, hlen2 = fitsinfo.parse_header_bytes(out)
    if out[hlen2:] != data[hlen:]:
        raise OSError("setting IMAGETYP would change the pixel data (not done)")
    touched = {"IMAGETYP", "ORIGTYPE"} | ({"OBJECT"} if obj and not str(h0.get("OBJECT") or "").strip() else set())

    def rest(cards):
        return [c for c in cards if c[:8].strip().upper() not in touched]
    if rest(fitsinfo.header_cards(out)) != rest(fitsinfo.header_cards(data)):
        raise OSError("setting IMAGETYP would change other header cards (not done)")
    want_type = fitsinfo._value(fitsinfo._card("IMAGETYP", new_type).decode("ascii")[10:])
    if h1.get("IMAGETYP") != want_type or fitsinfo.frame_kind(h1, "") != "light":
        raise OSError("the new IMAGETYP did not read back (not done)")
    if "ORIGTYPE" in h0:
        if h1.get("ORIGTYPE") != h0.get("ORIGTYPE"):
            raise OSError("the ORIGTYPE card did not come out right (not done)")
    elif h1.get("ORIGTYPE") != fitsinfo._value(fitsinfo._card("ORIGTYPE", old_type).decode("ascii")[10:]):
        raise OSError("ORIGTYPE does not hold the type as shot (not done)")
    if "OBJECT" in touched and h1.get("OBJECT") != fitsinfo._value(fitsinfo._card("OBJECT", obj).decode("ascii")[10:]):
        raise OSError("the new OBJECT did not read back (not done)")
    return out, hashlib.sha256(data).hexdigest()


def copy_verified(src: str, dst: str, cancel=None, fix: tuple | None = None,
                  proof: dict | None = None, timer: "Timer | None" = None) -> tuple[str, str]:
    """Copy src to dst and prove the copy. Returns (state, why): state is 'copied', 'already' (an identical file was
    already there) or 'failed' (why says what; nothing is left at dst then, and an existing different file is never
    overwritten). The source and the destination being one file is a failure, never 'already'.
    fix = (new OBJECT, OBJECT as shot): M2's name fix, written into the copy only; the copy is then proven against
    the fixed bytes (its pixel data proven identical to the original's). 1.4.0 (#7): ("", "", (IMAGETYP, IMAGETYP as
    shot, OBJECT to add)) sets the frame type instead (a light the camera saved as a flat).
    proof (1.1.0, Fable review DATA-5): filled with "copy", the SHA-256 the library copy must have, and "orig", the
    SHA-256 of the original as original_sum() reads it. 1.4.1 (#8): delete_originals no longer reads either again,
    so nothing outside the tests uses proof now."""
    proof = proof if proof is not None else {}
    if fix:
        return _copy_fixed(src, dst, fix, cancel, proof)
    if fitsinfo.is_gz(src):
        return _copy_unpacked(src, dst, cancel, proof)
    part = dst + ".part"
    try:
        if os.path.exists(dst):
            if os.path.samefile(src, dst):
                return "failed", "the source and the library are the same file"
            if os.path.getsize(dst) == os.path.getsize(src):
                have = sha256_file(dst, cancel)
                if have == sha256_file(src, cancel):
                    proof.update(copy=have, orig=have)
                    return "already", ""
            return "failed", "a different file with this name is already there (left as it is)"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        h = hashlib.sha256()
        t_read = t_write = 0.0
        nb = 0
        with open(src, "rb") as fi, open(part, "wb") as fo:
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                t0 = time.perf_counter()
                b = fi.read(CHUNK)
                t_read += time.perf_counter() - t0
                if not b:
                    break
                nb += len(b)
                h.update(b)
                t0 = time.perf_counter()
                fo.write(b)
                t_write += time.perf_counter() - t0
            t0 = time.perf_counter()
            fo.flush()
            os.fsync(fo.fileno())
            t_write += time.perf_counter() - t0
        if timer is not None:                         # 1.2.0 (#5): what the source and the library drive each take
            timer.add("source read", t_read, nb)
            timer.add("library write", t_write, nb)
        if os.path.getsize(part) != os.path.getsize(src):
            raise OSError("the copy's size differs from the original's")
        t0 = time.perf_counter()
        with open(part, "rb") as fh:
            back = fh.read()
        if timer is not None:
            timer.add("read back", time.perf_counter() - t0, len(back))
        if hashlib.sha256(back).hexdigest() != h.hexdigest():
            raise OSError("the copy read back differs from the original (checksum)")
        why = verify_fits(back)
        if why:
            raise OSError(why)
        if os.path.exists(dst):                       # appeared meanwhile: never overwrite
            raise OSError("a file with this name appeared in the library meanwhile (left as it is)")
        os.replace(part, dst)
        proof.update(copy=h.hexdigest(), orig=h.hexdigest())
        try:
            st = os.stat(src)
            os.utime(dst, (st.st_atime, st.st_mtime))
        except OSError:
            pass
        return "copied", ""
    except Cancelled:
        _rm(part)
        raise
    except Exception as exc:                          # any trouble with this one file: it failed, the run goes on
        _rm(part)
        return "failed", str(exc) or type(exc).__name__


def _gz_sha256(src: str, cancel=None) -> tuple[str, int]:
    """SHA-256 and length of a .gz file's unpacked bytes (gzip checks its own CRC-32 and length at the end)."""
    h = hashlib.sha256()
    n = 0
    with gzip.open(src, "rb") as fh:
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
            n += len(b)
    return h.hexdigest(), n


def _copy_unpacked(src: str, dst: str, cancel=None, proof: dict | None = None) -> tuple[str, str]:
    """A .FITS.gz (MicroObservatory) goes to the library unpacked, and the copy is proven against the original's
    unpacked bytes: gzip's own CRC-32 and length check on the way in, then the copy read back and compared by
    SHA-256 with a second, separate unpacking of the original, then decoded as FITS."""
    part = dst + ".part"
    try:
        if os.path.exists(dst):
            if os.path.samefile(src, dst):
                return "failed", "the source and the library are the same file"
            want, n = _gz_sha256(src, cancel)
            if os.path.getsize(dst) == n and sha256_file(dst, cancel) == want:
                if proof is not None:
                    proof.update(copy=want, orig=want)
                return "already", ""
            return "failed", "a different file with this name is already there (left as it is)"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        h = hashlib.sha256()
        with gzip.open(src, "rb") as fi, open(part, "wb") as fo:
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                b = fi.read(CHUNK)
                if not b:
                    break
                h.update(b)
                fo.write(b)
            fo.flush()
            os.fsync(fo.fileno())
        with open(part, "rb") as fh:
            back = fh.read()
        again, _n = _gz_sha256(src, cancel)
        if hashlib.sha256(back).hexdigest() != h.hexdigest() or again != h.hexdigest():
            raise OSError("the copy read back differs from the original unpacked (checksum)")
        why = verify_fits(back)
        if why:
            raise OSError(why)
        if os.path.exists(dst):
            raise OSError("a file with this name appeared in the library meanwhile (left as it is)")
        os.replace(part, dst)
        if proof is not None:
            proof.update(copy=h.hexdigest(), orig=h.hexdigest())
        try:
            st = os.stat(src)
            os.utime(dst, (st.st_atime, st.st_mtime))
        except OSError:
            pass
        return "copied", ""
    except Cancelled:
        _rm(part)
        raise
    except Exception as exc:                          # a damaged .gz (EOFError, BadGzipFile) fails this one file
        _rm(part)
        return "failed", str(exc) or type(exc).__name__


def _copy_fixed(src: str, dst: str, fix: tuple, cancel=None, proof: dict | None = None) -> tuple[str, str]:
    part = dst + ".part"
    try:
        if os.path.exists(dst) and os.path.samefile(src, dst):
            return "failed", "the source and the library are the same file"
        want, orig_sum = fixed_bytes(src, fix[0], fix[1], cancel, fix[2] if len(fix) > 2 else None)
        want_sum = hashlib.sha256(want).hexdigest()
        if os.path.exists(dst):
            if os.path.getsize(dst) == len(want) and sha256_file(dst, cancel) == want_sum:
                if proof is not None:
                    proof.update(copy=want_sum, orig=orig_sum)
                return "already", ""
            return "failed", "a different file with this name is already there (left as it is)"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(part, "wb") as fo:
            fo.write(want)
            fo.flush()
            os.fsync(fo.fileno())
        with open(part, "rb") as fh:
            back = fh.read()
        if hashlib.sha256(back).hexdigest() != want_sum:
            raise OSError("the copy read back differs from what was written (checksum)")
        why = verify_fits(back)
        if why:
            raise OSError(why)
        if os.path.exists(dst):
            raise OSError("a file with this name appeared in the library meanwhile (left as it is)")
        os.replace(part, dst)
        if proof is not None:
            proof.update(copy=want_sum, orig=orig_sum)
        try:
            st = os.stat(src)
            os.utime(dst, (st.st_atime, st.st_mtime))
        except OSError:
            pass
        return "copied", ""
    except Cancelled:
        _rm(part)
        raise
    except Exception as exc:
        _rm(part)
        return "failed", str(exc) or type(exc).__name__


MERGE_LOG = "ingest_log.txt"                         # a night folder's append-only log: joined, never a clash
MERGE_CLASH = "a file of this name is already in the whole name's folder"
MERGE_STOPPED = "not moved: stopped"
MERGE_OTHER_DRIVE = "the two folders are on different drives: move it by hand"
MERGE_BLOCKED = "a file stands where its night folder would go in the whole name's folder"


def _blocked(to: str, dst: str) -> bool:
    """Fable D120R4-5: a file (not a folder) stands somewhere on the way from dst to to, so to cannot be made."""
    d = os.path.dirname(to)
    while _inside(d, dst) and os.path.normcase(os.path.abspath(d)) != os.path.normcase(os.path.abspath(dst)):
        if os.path.lexists(d) and not os.path.isdir(d):
            return True
        d = os.path.dirname(d)
    return False


def _blocking(src: str, dst: str) -> list:
    """Fable D120R5-3: the files in dst that stand where a night folder of src would go."""
    out = set()
    for root, _dirs, files in os.walk(src):
        for n in files:
            to = os.path.join(dst, os.path.relpath(os.path.join(root, n), src))
            d = os.path.dirname(to)
            while _inside(d, dst) and os.path.normcase(os.path.abspath(d)) != os.path.normcase(os.path.abspath(dst)):
                if os.path.lexists(d) and not os.path.isdir(d):
                    out.add(d)
                d = os.path.dirname(d)
    return sorted(out)


def merge_plan(src: str, dst: str) -> tuple[int, int, int]:
    """(files a merge of src into dst would move, files it would leave because dst has one of that name, files it
    would leave because a file stands where their folder would go: Fable D120R5-3). A night's ingest_log.txt that a
    merge would join to the other one counts as movable only when nothing else is left (Fable D120R4-5: a folder
    holding only that log is still offered, so the merge joins the log and removes the folder); beside other files
    it counts as none of them."""
    movable = clash = logs = blocked = 0
    for root, _dirs, files in os.walk(src):
        for n in files:
            to = os.path.join(dst, os.path.relpath(os.path.join(root, n), src))
            if _blocked(to, dst):
                blocked += 1
            elif n == MERGE_LOG and os.path.isfile(to):
                logs += 1                             # joined by a merge, but no reason for one beside a clash
            elif not os.path.lexists(to):
                movable += 1
            else:
                clash += 1
    if logs and not movable and not clash and not blocked:
        movable = logs
    return movable, clash, blocked


def merge_folder(src: str, dst: str, step=None, cancel=None) -> tuple[int, list]:
    """1.2.0 (John, 13 Dec 2026): move everything in a cut-name target folder (src) into its whole name's folder (dst),
    night folders and all. A file is moved only where dst has no file of that name (on a case-blind drive a name
    differing only in case counts as one); a file already there is left in src and listed, never overwritten or
    deleted. A night's ingest_log.txt, kept in both, is added to the end of dst's (Fable D120R2-5). Files are moved by
    renaming only, so nothing is copied unproven: a pair of folders on two drives moves nothing (Fable D120R2-4).
    Folders left empty in src are removed, and src itself when it is empty.
    Returns (files moved, [(path left, why)])."""
    import errno
    moved, left = 0, []
    todo = []
    for root, _dirs, files in os.walk(src):
        for n in files:
            todo.append(os.path.join(root, n))
    try:                                              # Fable D120R3-3: two drives: nothing is made or moved
        two = os.stat(src).st_dev != os.stat(dst).st_dev
    except OSError:
        two = False
    if two:
        left = [(p, MERGE_OTHER_DRIVE) for p in todo]
        settings.log(f"merge {src} into {dst}: on two drives, nothing moved")
        return 0, left
    for i, p in enumerate(todo):
        if cancel is not None and cancel.is_set():
            left.extend((q, MERGE_STOPPED) for q in todo[i:])
            break
        if step and (i % 10 == 0 or i == len(todo) - 1):
            step(f"Merging the folders: file {i + 1} of {len(todo)}")
        to = os.path.join(dst, os.path.relpath(p, src))
        if _blocked(to, dst):                         # Fable D120R4-5, R5-3: a file where its night folder would go
            left.append((p, MERGE_BLOCKED))
            continue
        if os.path.basename(p) == MERGE_LOG and os.path.isfile(to):
            try:                                      # the two logs of one night: the cut name's after the other's
                with open(p, "rb") as fh:
                    extra = fh.read()
                with open(to, "rb") as fh:
                    there = fh.read()
                if not there.endswith(extra):         # Fable D120R3-6: never added twice
                    with open(to, "ab") as fh:
                        fh.write(b"\n" + extra)
                        fh.flush()
                        os.fsync(fh.fileno())
                os.remove(p)
                moved += 1
            except OSError as exc:
                left.append((p, str(exc)))
            continue
        if os.path.lexists(to):
            left.append((p, MERGE_CLASH))
            continue
        made = []
        try:
            d = os.path.dirname(to)
            while not os.path.isdir(d):               # the folders this file needs, kept to undo
                if os.path.dirname(d) == d:           # Fable D120R4-4: the drive or share itself is gone
                    raise OSError(errno.ENOENT, "the library's drive cannot be reached")
                made.append(d)
                d = os.path.dirname(d)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            os.rename(p, to)                          # never a copy: same drive, or nothing happens
            moved += 1
        except OSError as exc:
            for d in made:                            # Fable D120R3-3: no empty night folder left behind
                try:
                    os.rmdir(d)
                except OSError:
                    pass
            left.append((p, MERGE_OTHER_DRIVE if exc.errno == errno.EXDEV or getattr(exc, "winerror", 0) == 17
                         else str(exc)))
    for root, _dirs, _files in sorted(os.walk(src), key=lambda x: -len(x[0])):   # deepest first
        try:
            os.rmdir(root)                            # only an empty folder goes
        except OSError:
            pass
    settings.log(f"merge {src} into {dst}: {moved} moved, {len(left)} left"
                 + "".join(f"\n  left: {p}  ({w})" for p, w in left))
    return moved, left


def _rm(p: str) -> None:
    try:
        os.remove(p)
    except OSError:
        pass


# ---- the Recycle Bin -----------------------------------------------------------------------------------------------
def _has_recycle_bin(path: str) -> bool:
    """Only a fixed local drive has a Recycle Bin; on a removable or network drive Windows would delete for good."""
    try:
        import ctypes
        root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
        return ctypes.windll.kernel32.GetDriveTypeW(root) == 3          # DRIVE_FIXED
    except Exception:
        return False


RECYCLE_BIN = "the Recycle Bin"
# (If a set is too big for the Recycle Bin, Windows asks first; a Yes there deletes it for good, which SHOBS-DATA
# cannot tell from outside, so the note says so in words that are true either way: see the window's done note.)


def set_aside(paths: list[str]) -> tuple[list[str], str]:
    """Move an old set out of the way, restorable: to the Recycle Bin on a fixed Windows drive (Windows asks first if
    something is too big for it, instead of deleting it for good), else, or when that is refused, into a
    "_Replaced <date-time>" folder beside it. Returns (what could not be moved, where the rest went)."""
    binned = False
    left = [p for p in paths if os.path.exists(p)]
    if not left:
        return [], ""                                 # gone already: nowhere to name
    if sys.platform == "win32" and _has_recycle_bin(left[0]):
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                if ctypes.sizeof(ctypes.c_void_p) == 4:
                    _pack_ = 1                        # as shellapi.h on 32-bit Windows
                _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                            ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16),
                            ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                            ("lpszProgressTitle", wintypes.LPCWSTR)]
            FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 4, 16, 64, 1024
            FOF_WANTNUKEWARNING = 0x4000                  # ask before anything would be deleted for good
            op = SHFILEOPSTRUCTW()
            op.wFunc = FO_DELETE
            op.pFrom = "\0".join(os.path.abspath(p) for p in left) + "\0\0"
            op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI | FOF_WANTNUKEWARNING
            rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            gone = [p for p in left if not os.path.exists(p)]
            left = [p for p in left if os.path.exists(p)]
            if not left:
                return [], RECYCLE_BIN
            if gone:                                  # some went, some not: the rest go beside them below
                settings.log(f"Recycle Bin took {len(gone)} of {len(gone) + len(left)} (rc {rc})")
                binned = True
        except Exception as exc:
            settings.log(f"Recycle Bin failed: {exc!r}")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    failed, where = [], ""
    for p in left:
        aside = os.path.join(os.path.dirname(p), "_Replaced " + stamp)
        try:
            os.makedirs(aside, exist_ok=True)
            shutil.move(p, os.path.join(aside, os.path.basename(p)))
            where = aside
        except OSError as exc:
            settings.log(f"could not set aside {p}: {exc!r}")
            failed.append(p)
    if binned and where:
        where = f"{RECYCLE_BIN} and {where}"
    return failed, where


def to_recycle_bin(paths: list[str]) -> list[str]:
    return set_aside(paths)[0]


# ---- the run --------------------------------------------------------------------------------------------------------
@dataclass
class Result:
    copied: int = 0
    already: int = 0
    failed: list = field(default_factory=list)           # (source, why)
    verified_sources: list = field(default_factory=list)  # originals whose every copy is proven and in place
    dests: dict = field(default_factory=dict)             # source → [library files holding its proven copy]
    sizes: dict = field(default_factory=dict)             # library file → its proven size (a fixed copy differs)
    replaced: list = field(default_factory=list)          # (group label, description of the old set, where it went)
    replace_problems: list = field(default_factory=list)
    cancelled: bool = False
    seconds: float = 0.0
    bytes: int = 0
    files_ok: int = 0                                     # distinct frames now proven in the library
    proven: list = field(default_factory=list)            # those frames' sources (verified_sources minus held ones)
    held: int = 0                                         # proven, but an unticked row still wants it: not deletable
    files_failed: int = 0
    stale: str = ""                                       # 1.1.0 (DATA-1): the library changed since the scan
    logged: tuple = ("", "")                              # 1.1.0 (DATA-14): (when, source) of its Ingest history entry

    @property
    def verified(self) -> int:
        return self.copied + self.already


def _dest_for(g: Group, f: Frame, staging: bool) -> str:
    sub = _sub(g, f)
    base = os.path.join(g.folder, STAGING) if staging else g.folder
    return os.path.join(base, sub, g.names.get(f.path) or safe_name(_frame_name(f)))


LIBRARY_AWAY = ("The library {library} cannot be reached (is its drive plugged in?). Scan once it is there: the scan "
                "must see what the library holds, or every target looks new and every dark or bias set empty.")
LIBRARY_CHANGED = ("The library changed since the scan ({what}): nothing was copied. Press Scan again so the plan "
                   "matches what the library holds now.")


def _listing(folder: str, fits_only: bool = False):
    """A folder's entries as (name, size, mtime), or None when it can't be listed (not there, or the drive away).
    Folders are (name, -1, None): what is inside them, and their times, do not count. Hidden files (.DS_Store,
    Thumbs.db, desktop.ini) never count. fits_only (a dark or bias folder): only its FITS frames and its folders
    (Fable review R1-3: a note dropped beside a set, or SHOBS-P building a master, is not the set changing)."""
    try:
        out = []
        with os.scandir(folder) as it:
            for e in it:
                n = e.name
                if n.startswith(".") or n.lower() in ("thumbs.db", "desktop.ini"):
                    continue
                try:
                    if e.is_dir():
                        out.append((n, -1, None))
                        continue
                    if fits_only and not n.lower().endswith(FITS_EXT):
                        continue
                    st = e.stat()
                    out.append((n, st.st_size, round(st.st_mtime, 3)))
                except OSError:
                    out.append((n, None, None))
        return sorted(out)
    except OSError:
        return None


def library_seen(plan: Plan) -> dict:
    """1.1.0 (Fable review DATA-1): what the scan decided from, read again just before copying: the target folders
    under each work folder (which target a night is filed in) and every dark/bias folder a set goes into (whether a
    set is there to replace). A library that changed between Scan and Copy stops the copy (LIBRARY_CHANGED)."""
    if not plan.library:
        return {}
    seen = {"lib": os.path.isdir(plan.library)}
    for w in LIBRARY_DIRS:
        lst = _listing(os.path.join(plan.library, w))
        seen["dir:" + w] = None if lst is None else sorted(n for n, size, _t in lst if size == -1)
    for g in plan.groups:
        if g.kind in ("darks", "bias") and g.on and g.frames:   # R1-3: an unticked set is not copied, not asked
            seen["set:" + g.folder] = _listing(g.folder, fits_only=True)
    return seen


def library_changed(plan: Plan) -> str:
    """'' when the library is as the scan saw it; else a few words on what changed (DATA-1)."""
    if not plan.library_seen:                         # R1-13: a plan made without reading the library is never copied
        return "the scan did not read it" if plan.library else ""
    now = library_seen(plan)
    if not now.get("lib"):
        return "it cannot be reached now"
    for k, v in now.items():                          # (a set unticked since the scan is not in now: not asked)
        if k != "lib" and plan.library_seen.get(k, v) != v:
            if k.startswith("dir:"):
                return f"the {k[4:]} folder"
            if k.startswith("set:"):
                return f"the set in {k[4:]}"
            return "the library folder"
    return ""


def run(plan: Plan, step=None, cancel=None, replace: set | None = None, group_done=None) -> Result:
    """Copy and verify every group's frames. replace: the labels of dark/bias groups whose old set may be replaced
    (asked up front); a set not in it is skipped, so two sets never mix in one folder.
    group_done(g) is called after each group (for the table)."""
    step = step or (lambda _t: None)
    replace = replace or set()
    res = Result()
    t0 = time.time()
    timer = Timer()                                       # 1.2.0 (#5): measured on every real night
    step("Looking at the library")
    changed = library_changed(plan)
    if changed:                                       # DATA-1: a plan made from another library state copies nothing
        res.stale = LIBRARY_CHANGED.format(what=changed)
        settings.log("✖ " + res.stale)
        for g in plan.groups:
            g.state = "Not copied (scan again)"
        return res
    todo = []
    for g in plan.groups:
        if g.kind in ("darks", "bias"):
            _drop_staging(g)                          # copies left by an earlier, unfinished run (never originals)
        if g.kind in ("darks", "bias") and g.old_set and g.label not in replace:
            g.state = "Skipped (old set kept)"
            continue
        if g.blocked:                                 # 1.4.2: raw and reduced LCO frames never mix, whoever asks
            g.state = "Left on the source"
            continue
        for f in g.frames + g.flats:
            todo.append((g, f))
    n = len(todo)
    # 1.4.1 (22 Dec 2026): flats that suit two targets are copied twice, so this counts copies (877) where the button
    # counted files (777): it says "copy" then, as the button does
    thing = "file" if len({f.path for _g, f in todo}) == n else "copy"
    placed: dict[int, list] = {}                          # group → [(source, its file in the library or staging)]
    done_count: dict[int, int] = {}
    try:
        for i, (g, f) in enumerate(todo):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            where = f", {night_name(g.night, plan.style)}" if g.night and g.kind == "target" else ""
            step(f"Copying and verifying: {thing} {i + 1} of {n} ({g.label}{where})")
            g.state = "Copying and verifying"
            staging = g.kind in ("darks", "bias") and bool(g.old_set)
            dst = _dest_for(g, f, staging)
            fix = (f.new_obj, f.shot_as) if f.new_obj and f.kind == "light" else None
            if f.as_light and not f.checksum:         # 1.4.0 (#7): a light the camera saved as a flat
                fix = ("", "", ("Light", f.imagetyp or "Flat", f.type_obj))
            proof: dict = {}
            t_file = time.perf_counter()
            state, why = copy_verified(f.path, dst, cancel, fix, proof, timer)
            timer.add("in all", time.perf_counter() - t_file, f.size or 0)
            if state == "failed":
                res.failed.append((f.path, why))
                g.failed += 1
                settings.log(f"✖ {f.path} → {dst}: {why}")
            else:
                g.copied += 1
                g.verified += 1
                placed.setdefault(id(g), []).append((f.path, dst, state, f.size))
            done_count[id(g)] = done_count.get(id(g), 0) + 1
            if done_count[id(g)] == g.files:
                _finish_group(plan, g, res, step, placed.get(id(g), []))
                if group_done:
                    group_done(g)
    except Cancelled:
        res.cancelled = True
    except Exception as exc:                              # never leave a run without its logs
        settings.log(f"run stopped: {exc!r}")
        res.replace_problems.append(("Copying", f"stopped: {exc}"))
    finally:
        for g in plan.groups:
            if g.state == "Copying and verifying":
                g.state = "Called off" if res.cancelled else "✖ stopped"
                if g.kind in ("darks", "bias") and g.old_set:
                    _drop_staging(g)
                    g.state += " (old set kept)"
                else:
                    for src, dst, state, size in placed.get(id(g), []):
                        _count(res, src, dst, state, size)
        # an original may be deleted only when EVERY copy of it is proven and in place (a flat shared by two
        # targets has two; a dark whose set was not moved in has none)
        bad = {p for p, _w in res.failed}
        every = {f.path for g in plan.groups for f in g.frames + g.flats
                 if not (g.kind in ("darks", "bias") and g.old_set and g.label not in replace)}
        needed: dict = {}
        for g in plan.groups:
            for f in g.frames + g.flats:
                needed[f.path] = needed.get(f.path, 0) + (0 if g.state.startswith("Skipped") else 1)
        res.proven = [p for p in dict.fromkeys(res.dests) if p not in bad and p in every
                      and len(res.dests[p]) >= needed.get(p, 1)]
        res.files_ok = len(res.proven)
        res.verified_sources = [p for p in res.proven if p not in plan.held]   # unticked rows still want the rest
        res.held = res.files_ok - len(res.verified_sources)
        res.files_failed = len(bad)
        res.seconds = time.time() - t0
        if timer.parts:
            # 1.4.1 (#8): a flat set two targets share is one original with two copies; say both counts, so the
            # delete line's smaller number (originals) is not taken for files left behind (16-17 Dec: 534 / 484)
            uniq = len({f.path for _g, f in todo})
            what = f"{n} files" if uniq == n else f"{n} copies of {uniq} originals"
            settings.log(f"copy and verify: {what} in {res.seconds:.1f} s ({timer.words()})")
        # a dark or bias set kept out or not moved in: the dark check says what the library really has now
        out = {id(g) for g in plan.groups if g.kind in ("darks", "bias")
               and (g.state.startswith("Skipped") or g.state.startswith("✖") or not g.on)}
        if out and not res.cancelled:
            try:
                _dark_checks(plan, out)
            except Exception as exc:                  # never lose the logs over a re-check
                settings.log(f"dark re-check: {exc!r}")
        try:
            _write_logs(plan, res)
        except Exception as exc:                      # a log that cannot be written never turns a run into an error
            settings.log(f"ingest logs: {exc!r}")
    return res


def _count(res: Result, src: str, dst: str, state: str, size: int) -> None:
    same = dst in res.dests.get(src, [])              # Fable D120R8-3: two rows of one folder placed the same file:
    res.dests.setdefault(src, []).append(dst)         # it counts for both rows' proof, but is one copy, counted once
    if same:
        return
    try:
        res.sizes[dst] = os.path.getsize(dst)
    except OSError:
        pass
    res.bytes += size
    if state == "copied":
        res.copied += 1
    else:
        res.already += 1


def _finish_group(plan: Plan, g: Group, res: Result, step, placed: list) -> None:
    staged = g.kind in ("darks", "bias") and bool(g.old_set)
    if not staged:
        for src, dst, state, size in placed:
            _count(res, src, dst, state, size)
        g.state = f"✖ {g.failed} failed" if g.failed else "✔ Verified"
        if g.kind == "target" and placed:            # John (1 Dec 2026): an empty Output folder for SHOBS-P's results
            try:                                     # beside Lights and Flats (his W: convention since 15 Nov)
                os.makedirs(os.path.join(g.folder, OUTPUT_DIR), exist_ok=True)
            except OSError as exc:
                settings.log(f"Output folder in {g.folder}: {exc!r}")
        return
    if g.failed:                                     # a set is all or nothing: the old set stays
        _drop_staging(g)
        g.state = f"✖ {g.failed} failed (old set kept)"
        g.verified = 0
        return
    step(f"Replacing the old {g.kind} set in {g.folder}")
    desc = describe_old_set(g.old_set, group_site(g, plan))
    stage = os.path.join(g.folder, STAGING)
    # nothing in the folder may be overwritten unless it is the same file (old_set holds every different one)
    for name in os.listdir(stage):
        there = os.path.join(g.folder, name)
        olds = {os.path.normcase(x) for x in g.old_set}
        if (os.path.exists(there) and os.path.normcase(there) not in olds
                and not _identical(os.path.join(stage, name), there)):
            _drop_staging(g)
            res.replace_problems.append((g.label, f"{name} in {g.folder} changed since the scan; nothing replaced"))
            g.state, g.verified = "✖ old set kept", 0
            return
    left, where = set_aside(g.old_set)
    if left:
        res.replace_problems.append((g.label, f"{len(left)} old item(s) could not be moved, so the new set waits in "
                                              f"{stage}: move it in by hand once the old one is out"))
        g.state, g.verified = "✖ old set not replaced", 0
        return
    moved, trouble = [], ""
    for src, dst, state, size in placed:
        final = os.path.join(g.folder, os.path.basename(dst))
        try:
            if os.path.exists(final) and not _identical(dst, final):
                raise OSError(f"{os.path.basename(final)} is there and differs")
            os.replace(dst, final)
            moved.append((src, final, state, size))
        except OSError as exc:
            trouble = str(exc)
            break
    if trouble:                                      # a set is all or nothing: none of its originals may go
        res.replace_problems.append((g.label, f"moving the new set in stopped ({trouble}): the old set is in "
                                              f"{where or 'its place'}, the rest of the new set in {stage}"))
        g.state, g.verified = "✖ new set only partly moved in", 0
        return
    _rmdir(stage)
    for m in moved:
        _count(res, *m)
    res.replaced.append((g.label, desc, where))
    g.state = "✔ Verified"


def _drop_staging(g: Group) -> None:
    stage = os.path.join(g.folder, STAGING)
    if os.path.isdir(stage):
        shutil.rmtree(stage, ignore_errors=True)


def _rmdir(p: str) -> None:
    try:
        os.rmdir(p)
    except OSError:
        pass


def _write_logs(plan: Plan, res: Result) -> None:
    """ingest_log.txt in each folder that got frames, and one line in ~/.shobs/data_ingest_log.jsonl."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    for g in plan.groups:
        if not (g.copied or g.failed):
            continue
        lines = [f"{stamp}  {settings.WRITTEN_BY}  from {plan.source}",
                 f"  {g.label}: {g.verified} of {g.files} verified, {g.failed} failed  ({g.state})"]
        for f in g.frames + g.flats:
            extra = ""
            if f.shot_as:
                how_ = "the camera cut the name short" if f.fix_kind == "cut" else "from the pointing"
                extra = (f"  (OBJECT was '{f.shot_as}', fixed to '{f.new_obj}': {how_}; ORIGOBJ kept)"
                         if f.new_obj else f"  (OBJECT '{f.shot_as}' kept as shot)" if f.fix_kind == "cut" else
                         f"  (OBJECT '{f.shot_as}' kept, but it points elsewhere)")
            if f.as_light:                            # 1.4.0 (#7)
                was = os.path.basename(f.path)
                extra = (f"  (labeled {f.imagetyp or 'Flat'} as shot, {was}: "
                         + ("header left as shot, a CHECKSUM card" if f.checksum else
                            "IMAGETYP set to Light, ORIGTYPE kept" + (f", OBJECT set to '{f.type_obj}'"
                                                                      if f.type_obj else ""))
                         + "; lights saved as flats)")
            lines.append(f"    {f.kind:8s} {g.names.get(f.path) or os.path.basename(f.path)}{extra}")
        for _short, long in g.all_checks():
            lines.append(f"  check: {long}")
        try:
            os.makedirs(g.folder, exist_ok=True)
            with open(os.path.join(g.folder, "ingest_log.txt"), "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n\n")
        except OSError as exc:
            settings.log(f"ingest log in {g.folder}: {exc!r}")
    res.logged = (stamp, plan.source)                  # DATA-14: note_deleted finds this entry by it
    entry = {"when": stamp, "source": plan.source, "library": plan.library, "files": plan.unique_files,
             "copies": plan.files, "copied": res.copied, "already": res.already, "verified": res.files_ok,
             "failed": res.files_failed, "cancelled": res.cancelled,
             "replaced": [f"{a}: {b}" + _where_words(c) for a, b, c in res.replaced]
             + [f"✖ {a}: {b}" for a, b in res.replace_problems], "seconds": round(res.seconds, 1),
             "groups": [{"label": g.label, "night": night_name(g.night, plan.style) if g.night else "",
                         "work": g.work, "folder": g.folder, "files": g.files, "verified": g.verified,
                         "failed": g.failed, "state": g.state} for g in plan.groups],
             "deleted_originals": 0,
             "name_fixes": [{"night": night_name(x.night, plan.style) if x.night else "", "frames": len(x.paths),
                             "shot_as": x.shot_as, "filed_as": x.filed_as, "object": x.new_obj, "on": x.on,
                             "kind": x.kind, "library": x.library}
                            for x in plan.fixes],
             "type_fixes": [{"night": night_name(x.night, plan.style) if x.night else "", "frames": x.n,
                             "filed_as": x.filed_as, "on": x.on, "all_signs": x.agree,
                             "doubt": "" if x.agree else x.doubt(),
                             "signs": {k: v for k, v, _w in x.signs}} for x in plan.type_fixes],
             "left_on_source": [f"{p}: cut short ({w})" for p, w in plan.cut_short]}
    append_ingest_log(entry)


def _where_words(where: str) -> str:
    caveat = " unless Windows asked to delete it for good and you said Yes"
    if not where:
        return ""
    if where == RECYCLE_BIN:
        return f" (to the Recycle Bin{caveat})"
    if where.startswith(RECYCLE_BIN + " and "):
        return f" (part to {where.split(' and ', 1)[1]}; the rest to the Recycle Bin{caveat})"
    return f" (to {where})"


def log_scan_only(plan: Plan) -> None:
    """A scan that found nothing to copy but frames cut short on the source: logged, so they are on record (once:
    scanning the same source again with the same files adds nothing)."""
    left = [f"{p}: cut short ({w})" for p, w in plan.cut_short]
    last = (read_ingest_log() or [{}])[-1]
    if last.get("source") == plan.source and last.get("left_on_source") == left and not last.get("files"):
        return
    append_ingest_log({"when": time.strftime("%Y-%m-%d %H:%M:%S"), "source": plan.source, "library": plan.library,
                       "files": 0, "copies": 0, "copied": 0, "already": 0, "verified": 0, "failed": 0,
                       "cancelled": False, "replaced": [], "seconds": 0, "groups": [], "deleted_originals": 0,
                       "name_fixes": [], "left_on_source": [f"{p}: cut short ({w})" for p, w in plan.cut_short]})


def append_ingest_log(entry: dict) -> None:
    try:
        with open(settings.ingest_log_path(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as exc:
        settings.log(f"ingest log: {exc!r}")


def read_ingest_log() -> list[dict]:
    out = []
    try:
        with open(settings.ingest_log_path(), encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def note_deleted(n: int, when: str = "", source: str = "", kept: list | None = None, stopped: bool = False) -> None:
    """Mark an ingest log entry with how many originals were deleted afterwards: the entry with this when and source
    (Result.logged), else the newest. 1.1.0 (Fable review DATA-14): the file is written whole or not at all (a temp
    file, then replace), every other line kept byte for byte (one that can't be read too), so a crash or a full disk
    can never empty the Ingest history, and a second window's newer ingest is never the one marked."""
    path = settings.ingest_log_path()
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")             # R1-10: as read_ingest_log splits (never splitlines)
        if lines and lines[-1] == "":
            lines.pop()
    except OSError:
        return
    found = None
    for i in range(len(lines) - 1, -1, -1):
        try:
            e = json.loads(lines[i])
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if not when or (e.get("when") == when and e.get("source") == source):
            found = (i, e)
            break
    if found is None:
        return
    i, e = found
    e["deleted_originals"] = n
    # 1.2.0 (Fable D120-2): which originals were kept and why, so Ingest history says it after the status line is gone
    # Fable D120R2-9: the originals a stop left unreached are counted, not listed one by one
    listed = [[p, why] for p, why in (kept or []) if why != STOPPED]
    if listed:
        e["kept_originals"] = listed
    n_stopped = sum(1 for _p, why in (kept or []) if why == STOPPED)
    if stopped or n_stopped:
        e["delete_stopped"] = n_stopped or True
    lines[i] = json.dumps(e, ensure_ascii=False)
    folder = os.path.dirname(path) or "."
    try:
        import tempfile
        fd, tmp = tempfile.mkstemp(prefix=".tmp_", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            try:
                os.chmod(tmp, os.stat(path).st_mode & 0o777)    # R1-10: the file keeps its own permissions
            except OSError:
                pass
            os.replace(tmp, path)
        except BaseException:
            _rm(tmp)
            raise
    except OSError as exc:
        settings.log(f"ingest log: {exc!r}")


def original_sum(p: str, cancel=None, timer: "Timer | None" = None, part: str = "") -> str:
    """The SHA-256 a copy of p is proven against: of its unpacked bytes for a .FITS.gz, else of the file."""
    if fitsinfo.is_gz(p):
        t0 = time.perf_counter()
        got = _gz_sha256(p, cancel)[0]
        if timer is not None:
            try:
                timer.add(part, time.perf_counter() - t0, os.path.getsize(p))
            except OSError:
                timer.add(part, time.perf_counter() - t0)
        return got
    return sha256_file(p, cancel, timer, part)


GONE = "no longer on the source (the card or drive unplugged?): not deleted by SHOBS-DATA"
STOPPED = "not deleted: stopped"


def delete_originals(paths: list[str], dests: dict | None = None, step=None, cancel=None,
                     sizes: dict | None = None) -> tuple[int, list]:
    """Delete the source files whose copies are proven (Result.verified_sources). Just before each delete, every copy
    of it (dests) must still be in the library at its proven size (sizes; else the original's size), and must not be
    the original itself; a file that fails that check is kept. Stops between files on cancel.
    1.4.1 (SHOBS-DATA #8, John 18 Dec 2026): nothing is read again here. The copy step's check (the read-back's
    SHA-256 against the original's, the size, the FITS check, fsync) is the only one. Accepted on purpose: that
    read-back may come from the computer's memory, so it proves the bytes written, not the bytes on the disk (the
    disk-true read-back at ingest, option A, was offered and declined). 1.1.0–1.4.0 read each copy and the original
    again here (DATA-5, #5), which cost ~2.5 min a night. Returns (deleted, [(path, why) kept])."""
    kept, state = [], {"deleted": 0}
    uniq = list(dict.fromkeys(paths))
    t_all = time.perf_counter()
    try:
        _delete_each(uniq, dests, step, cancel, sizes, kept, state)
    except BaseException as exc:
        # 1.2.0 (Fable D120-16): an unexpected error still reports what was done before it (the app marks the
        # Ingest history with it); the files not reached stay on the source
        done_with = {p for p, _w in kept}
        try:
            exc.deleted, exc.kept = state["deleted"], kept
        except AttributeError:
            pass
        settings.log(f"delete originals stopped by an error after {state['deleted']} deleted; "
                     f"{len(uniq) - state['deleted'] - len(done_with)} not reached stay on the source")
        raise
    finally:
        if uniq:
            settings.log(f"delete originals: {state['deleted']} deleted, {len(kept)} kept of {len(uniq)} in "
                         f"{time.perf_counter() - t_all:.1f} s")
            # 1.2.0 (Fable D120-2): every original kept, with its reason, so the log says which and why
            for p, why in kept:
                settings.log(f"  kept: {p}  ({why})")
    return state["deleted"], kept


def _delete_each(uniq, dests, step, cancel, sizes, kept, state) -> None:
    for i, p in enumerate(uniq):
        if cancel is not None and cancel.is_set():
            kept.extend((q, STOPPED) for q in uniq[i:])
            break
        if step and (i % 10 == 0 or i == len(uniq) - 1):
            step(f"Deleting the originals: {i + 1} of {len(uniq)}")
        try:
            size = os.path.getsize(p)
        except FileNotFoundError:                      # 1.2.0 (Fable D120-14): counted, never a silent ✔
            kept.append((p, GONE))
            continue
        except OSError as exc:
            kept.append((p, str(exc)))
            continue
        copies = (dests or {}).get(p, [])
        if dests is not None:
            ok = bool(copies)
            for c in copies:
                try:
                    if os.path.samefile(c, p) or os.path.getsize(c) != (sizes or {}).get(c, size):
                        ok = False
                except OSError:
                    ok = False
            if not ok:
                kept.append((p, "its copy in the library is not where it was proven"))
                continue
        try:
            os.remove(p)
            state["deleted"] += 1
        except FileNotFoundError:
            kept.append((p, GONE))
        except OSError as exc:
            kept.append((p, str(exc)))
