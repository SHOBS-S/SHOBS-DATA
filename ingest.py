"""SHOBS-DATA M1: verified ingest (the core; no windows here, so tests and the self-test drive it directly).

  scan(source, library, style, step)     → Plan: every FITS frame in the source, sorted by its header into groups
  Plan.replacements()                    → the dark/bias folders whose old set a new set will replace (ask first)
  run(plan, step, cancel, replace=...)   → Result: copy, verify, put in place, then replace old sets as agreed
  delete_originals(paths)                → remove the source files that verified (only after the user says so)

The library (John, 30 Nov 2026), e.g. W:\\ :
  <library>\\Exoplanet|Variables|Discovery\\<target>\\<night>\\Lights and \\Flats   (dark flats go with the flats)
  <library>\\Darks\\<exposure> (e.g. "120 Sec")   and   <library>\\Bias      shared by every night and every kind of work
  <library>\\Unsorted\\<night>\\Flats              flats from a night with no lights to go with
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

import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import fitsinfo
import lookup
import settings

FITS_EXT = (".fit", ".fits", ".fts")
SKIP_DIRS = {"preview", "live", "thumbnail", "thumbnails", "shobs-p masters", "debayered", "$recycle.bin",
             "system volume information", "_staging_shobs-data"}
DERIVED_DIRS = ("SHOBS-P masters", "Debayered")      # made from a dark/bias set: replaced with it
WORK_DIRS = lookup.WORKS
MATCH_DEG = 0.3                                       # same target: pointing within this (frames are ~0.5° wide)
CHUNK = 8 * 1024 * 1024
STAGING = "_staging_SHOBS-DATA"
MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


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
    return n[:120]


def norm_name(name: str) -> str:
    """For matching target names: lower case, letters and digits only, a planet letter after a number dropped
    ("HD 219134 b", "HD219134" → "hd219134"; "TOI-2046 b", "TOI-2046b" → "toi2046")."""
    n = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
    return re.sub(r"(?<=\d)[b-h]$", "", n)


def night_of(when: datetime | None, sitelong: float | None) -> date | None:
    """The night a frame belongs to: the local date at the start of the night (noon to noon)."""
    if when is None:
        return None
    if sitelong is not None and -180.0 <= sitelong <= 360.0:
        lon = sitelong - 360.0 if sitelong > 180.0 else sitelong
        local = when + timedelta(hours=lon / 15.0)
        return (local - timedelta(hours=12)).date()
    local = when.astimezone()                       # the computer's time zone
    return (local - timedelta(hours=12)).date()


def night_name(d: date, style: str = "start") -> str:
    """29Nov26 (start: the date the night starts, the default), 29-30Nov26 (both), 2026-11-29 (iso)."""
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


_NIGHT_RX = re.compile(r"^\s*(\d{1,2})(?:\s*-\s*\d{1,2})?\s*([A-Za-z]{3})\s*(?:-\s*\d{1,2}\s*[A-Za-z]{3}\s*)?(\d{2})\b")


def night_from_folder(name: str) -> date | None:
    """The night an existing night folder holds, in any of the styles (29Nov26, 29-30Nov26, "17-18Oct 26",
    30Nov-1Dec26, 2026-11-29, "15Nov26 MOBS (Joanna)")."""
    s = str(name or "")
    m = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.match(r"^\s*(\d{1,2})(?:\s*-\s*\d{1,2})?\s*([A-Za-z]{3})(?:\s*-\s*\d{1,2}\s*[A-Za-z]{3})?\s*(\d{2})\b", s)
    if not m:
        return None
    try:
        return date(2000 + int(m[3]), [x.lower() for x in MON].index(m[2].lower()) + 1, int(m[1]))
    except ValueError:
        return None


def exposure_folder_name(seconds: float) -> str:
    return f"{seconds:g} Sec"


def _exp_of_folder(name: str) -> float | None:
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(s|sec|secs|seconds?)?\s*$", name, re.I)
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


def frame_from_header(path: str, h: dict, size: int) -> Frame | None:
    kind = fitsinfo.frame_kind(h, path)
    if kind is None:
        return None
    when = fitsinfo.date_obs(h)
    ra, dec = fitsinfo.ra_dec(h)
    b = fitsinfo.num(h, "XBINNING", "CCDXBIN")
    lon = fitsinfo.num(h, "SITELONG", "LONG-OBS", "OBSGEO-L")
    return Frame(path=path, size=size, kind=kind, obj=str(h.get("OBJECT") or "").strip(), when=when,
                 night=night_of(when, lon), sitelong=lon,
                 exptime=fitsinfo.num(h, "EXPTIME", "EXPOSURE"), gain=fitsinfo.num(h, "GAIN"),
                 temp=fitsinfo.num(h, "SET-TEMP", "CCD-TEMP"), binning=int(b) if b else 1, ra=ra, dec=dec,
                 rotator=fitsinfo.num(h, "ROTATOR", "ROTANG", "POSANGLE"), filter=str(h.get("FILTER") or "").strip())


# ---- the library as it is -------------------------------------------------------------------------------------------
@dataclass
class Target:
    work: str
    name: str            # the folder's own name
    path: str
    ra: float | None = None
    dec: float | None = None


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


def library_targets(library: str, step=None) -> list[Target]:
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
        if step:
            step(f"Reading the library: target {i + 1} of {len(folders)}")
        try:
            stamp = os.path.getmtime(p)
        except OSError:
            stamp = 0
        got = cache.get(p)
        if isinstance(got, dict) and got.get("mtime") == stamp:
            ra, dec = got.get("ra"), got.get("dec")
        else:
            ra = dec = None
            lp = _first_light(p)
            if lp:
                try:
                    ra, dec = fitsinfo.ra_dec(fitsinfo.read_header(lp))
                except (OSError, fitsinfo.BadFits):
                    pass
        fresh[p] = {"mtime": stamp, "ra": ra, "dec": dec}
        out.append(Target(work, n, p, ra, dec))
    try:
        settings.write_json(cache_path, fresh)
    except OSError:
        pass
    return out


def match_target(name: str, ra, dec, targets: list[Target]) -> Target | None:
    """The library's folder for this target: the nearest within MATCH_DEG of its pointing, else the same name."""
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
    kind: str                    # "target" | "darks" | "bias" | "flats"
    label: str
    night: date | None = None
    work: str = ""               # target rows: Exoplanet / Variables / Discovery
    work_why: str = ""
    existing: Target | None = None
    target_name: str = ""        # the folder name the target goes under
    frames: list = field(default_factory=list)           # Frame (lights; darks; bias; flats-only)
    flats: list = field(default_factory=list)            # target rows: Frame (flats + dark flats)
    folder: str = ""             # the night folder / Darks\\<exp> / Bias / Unsorted\\<night>
    old_set: list = field(default_factory=list)          # darks/bias: what a replacement takes away
    note: str = ""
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
    skipped: list = field(default_factory=list)          # (path, why)
    targets: list = field(default_factory=list)
    total_bytes: int = 0

    @property
    def files(self) -> int:
        return sum(g.files for g in self.groups)

    def replacements(self) -> list:
        return [g for g in self.groups if g.kind in ("darks", "bias") and g.old_set]

    def set_work(self, g: Group, work: str) -> None:
        """The user changed a target's Work: it goes under that folder (a matched folder under another Work is then
        not used: the target gets its own folder under the new Work)."""
        if g.kind != "target" or work not in WORK_DIRS:
            return
        g.work = work
        g.work_why = "your choice"
        if g.existing is not None and g.existing.work != work:
            g.existing = None
            g.target_name = safe_name(g.label)
        self._place(g)

    def _place(self, g: Group) -> None:
        if g.kind != "target":
            return
        base = g.existing.path if g.existing else os.path.join(self.library, g.work, g.target_name)
        g.folder = os.path.join(base, _night_folder(base, g.night, self.style))


def _night_folder(target_dir: str, night: date | None, style: str) -> str:
    """The night folder's name: an existing folder for the same night is reused whatever its style (but not one
    of someone else's data, e.g. "15Nov26 MOBS (Joanna)"), else the chosen style."""
    if night is None:
        return "Undated"
    try:
        names = sorted(os.listdir(target_dir))
    except OSError:
        names = []
    for n in names:
        if night_from_folder(n) == night and "(" not in n and os.path.isdir(os.path.join(target_dir, n)):
            return n
    return night_name(night, style)


def list_fits(source: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Every FITS file under source (sorted), and what was skipped (preview/live folders, other files)."""
    found, skipped = [], []
    if os.path.isfile(source):
        return ([source] if source.lower().endswith(FITS_EXT) else []), []
    for root, dirs, files in os.walk(source):
        keep = []
        for d in sorted(dirs):
            if d.lower() in SKIP_DIRS or d.startswith("."):
                skipped.append((os.path.join(root, d), "folder skipped"))
            else:
                keep.append(d)
        dirs[:] = keep
        for f in sorted(files):
            p = os.path.join(root, f)
            if f.lower().endswith(FITS_EXT) and not f.startswith("."):
                found.append(p)
            elif not f.lower().endswith((".part", ".db", ".ini")) and not f.startswith("."):
                skipped.append((p, "not a FITS file"))
    return found, skipped


def scan(source: str, library: str, style: str = "start", step=None, ask_vsx=None, cancel=None) -> Plan:
    """Read every frame's header in source and sort them into groups with their destinations."""
    step = step or (lambda _t: None)
    plan = Plan(source=source, library=library, style=style)
    src = os.path.abspath(source)
    lib = os.path.abspath(library) if library else ""
    if lib and (src == lib or src.startswith(lib.rstrip(os.sep) + os.sep)):
        plan.notes.append("✖ The source is inside the library. Pick the SSD or capture folder, not the library.")
        return plan
    step("Looking for frames")
    paths, skipped = list_fits(source)
    plan.skipped.extend(skipped)
    frames: list[Frame] = []
    for i, p in enumerate(paths):
        if cancel is not None and cancel.is_set():
            plan.notes.append("Scan called off.")
            return plan
        if i % 10 == 0 or i == len(paths) - 1:
            step(f"Reading headers: {i + 1} of {len(paths)}")
        try:
            size = os.path.getsize(p)
            h = fitsinfo.read_header(p)
        except (OSError, fitsinfo.BadFits) as exc:
            plan.skipped.append((p, f"unreadable: {exc}"))
            continue
        fr = frame_from_header(p, h, size)
        if fr is None:
            plan.skipped.append((p, "no frame type in the header (IMAGETYP)"))
            continue
        frames.append(fr)
    # ASIAIR writes SITELONG on lights only: flats, darks and bias get the site of the source's own lights (the
    # computer's time zone only when no frame in the source says)
    lons = [round(f.sitelong, 2) for f in frames if f.sitelong is not None]
    if lons:
        site = max(set(lons), key=lons.count)
        for f in frames:
            if f.sitelong is None:
                f.night = night_of(f.when, site)
    plan.total_bytes = sum(f.size for f in frames)
    plan.targets = library_targets(library, step) if library else []
    _group(plan, frames, ask_vsx or lookup.in_vsx, step)
    bad = [s for s in plan.skipped if s[1].startswith("unreadable")]
    if bad:
        plan.notes.append(f"⚠ {len(bad)} FITS file{'s' if len(bad) != 1 else ''} could not be read and will not be "
                          f"copied (e.g. {os.path.basename(bad[0][0])}: {bad[0][1][12:]}).")
    previews = [s for s in plan.skipped if s[1] == "folder skipped"]
    if previews:
        plan.notes.append("Preview and live-stack folders are not copied: "
                          + ", ".join(sorted({os.path.basename(s[0]) for s in previews})) + ".")
    return plan


def _group(plan: Plan, frames: list[Frame], ask_vsx, step) -> None:
    lights = [f for f in frames if f.kind == "light"]
    flats = [f for f in frames if f.kind in ("flat", "darkflat")]
    darks = [f for f in frames if f.kind == "dark"]
    bias = [f for f in frames if f.kind == "bias"]
    undated = [f for f in lights + flats if f.night is None]
    if undated:
        plan.notes.append(f"⚠ {len(undated)} frame{'s' if len(undated) != 1 else ''} have no DATE-OBS, so they go "
                          "to an Undated night folder.")
    # lights: one row per (night, target); a target is its OBJECT name, else its pointing
    rows: dict[tuple, Group] = {}
    for f in lights:
        key_name = f.obj or (f"RA {f.ra:.2f} Dec {f.dec:+.2f}" if f.ra is not None else "Unnamed target")
        key = (f.night, norm_name(key_name))
        g = rows.get(key)
        if g is None:
            g = Group(kind="target", label=key_name, night=f.night)
            rows[key] = g
        g.frames.append(f)
    looked: dict[str, tuple[str, str]] = {}
    for g in rows.values():
        ras = [f.ra for f in g.frames if f.ra is not None]
        decs = [f.dec for f in g.frames if f.dec is not None]
        ra = sorted(ras)[len(ras) // 2] if ras else None
        dec = sorted(decs)[len(decs) // 2] if decs else None
        g.existing = match_target(g.label, ra, dec, plan.targets)
        if g.existing:
            g.work, g.work_why, g.target_name = g.existing.work, "already in the library", g.existing.name
        else:
            if g.label not in looked:
                step(f"Guessing the kind of work for {g.label}")
                looked[g.label] = lookup.guess_work(g.label, ask_vsx)
            g.work, g.work_why = looked[g.label]
            g.target_name = safe_name(g.label)
        plan._place(g)
    # flats go with the night's targets shot at the same camera angle (ROTATOR, mod 180: a flip keeps the angle)
    by_night: dict = {}
    for g in rows.values():
        by_night.setdefault(g.night, []).append(g)
    loose: dict = {}
    for f in flats:
        cands = by_night.get(f.night, [])
        if f.rotator is not None:
            same = [g for g in cands if any(x.rotator is not None and _angle_close(x.rotator, f.rotator)
                                            for x in g.frames)]
            if same:
                cands = same
        if cands:
            for g in cands:
                g.flats.append(f)
        else:
            loose.setdefault(f.night, []).append(f)
    # flats from a night with no lights (shot at dawn after a session, or in daylight before the next): with the
    # targets at the same camera angle the night before, else the night after, in this source
    for night, fl in list(loose.items()):
        if night is None or by_night.get(night):
            continue
        for other in (night - timedelta(days=1), night + timedelta(days=1)):
            cands = [g for g in by_night.get(other, []) if all(
                f.rotator is None or any(x.rotator is None or _angle_close(x.rotator, f.rotator) for x in g.frames)
                for f in fl)]
            if cands:
                for g in cands:
                    g.flats.extend(fl)
                    g.note = g.note or (f"Its flats are from the night of {night_name(night, plan.style)} "
                                        "(no lights that night).")
                del loose[night]
                break
    # one target that night with flats at another angle only: still goes with it, with a note
    for night, fl in list(loose.items()):
        cands = by_night.get(night, [])
        if len(cands) == 1:
            cands[0].flats.extend(fl)
            cands[0].note = "⚠ Its flats are at another camera angle than its lights."
            del loose[night]
    targets = sorted(rows.values(), key=lambda g: (g.night or date.min, g.label.lower()))
    for g in targets:
        shared = [f for f in g.flats if sum(f in o.flats for o in targets) > 1]
        if shared and not g.note:
            g.note = "Flats shared with another target that night (copied to each)."
    plan.groups.extend(targets)
    for night, fl in sorted(loose.items(), key=lambda x: x[0] or date.min):
        folder = os.path.join(plan.library, "Unsorted", night_name(night, plan.style) if night else "Undated")
        plan.groups.append(Group(kind="flats", label="Flats with no lights that night", night=night, frames=fl,
                                 folder=folder, note="No lights that night: kept in Unsorted."))
    # darks: one set per exposure; bias: one set
    by_exp: dict = {}
    for f in darks:
        by_exp.setdefault(round(f.exptime, 3) if f.exptime is not None else None, []).append(f)
    for exp, fl in sorted(by_exp.items(), key=lambda x: (x[0] is None, x[0] or 0)):
        folder = _dark_folder(plan.library, exp)
        g = Group(kind="darks", label=_set_label("Darks", exp, fl), night=_last_night(fl), frames=fl, folder=folder)
        g.note = _mixed_note(fl)
        g.old_set = old_set(folder, fl)
        plan.groups.append(g)
    if bias:
        folder = os.path.join(plan.library, "Bias")
        g = Group(kind="bias", label=_set_label("Bias", None, bias), night=_last_night(bias), frames=bias,
                  folder=folder)
        g.note = _mixed_note(bias)
        g.old_set = old_set(folder, bias)
        plan.groups.append(g)


def _angle_close(a: float, b: float, tol: float = 2.0) -> bool:
    d = abs((a - b) % 180.0)
    return min(d, 180.0 - d) <= tol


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


def old_set(folder: str, incoming: list) -> list[str]:
    """What a new dark/bias set replaces in folder: its FITS files (not ones identical to an incoming file's name)
    and the folders made from them (SHOBS-P masters, Debayered)."""
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    new_names = {safe_name(os.path.basename(f.path)) for f in incoming}
    out = []
    for n in names:
        p = os.path.join(folder, n)
        if os.path.isfile(p) and n.lower().endswith(FITS_EXT) and n not in new_names:
            out.append(p)
        elif os.path.isdir(p) and n in DERIVED_DIRS:
            out.append(p)
    return out


def describe_old_set(paths: list[str]) -> str:
    """'51 darks from 6 Oct 2026, with SHOBS-P masters' for the replacement question."""
    fits = [p for p in paths if os.path.isfile(p)]
    dirs = [os.path.basename(p) for p in paths if os.path.isdir(p)]
    when = ""
    try:
        ts = sorted(os.path.getmtime(p) for p in fits)
        if ts:
            d = datetime.fromtimestamp(ts[len(ts) // 2])
            when = f" from {d.day} {MON[d.month - 1]} {d.year}"
    except OSError:
        pass
    s = f"{len(fits)} frame{'s' if len(fits) != 1 else ''}{when}"
    if dirs:
        s += ", with " + " and ".join(dirs)
    return s


# ---- copying and verifying ------------------------------------------------------------------------------------------
class Cancelled(Exception):
    pass


def sha256_file(path: str, cancel=None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def verify_fits(data: bytes) -> str:
    """'' when data is a whole FITS frame (header to END, all its pixel data, decodes), else why not."""
    try:
        head, hlen = fitsinfo.parse_header_bytes(data)
    except fitsinfo.BadFits as exc:
        return str(exc)
    need = fitsinfo.data_bytes(head)
    if len(data) - hlen < need:
        return f"pixel data cut short ({len(data) - hlen:,} of {need:,} bytes)"
    if need:
        try:
            import warnings
            from astropy.io import fits
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                with fits.open(io.BytesIO(data), memmap=False) as hdul:
                    arr = hdul[0].data
                    if arr is None or arr.size * abs(int(head.get("BITPIX"))) // 8 != need:
                        return "pixel data does not decode to the header's size"
        except Exception as exc:
            return f"pixel data does not decode ({type(exc).__name__}: {exc})"
    return ""


def copy_verified(src: str, dst: str, cancel=None) -> tuple[str, str]:
    """Copy src to dst and prove the copy. Returns (state, why): state is 'copied', 'already' (an identical file was
    already there) or 'failed' (why says what; nothing is left at dst then, and an existing different file is never
    overwritten)."""
    if os.path.exists(dst):
        try:
            if os.path.getsize(dst) == os.path.getsize(src) and sha256_file(dst, cancel) == sha256_file(src, cancel):
                return "already", ""
        except OSError as exc:
            return "failed", f"cannot compare with the file already there ({exc})"
        return "failed", "a different file with this name is already there (left as it is)"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    part = dst + ".part"
    h = hashlib.sha256()
    try:
        with open(src, "rb") as fi, open(part, "wb") as fo:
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
        if os.path.getsize(part) != os.path.getsize(src):
            raise OSError("the copy's size differs from the original's")
        with open(part, "rb") as fh:
            back = fh.read()
        if hashlib.sha256(back).hexdigest() != h.hexdigest():
            raise OSError("the copy read back differs from the original (checksum)")
        why = verify_fits(back)
        if why:
            raise OSError(why)
        os.replace(part, dst)
        try:
            st = os.stat(src)
            os.utime(dst, (st.st_atime, st.st_mtime))
        except OSError:
            pass
        return "copied", ""
    except Cancelled:
        _rm(part)
        raise
    except OSError as exc:
        _rm(part)
        return "failed", str(exc)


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


def to_recycle_bin(paths: list[str]) -> list[str]:
    """Send files/folders to the Recycle Bin (Windows); elsewhere, or when that fails, move them into the library's
    _Replaced folder beside them. Returns the paths that could not be moved."""
    left = [p for p in paths if os.path.exists(p)]
    if not left:
        return []
    if sys.platform == "win32" and _has_recycle_bin(left[0]):
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                            ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted",
                                                                                     wintypes.BOOL),
                            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
            FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 4, 16, 64, 1024
            op = SHFILEOPSTRUCTW()
            op.wFunc = FO_DELETE
            op.pFrom = "\0".join(os.path.abspath(p) for p in left) + "\0\0"
            op.fFlags = FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI
            rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            if rc == 0 and not op.fAnyOperationsAborted:
                left = [p for p in left if os.path.exists(p)]
                if not left:
                    return []
        except Exception as exc:
            settings.log(f"Recycle Bin failed: {exc!r}")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    failed = []
    for p in left:
        base = os.path.dirname(p)
        dest = os.path.join(base, "_Replaced " + stamp, os.path.basename(p))
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(p, dest)
        except OSError as exc:
            settings.log(f"could not set aside {p}: {exc!r}")
            failed.append(p)
    return failed


# ---- the run --------------------------------------------------------------------------------------------------------
@dataclass
class Result:
    copied: int = 0
    already: int = 0
    failed: list = field(default_factory=list)           # (source, why)
    verified_sources: list = field(default_factory=list)  # originals whose copy is proven (safe to delete)
    replaced: list = field(default_factory=list)          # (group label, description of the old set)
    replace_problems: list = field(default_factory=list)
    cancelled: bool = False
    seconds: float = 0.0
    bytes: int = 0

    @property
    def verified(self) -> int:
        return self.copied + self.already


def _dest_for(g: Group, f: Frame, staging: bool) -> str:
    sub = {"light": "Lights", "flat": "Flats", "darkflat": "Flats"}.get(f.kind, "")
    base = os.path.join(g.folder, STAGING) if staging else g.folder
    return os.path.join(base, sub, safe_name(os.path.basename(f.path)))


def run(plan: Plan, step=None, cancel=None, replace: set | None = None, group_done=None) -> Result:
    """Copy and verify every group's frames. replace: the labels of dark/bias groups whose old set may be replaced
    (asked up front); a set not in it is skipped, so two sets never mix in one folder.
    group_done(g) is called after each group (for the table)."""
    step = step or (lambda _t: None)
    replace = replace or set()
    res = Result()
    t0 = time.time()
    todo = []
    for g in plan.groups:
        if g.kind in ("darks", "bias") and g.old_set and g.label not in replace:
            g.state = "Skipped (old set kept)"
            continue
        for f in g.frames + g.flats:
            todo.append((g, f))
    n = len(todo)
    by_group: dict[int, list] = {}
    try:
        for i, (g, f) in enumerate(todo):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            step(f"Copying and verifying: file {i + 1} of {n} ({g.label}{', ' + night_name(g.night, plan.style) if g.night and g.kind == 'target' else ''})")
            g.state = "Copying and verifying"
            staging = g.kind in ("darks", "bias") and bool(g.old_set)
            dst = _dest_for(g, f, staging)
            state, why = copy_verified(f.path, dst, cancel)
            if state == "failed":
                res.failed.append((f.path, why))
                g.failed += 1
                settings.log(f"✖ {f.path} → {dst}: {why}")
            else:
                g.copied += 1
                g.verified += 1
                res.verified_sources.append(f.path)
                res.bytes += f.size
                if state == "copied":
                    res.copied += 1
                else:
                    res.already += 1
            by_group.setdefault(id(g), []).append(f)
            if len(by_group[id(g)]) == g.files:
                _finish_group(plan, g, res, step)
                if group_done:
                    group_done(g)
    except Cancelled:
        res.cancelled = True
        for g in plan.groups:
            if g.state == "Copying and verifying":
                g.state = "Called off"
            if g.kind in ("darks", "bias") and g.old_set:
                _drop_staging(g)
    # an original is safe to delete only when EVERY copy of it verified (a flat shared by two targets has two)
    bad = {p for p, _w in res.failed}
    res.verified_sources = [p for p in dict.fromkeys(res.verified_sources) if p not in bad]
    res.seconds = time.time() - t0
    _write_logs(plan, res)
    return res


def _finish_group(plan: Plan, g: Group, res: Result, step) -> None:
    if g.failed:
        g.state = f"✖ {g.failed} failed"
        if g.kind in ("darks", "bias") and g.old_set:
            _drop_staging(g)
            g.state += " (old set kept)"
        return
    if g.kind in ("darks", "bias") and g.old_set:
        step(f"Replacing the old {g.kind} set in {g.folder}")
        desc = describe_old_set(g.old_set)
        left = to_recycle_bin(g.old_set)
        if left:
            res.replace_problems.append((g.label, f"{len(left)} old item(s) could not be moved: the new set waits in "
                                                  f"{os.path.join(g.folder, STAGING)}"))
            g.state = "✖ old set not replaced"
            return
        stage = os.path.join(g.folder, STAGING)
        for name in sorted(os.listdir(stage)):
            os.replace(os.path.join(stage, name), os.path.join(g.folder, name))
        _rmdir(stage)
        res.replaced.append((g.label, desc))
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
            lines.append(f"    {f.kind:8s} {os.path.basename(f.path)}")
        try:
            os.makedirs(g.folder, exist_ok=True)
            with open(os.path.join(g.folder, "ingest_log.txt"), "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n\n")
        except OSError as exc:
            settings.log(f"ingest log in {g.folder}: {exc!r}")
    entry = {"when": stamp, "source": plan.source, "library": plan.library, "files": plan.files,
             "copied": res.copied, "already": res.already, "failed": len(res.failed), "cancelled": res.cancelled,
             "replaced": [f"{a}: {b}" for a, b in res.replaced], "seconds": round(res.seconds, 1),
             "groups": [{"label": g.label, "night": night_name(g.night, plan.style) if g.night else "",
                         "work": g.work, "folder": g.folder, "files": g.files, "verified": g.verified,
                         "failed": g.failed, "state": g.state} for g in plan.groups],
             "deleted_originals": 0}
    append_ingest_log(entry)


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


def note_deleted(n: int) -> None:
    """Mark the newest ingest log entry with how many originals were deleted afterwards."""
    entries = read_ingest_log()
    if not entries:
        return
    entries[-1]["deleted_originals"] = n
    try:
        with open(settings.ingest_log_path(), "w", encoding="utf-8") as fh:
            for e in entries:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    except OSError as exc:
        settings.log(f"ingest log: {exc!r}")


def delete_originals(paths: list[str], step=None) -> list[tuple[str, str]]:
    """Delete the source files (only ones whose copies verified; the caller passes Result.verified_sources).
    Returns (path, why) for each that could not be deleted."""
    failed = []
    uniq = list(dict.fromkeys(paths))
    for i, p in enumerate(uniq):
        if step and (i % 10 == 0 or i == len(uniq) - 1):
            step(f"Deleting the originals: {i + 1} of {len(uniq)}")
        try:
            os.remove(p)
        except FileNotFoundError:
            continue
        except OSError as exc:
            failed.append((p, str(exc)))
    return failed
