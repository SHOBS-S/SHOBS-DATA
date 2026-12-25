"""SHOBS-DATA M3: the catalogue, an index of every night in the library (John, 2 Dec 2026).

It only READS the library (the one write is a night's note, night_note.txt in the night folder, and a misspelled
'Ouput' folder renamed when the user asks). Folders filed by hand count too, so a night is found by what is in it, not
by how SHOBS-DATA would have named it:

  * a "lights folder" is a folder of light frames (IMAGETYP, or the file name) that is not a derived or calibration
    folder (Debayered, SHOBS-P masters, pipelineout, darks, flats…);
  * its night folder is the folder above it when it is called Lights / Light / Science (10Nov26\\Lights), else the
    lights folder itself (Matthew Garrod's CoRot-2b_20250525 holds its lights loose);
  * the night is the local date at the start of the night (noon to noon) of the first light, as Ingest files it;
  * the target is the folder above a dated night folder (Variables\\HD219134\\10Nov26 → HD219134), the target folder
    when the lights sit in it (Variables\\BL Cam\\Lights), else the frames' OBJECT (Matthew Garrod\\TrES-1b_20250611);
  * results: the night folder's Output-like folders (Output, SHOBS-P Output, EXOTIC Output, Results, and the
    misspelled 'Ouput', which is flagged);
  * series: every *.cvseries under the target's folder (SHOBS-P's own _prev / _backup copies left out); a night is in a
    series when the series' observations come from its lights folder. Whole-series reports (AAVSO_…_to_…) found in a
    night's Output are listed with the series, and the series folder's times-of-extremum CSV too.

Headers are read from the first and last light only (from every light, once, when those two differ in exposure), and what
was read is kept in ~/.shobs/data_catalogue.json per
lights folder (re-read when the folder changes), so reading the library again is quick."""
from __future__ import annotations

import csv
import sys
import json
import math
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime

import fitsinfo
import ingest
import lco_header
import lco_ingest
import ledger
import settings
import skymap

NOTE_FILE = "night_note.txt"
CACHE_NAME = "data_catalogue.json"
CACHE_VERSION = 8                 # raise when what is read from a header changes (old entries are then re-read)
                                  # 5, 6 (1.3.0): each night's footprint on the sky (skymap.footprint; 6 after
                                  # its review: ASIAIR-only ROTATOR, size and NAXIS caps, equinox years)
                                  # 7, 8 (1.4.2, #15): LCO frames and which telescope took them
LIGHT_DIR_NAMES = {"lights", "light", "science"}
_LIGHT_DIR_RX = re.compile(r"^(lights?|science)(?![a-z0-9_])", re.I)    # 'Lights post-flip', 'Science Files - after flip (dew)'
FLAT_DIR_NAMES = {"flats", "flat"}
# 1.4.1: a folder right under the star's that says which camera took its nights (HD219134\MC\10Nov26): never the star
CAMERA_DIRS = {"mc", "mm"}
# 1.4.2 (#15): <star>\LCO\Texas sq31\<night>: the LCO folder and the telescope's are never the star either. A run filed by
# hand before 1.4.2 has its lights in "raw", with "raw_flat_V" and "raw_bias" beside it
LCO_DIR = lco_ingest.LCO_DIR.lower()
LCO_LIGHTS = "raw"
# never a lights folder, and never looked inside for one: derived copies, calibration, results, tools' scratch
SKIP_DIRS = {"debayered", "shobs-p masters", "pipelineout", "_exotic_masters", "working_artifacts", "masters", "master",
             "processed", "__macosx", "_zips", "_to_delete", "gz_originals", "temp", "preview", "thumbnails",
             "$recycle.bin", "system volume information", "darks", "dark", "bias", "darkflats", "dark flats",
             "flats", "flat", "calibration", "outside data", lco_ingest.REDUCED_DIR.lower(), lco_ingest.DUSK_DIR.lower(),
             "_scratch", "tess_qlp", "scripts", "resources", "_diag",
             ingest.STAGING.lower(), "process", "stacked", "registered", "aligned", "calibrated", "reduced"}
DERIVED_WORDS = ("calibrated", "aligned", "registered", "stacked", "debayer", "process")   # Lights_calibrated…
JUNK_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}
MAX_DEPTH = 5                       # below a Work folder (Work\Observer\Target\Night\Lights is 4)
_OUTPUT_RX = re.compile(r"(output|ouput|results?)", re.I)
_EXOTIC_RX = re.compile(r"_Results\d+_\d", re.I)
_PKG_ZIP_RX = re.compile(r"_shobs-p(_\d+)?\.zip$", re.I)
_SPAN_RX = re.compile(r"_(\d{2}-[A-Z]{3}-\d{4})_to_(\d{2}-[A-Z]{3}-\d{4})_", re.I)
_SERIES_COPY_RX = re.compile(r"_(prev|backup\d*)$", re.I)
_TIMES_RX = re.compile(r"_times_of_extremum\.csv$", re.I)
_TIMES_COPY_RX = re.compile(r"_(backup|before)_", re.I)
WORKS = ingest.WORK_DIRS


# ---- what a night is --------------------------------------------------------------------------------------------------
@dataclass
class Output:
    folder: str
    files: list = field(default_factory=list)        # paths, relative to the folder
    misspelled: bool = False                          # 'Ouput'

    @property
    def name(self) -> str:
        return os.path.basename(self.folder)


@dataclass
class Night:
    folder: str
    lights_dir: str
    rel: str                       # the night folder inside the library
    work: str                      # Exoplanet / Variables / Discovery / Unsorted / another top folder
    target: str
    key: str                       # target for grouping: letters and digits, lower case, planet letter dropped
    night: date | None
    last_night: date | None        # when the lights run past one night
    n_lights: int = 0
    exptime: float | None = None   # the lights' exposure; their commonest one when they have several
    exposures: list = field(default_factory=list)     # 1.4.1: [[exposure, n], ...], only when they have several
    filter: str = ""
    binning: int | None = None
    obj: str = ""
    camera: str = ""
    telescope: str = ""
    gain: float | None = None
    offset: float | None = None
    temp: float | None = None
    focus: float | None = None
    ra: float | None = None
    dec: float | None = None
    airmass: tuple = (None, None)
    first: datetime | None = None
    last: datetime | None = None
    longitude: float | None = None
    mobs: bool = False
    lco: tuple | None = None       # 1.4.2 (#15): (site, telescope, camera) of a Las Cumbres Observatory run
    said: str = ""                 # the lights' IMAGETYP when it is not Light (filed as lights by name and folder)
    n_flats: int = 0
    flat_dir: str = ""
    flat_focus: float | None = None
    ingested: str = ""             # the ingest log's first line, when the night folder has one
    outputs: list = field(default_factory=list)       # [Output]
    made_by: str = ""              # SHOBS-P x.y.z from a settings file
    series: list = field(default_factory=list)        # [Series] that hold this night
    note: str = ""
    size: int = 0
    extra: list = field(default_factory=list)         # [(lights folder, n)] more lights filed in this night
    extra_alike: bool = True                          # 1.4.1: those lights have this night's one exposure
    calib_dir: str = ""                               # a Calibration folder holding the flats
    problem: str = ""                                 # something on the night that could not be read
    ledger: list = field(default_factory=list)        # M4: what the user said about where results went (stored rows)
    ledger_problem: str = ""                          # the night's ledger file is there but cannot be read
    kinds_cache: tuple | None = field(default=None, repr=False, compare=False)
    fp: dict | None = None                            # 1.3.0: where the first light looked (skymap.footprint)

    @property
    def lights_dirs(self) -> list:
        return [self.lights_dir] + [e[0] for e in self.extra]

    @property
    def all_lights(self) -> int:
        return self.n_lights + sum(e[1] for e in self.extra)

    @property
    def reduced(self) -> bool:
        return any(o.files for o in self.outputs)

    @property
    def night_label(self) -> str:
        if self.night is None:
            return "no date"
        if self.last_night:                           # one lights folder holding more than one night
            return f"{ingest.night_name(self.night)}–{ingest.night_name(self.last_night)}"
        return ingest.night_name(self.night)

    @property
    def latest(self):
        return self.last_night or self.night

    @property
    def misspelled(self) -> list:
        return [o for o in self.outputs if o.misspelled]

    def source_words(self) -> str:
        if self.mobs:
            return "MicroObservatory"
        if self.lco:
            return "LCO " + lco_ingest.scope_words(self.lco)
        if self.ingested:
            return "Own (ingested)"
        return self.camera or "Filed by hand"


@dataclass
class Series:
    path: str
    star: str
    key: str
    folders: set = field(default_factory=set)         # normalised lights folders of its observations
    tails: set = field(default_factory=set)           # the ends of their paths, star down (when the library moved)
    n_nights: int = 0
    reports: list = field(default_factory=list)       # whole-series AAVSO reports (paths) found in night Outputs
    times: list = field(default_factory=list)         # times-of-extremum CSVs beside it
    mtime: float = 0.0
    root: str = ""                                    # the target folder it was found under
    bad: bool = False                                 # could not be read

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


@dataclass
class Catalogue:
    library: str
    nights: list = field(default_factory=list)
    series: list = field(default_factory=list)
    unread: list = field(default_factory=list)        # (relative folder, why)
    read_at: float = 0.0
    seconds: float = 0.0


def norm_path(p: str) -> str:
    return os.path.normpath(str(p or "").replace("\\", "/")).replace("\\", "/").rstrip("/").lower()


def path_inside(child: str, parent: str) -> bool:
    """child is parent or a folder under it, compared as norm_path writes both (forward slashes, lower case).
    1.1.0 (Fable review DATA-3): the test was norm_path(parent) + os.sep, a backslash on Windows that norm_path
    never writes, so a library night added on the Quality page was never recognized there."""
    c, p = norm_path(child), norm_path(parent).rstrip("/")
    return bool(p) and (c == p or c.startswith(p + "/"))


def tail(p: str, n: int = 3) -> str:
    """The end of a lights folder's path, from the star down (star/night/Lights), so a series still holds its nights
    when the library has moved. The star is always in it: MC/20Dec26/Lights, or 20Dec26/Defocus/Lights, alone would be
    every star's that night (1.4.1)."""
    parts = norm_path(p).split("/")
    start = max(0, len(parts) - n)
    dated = next((i for i in range(len(parts) - 1, 0, -1) if ingest.night_from_folder(parts[i]) is not None), None)
    if dated is not None:
        start = min(start, dated - 1)                 # the folder above the night: the star, or its camera folder
    if start > 0 and parts[start] in CAMERA_DIRS:
        start -= 1
    if LCO_DIR in parts[1:]:                          # 1.4.2: the star above LCO\Texas sq31\...
        start = min(start, parts.index(LCO_DIR, 1) - 1)
    return "/".join(parts[start:])


def in_lco(path: str) -> bool:
    """1.4.2 (#15): inside a star's LCO folder."""
    return LCO_DIR in norm_path(path).split("/")


def night_dir_of(folder: str) -> str:
    """The night folder of a folder of lights: the one above a Lights folder (or, for an LCO run filed by hand, above its
    "raw" folder), else the folder itself."""
    base = os.path.basename(folder)
    if _LIGHT_DIR_RX.match(base) or (base.lower() == LCO_LIGHTS and in_lco(folder)):
        return os.path.dirname(folder)
    return folder


def alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def is_fits(name: str) -> bool:
    return name.lower().endswith(ingest.FITS_EXT)


def is_output_name(name: str) -> bool:
    n = name.lower()
    return bool(_OUTPUT_RX.search(n)) and n not in SKIP_DIRS


def _listdir(p: str) -> list:
    try:
        return sorted(os.listdir(p))
    except OSError:
        return []


_OFFSET_RX = re.compile(r"(?<=\d)\s?([+-])(\d{2})(?::?(\d{2}))?$")   # as fitsinfo: '-0700', '-07:00', '-07


def obs_time(h: dict) -> tuple[datetime | None, float | None]:
    """(DATE-OBS as aware UTC, the offset in hours when a local time was given). MicroObservatory writes local time
    with its offset ('2026-10-23T23:45:36.129-0700'): that is honoured (and the night is then the offset's local
    date), as fitsinfo._parse_when does too (both give the same instant). A zero offset is UTC."""
    v = str(h.get("DATE-OBS") or h.get("DATE_OBS") or "").strip()
    m = _OFFSET_RX.search(v) if re.search(r"[T ]\d\d:\d\d", v) else None
    if m:
        hh, mm = int(m[2]), int(m[3] or 0)
        if hh > 14 or mm > 59:                        # no real offset: undated, as at ingest
            return None, None
        hours = (1 if m[1] == "+" else -1) * (hh + mm / 60)
        base = fitsinfo._parse_when(v[:m.start()])
        if base is not None:
            from datetime import timedelta
            return base - timedelta(hours=hours), (hours if hours else None)   # base was read as if UTC
    return fitsinfo.date_obs(h), None


def _light_info(path: str, in_lights_dir: bool = False) -> dict | None:
    try:
        h = fitsinfo.read_header(path)
    except (OSError, fitsinfo.BadFits, ValueError):
        return None
    kind = fitsinfo.frame_kind(h, path)
    lco = lco_ingest.scope_of(h)                      # 1.4.2 (#15)
    if lco and (kind != "light" or lco_header.is_master(h)):
        return None                                   # LCO names every frame's type: bias, flats, masters, its pixel mask
    mobs = _is_mobs(h, path)
    by_name = fitsinfo.frame_kind({}, path)          # what the file name says
    said = ""
    if kind != "light":
        if not (h.get("DATE-OBS") or h.get("DATE_OBS")):
            return None
        if kind is None and by_name in (None, "light"):
            pass                                      # no IMAGETYP (MicroObservatory, SharpCap…): a light
        elif in_lights_dir and by_name == "light":
            said = str(h.get("IMAGETYP") or "")       # 'Light_…' in a Lights folder, header says Flat/Dark
        else:
            return None
    when, offset = obs_time(h)
    lon = fitsinfo.longitude(h, path)
    if offset is not None and lon is None:
        lon = offset * 15.0                           # the offset as a 'longitude': its local date is the night
    ra, dec = fitsinfo.ra_dec(h)
    bx = fitsinfo.num(h, "XBINNING", "BINNING")
    if bx is not None and not (bx == bx and 1 <= bx <= 64):
        bx = None                                     # 'nan', 0, nonsense
    return {
        "when": when.isoformat() if when else None,
        "lon": lon,
        "exptime": fitsinfo.num(h, "EXPTIME", "EXPOSURE"),
        "filter": str(h.get("FILTER") or "").strip(),
        "binning": int(bx) if bx else None,
        "obj": str(h.get("OBJECT") or "").strip(),
        "camera": str(h.get("INSTRUME") or "").strip(),
        "telescope": str(h.get("TELESCOP") or "").strip(),
        "gain": fitsinfo.num(h, "GAIN"),
        "offset": fitsinfo.num(h, "OFFSET", "BLKLEVEL"),
        "temp": fitsinfo.num(h, "CCD-TEMP", "SET-TEMP"),
        "focus": fitsinfo.num(h, "FOCUSPOS", "FOCPOS"),
        "ra": ra, "dec": dec,
        "airmass": fitsinfo.num(h, "AIRMASS"),
        "mobs": mobs,
        "lco": list(lco) if lco else None,
        "day": str(h.get("DAY-OBS") or "") if lco else "",
        "said": said,
        "fp": _footprint(h, when, mobs),
    }


def _footprint(h: dict, when, mobs: bool):
    """1.3.0: the frame's footprint for the Sky map; an odd header never stops the read."""
    try:
        return skymap.footprint(h, when, mobs)
    except Exception as exc:                          # noqa: BLE001 - one odd header is only left off the map
        settings.log(f"sky map: no footprint for a frame ({type(exc).__name__}: {exc})")
        return None


def _is_mobs(h: dict, path: str) -> bool:
    words = " ".join(str(h.get(k) or "") for k in ("TELESCOP", "OBSERVAT", "ORIGIN", "INSTRUME", "SITENAME")).lower()
    return ("microobservatory" in words or "whipple" in words or "mobs" in words.split()
            or os.path.basename(path).upper().startswith("MOBS_"))


_CAL_NAME_RX = re.compile(r"^(master[_ -]?)?(dark|flat|bias|offset|zero)", re.I)


def light_names(names: list) -> list:
    """The FITS names in a folder that may be lights: a name that STARTS with Dark / Flat / Bias / Offset / Zero (or
    Master… of one: MasterDark.fits) is left out. Only the leading word counts, so a target's name inside a light's
    name never does (Light_Flat Galaxy_…, Light_M31_offset50_…)."""
    return [n for n in names if not _CAL_NAME_RX.match(n)]


def _first_light(folder: str, names: list, tries: int = 3) -> tuple[str, dict] | None:
    """The first light frame among names (up to tries headers) and its header facts."""
    lit = bool(_LIGHT_DIR_RX.match(os.path.basename(folder)))
    for n in names[:tries]:
        info = _light_info(os.path.join(folder, n), lit)
        if info:
            return n, info
    return None


def _last_light(folder: str, names: list, tries: int = 3) -> dict | None:
    lit = bool(_LIGHT_DIR_RX.match(os.path.basename(folder)))
    for n in reversed(names[-tries:]):
        info = _light_info(os.path.join(folder, n), lit)
        if info:
            return info
    return None


def _exposure(v) -> float | None:
    """A header's exposure as a number to show: None for 'nan', 0 or nonsense."""
    return v if isinstance(v, (int, float)) and math.isfinite(v) and v > 0 else None


def _same_exposure(a, b) -> bool:
    """The same exposure as set: some programs write the measured one (59.995, 60.004), so 1% or 0.01 s is alike."""
    if a is None or b is None:
        return a is b
    return abs(a - b) <= max(0.01 if min(a, b) >= 1 else 0.0, 0.01 * min(a, b))


def _exposures(folder: str, names: list, cancel=None, step=None) -> tuple[list, bool] | None:
    """[[exposure, how many lights], ...], the commonest first, from every light's header. Read only for a folder
    whose first and last lights differ, and once (it is kept in the cache); with it, whether every file could be
    opened: a count a drive cut short is not kept. None when called off."""
    count: dict = {}
    whole = True
    night = night_dir_of(folder)
    for i, n in enumerate(names):
        if cancel is not None and cancel.is_set():
            return None
        if step and i % 20 == 0:
            step(f"Reading the exposures of {os.path.basename(night)}: {i + 1} of {len(names)}")
        try:
            e = _exposure(fitsinfo.num(fitsinfo.read_header(os.path.join(folder, n)), "EXPTIME", "EXPOSURE"))
        except (fitsinfo.BadFits, ValueError):
            continue                                  # one damaged frame is only left out of the count
        except OSError:
            whole = False
            continue
        if e is not None:
            count[e] = count.get(e, 0) + 1
    groups: list = []                                 # alike exposures together, each named by its commonest value
    for e in sorted(count):
        if groups and _same_exposure(groups[-1][0], e):
            groups[-1].append(e)
        else:
            groups.append([e])
    got = [[min(g, key=lambda x: (-count[x], len(f"{x:g}"), x)), sum(count[x] for x in g)] for g in groups]
    return sorted(got, key=lambda x: (-x[1], x[0])), whole


def _when(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


# ---- the cache --------------------------------------------------------------------------------------------------------
def _cache_path() -> str:
    return os.path.join(settings.data_dir(), CACHE_NAME)


def _load_cache() -> dict:
    try:
        with open(_cache_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        if isinstance(got, dict) and got.get("v") == CACHE_VERSION and isinstance(got.get("lights"), dict) \
                and isinstance(got.get("series"), dict):
            return got
    except (OSError, ValueError):
        pass
    return {"v": CACHE_VERSION, "lights": {}, "series": {}}


def _stamp(p: str):
    try:
        st = os.stat(p)
        return [st.st_mtime, st.st_size]
    except OSError:
        return None


def _folder_stamp(folder: str, names: list):
    """A folder's change mark: its time, how many lights, and the first and last names with their time and size, so a
    frame replaced under the same name is noticed too."""
    st = _stamp(folder)
    if st is None or not names:
        return st
    return st + [len(names), names[0], _stamp(os.path.join(folder, names[0])), names[-1],
                 _stamp(os.path.join(folder, names[-1]))]


def _is_link(entry) -> bool:
    try:
        return entry.is_symlink() or bool(getattr(entry, "is_junction", lambda: False)())
    except OSError:
        return True


def _scan(folder: str) -> tuple[list, list]:
    """(sub-folders, files) of one folder from one directory listing; links and junctions are left out (they may
    loop back into the library)."""
    dirs, files = [], []
    try:
        with os.scandir(folder) as it:
            for e in it:
                try:
                    if _is_link(e):
                        continue
                    (dirs if e.is_dir(follow_symlinks=False) else files).append(e.name)
                except OSError:
                    continue
    except OSError:
        pass
    return sorted(dirs), sorted(files)


def walk(top: str, max_depth: int = 8):
    """Like os.walk (top down; the caller may prune dirs), but follows no links or junctions and stops max_depth
    folders down."""
    stack = [(top, 0)]
    while stack:
        root, depth = stack.pop()
        dirs, files = _scan(root)
        if depth >= max_depth:
            dirs = []
        yield root, dirs, files
        for d in reversed(dirs):
            stack.append((os.path.join(root, d), depth + 1))


# ---- reading the library ----------------------------------------------------------------------------------------------
def _lights_folders(top: str, step=None, cancel=None):
    """(folder, fits names) for every folder under top that could hold lights, skipping derived/calibration/result
    folders. Yields each folder that has FITS files in it; the caller decides if they are lights."""
    for root, dirs, files in walk(top, MAX_DEPTH + 1):
        if cancel is not None and cancel.is_set():
            return
        depth = os.path.relpath(root, top).count(os.sep) + (0 if root == top else 1)
        keep = []
        for d in sorted(dirs):
            dl = d.lower()
            if (dl in SKIP_DIRS or dl.startswith(".") or _EXOTIC_RX.search(d) or is_output_name(d)
                    or any(w in dl for w in DERIVED_WORDS)):
                continue
            keep.append(d)
        dirs[:] = keep if depth < MAX_DEPTH else []
        fits = sorted(f for f in files if is_fits(f) and not f.startswith("."))
        if fits:
            yield root, fits


class NotThere(OSError):
    pass


def read(library: str, step=None, cancel=None) -> Catalogue | None:
    """Read the whole library into a Catalogue (read-only, apart from the header cache in ~/.shobs). None when
    called off; NotThere when the library folder cannot be reached (the cache is then left as it was)."""
    import time
    t0 = time.time()
    if not library or not os.path.isdir(library):
        raise NotThere(f"{library or 'The library'} is not there (is the drive connected?)")
    cat = Catalogue(library=library)
    cache = _load_cache()
    fresh = {"v": CACHE_VERSION, "lights": {}, "series": {}}
    tops = [n for n in _listdir(library)
            if os.path.isdir(os.path.join(library, n)) and n.lower() not in ("darks", "bias")
            and n.lower() in {w.lower() for w in (*WORKS, "Unsorted")}]
    candidates = []
    for top in tops:
        for folder, fits in _lights_folders(os.path.join(library, top), cancel=cancel):
            candidates.append((top, folder, fits))
            if step and len(candidates) % 20 == 0:
                step(f"Looking through the library: {len(candidates)} folders of frames so far")
    if cancel is not None and cancel.is_set():
        return None
    failed: list = []
    for i, (top, folder, fits) in enumerate(candidates):
        if cancel is not None and cancel.is_set():
            return None
        if step:
            step(f"Reading the library: folder {i + 1} of {len(candidates)}")
        try:
            names = light_names(fits)
            if not names:
                continue
            key = norm_path(folder)
            stamp = _folder_stamp(folder, names)
            got = cache["lights"].get(key)
            if isinstance(got, dict) and got.get("stamp") == stamp and got.get("n") == len(names):
                entry = got
            else:
                entry = {"stamp": stamp, "n": len(names), "first": None, "last": None}
                first = _first_light(folder, names)
                if first:
                    entry["first"] = first[1]
                    last = _last_light(folder, names) if len(names) > 1 else first[1]
                    entry["last"] = last or first[1]
            a, b = entry.get("first"), entry.get("last")
            if a and b and "exps" not in entry and \
                    not _same_exposure(_exposure(a.get("exptime")), _exposure(b.get("exptime"))):
                try:                                  # 1.4.1: a test frame first is not the night's exposure
                    counted = _exposures(folder, names, cancel, step)
                except Exception as exc:              # noqa: BLE001 - the night is still listed, as its first light
                    settings.log(f"catalogue: could not count the exposures in {folder}: {exc!r}")
                    counted = [], False
                if counted is None:
                    return None
                kept, entry = entry, {**entry, "exps": counted[0]}
                fresh["lights"][key] = entry if counted[1] else kept     # cut short: counted again at the next read
            else:
                fresh["lights"][key] = entry
            if not entry.get("first"):
                continue
            night_dir = night_dir_of(folder)
            if len(os.path.relpath(night_dir, library).split(os.sep)) < 2:
                failed.append((os.path.relpath(folder, library),
                               "frames loose in a Work folder: file them under a target"))
                continue
            n = _night(library, top, folder, names, entry)
        except Exception as exc:                      # one odd file never stops the whole read
            settings.log(f"catalogue: could not read {folder}: {exc!r}")
            failed.append((os.path.relpath(folder, library), f"could not be read ({type(exc).__name__})"))
            continue
        if n is not None:
            cat.nights.append(n)
    cat.nights = _merge(cat.nights, library)
    _series(cat, cache, fresh, step, cancel)
    folders = {norm_path(n.folder) for n in cat.nights}
    sizes = cache.get("sizes") if isinstance(cache.get("sizes"), dict) else {}
    meta = cache.get("meta") if isinstance(cache.get("meta"), dict) else {}
    fresh["sizes"], fresh["meta"] = {}, {}
    for i, n in enumerate(cat.nights):
        if cancel is not None and cancel.is_set():
            return None
        if step:
            step(f"Reading each night's results: {i + 1} of {len(cat.nights)}")
        try:
            _outputs_and_more(n, folders - {norm_path(n.folder)}, sizes, fresh["sizes"], meta, fresh["meta"])
        except Exception as exc:
            settings.log(f"catalogue: could not read the results of {n.folder}: {exc!r}")
            n.problem = f"its results could not be read ({type(exc).__name__})"
    _unread(cat, tops)
    cat.unread.extend(_other_tops(library))
    cat.unread.extend(failed)
    _whole_series_reports(cat)
    if tops:                                          # nothing found at all (a wrong folder): keep the old cache
        try:
            settings.write_json(_cache_path(), fresh)
        except OSError:
            pass
    cat.nights.sort(key=lambda n: (n.night or date.min, n.target.lower()), reverse=True)
    cat.read_at = time.time()
    cat.seconds = cat.read_at - t0
    return cat


def _night(library: str, top: str, folder: str, fits: list, entry: dict) -> Night | None:
    f, last = entry["first"], entry.get("last") or entry["first"]
    exps = entry.get("exps") or []
    night_dir = night_dir_of(folder)
    rel = os.path.relpath(night_dir, library)
    parts = _star_parts(rel)
    when, wlast = _when(f.get("when")), _when(last.get("when"))
    lon = f.get("lon")
    lco = tuple(f["lco"]) if f.get("lco") else None
    night_of = (lambda t, x: lco_ingest.night_of({"DAY-OBS": f.get("day")}, t, x)) if lco else ingest.night_of
    try:
        night = night_of(when, lon)
    except (OverflowError, ValueError, OSError):
        night, when = None, None
    try:
        last_night = night_of(wlast, lon) if wlast else None
    except (OverflowError, ValueError, OSError):
        last_night, wlast = None, None
    if night is None:
        night = ingest.night_from_folder(parts[-1])
    if night is None:
        return None                                   # no date in its lights: listed as not read
    if len(parts) == 1:
        return None                                   # frames loose in a Work folder itself: listed as not read
    if lco and _lco_parts(rel):
        target = parts[1]                             # LCO's own names for it (TOI-1469 for HD219134) never count
    elif len(parts) == 2:
        target = _strip_date(parts[1])
    elif len(parts) >= 3 and ingest.night_from_folder(parts[-1]) is not None:
        target = parts[-2]
    else:
        target = f.get("obj") or _name_from_folders(parts)
    n = Night(folder=night_dir, lights_dir=folder, rel=rel, work=top, target=target,
              key=ingest.norm_name(target), night=night,
              last_night=last_night if last_night and last_night != night else None,
              n_lights=entry["n"], exptime=exps[0][0] if exps else _exposure(f.get("exptime")),
              exposures=exps if len(exps) > 1 else [], filter=f.get("filter", ""), binning=f.get("binning"),
              obj=f.get("obj", ""), camera=f.get("camera", ""), telescope=f.get("telescope", ""),
              gain=f.get("gain"), offset=f.get("offset"), temp=f.get("temp"), focus=f.get("focus"),
              ra=f.get("ra"), dec=f.get("dec"), airmass=(f.get("airmass"), last.get("airmass")),
              first=when, last=wlast, longitude=lon, mobs=bool(f.get("mobs")), lco=lco, said=f.get("said", ""),
              fp=f.get("fp") if isinstance(f.get("fp"), dict) else None)
    return n


def _star_parts(rel: str) -> list:
    """A night folder's path inside the library, without a camera folder right under the star's (CAMERA_DIRS):
    Variables\\HD219134\\MC\\10Nov26 is HD219134's night, and Variables\\BL Cam\\MC holds BL Cam's lights as BL Cam did.
    Nowhere else: a folder right in a Work folder is a target whatever its name (Variables\\MC)."""
    parts = rel.split(os.sep)
    if _lco_parts(rel):                               # 1.4.2 (#15): nor without LCO and the telescope's folder
        return parts[:2] + parts[4:]
    return parts[:2] + parts[3:] if len(parts) > 2 and parts[2].lower() in CAMERA_DIRS else parts


def _lco_parts(rel: str) -> bool:
    parts = rel.split(os.sep)
    return len(parts) > 2 and parts[2].lower() == LCO_DIR


def _name_from_folders(parts: list) -> str:
    """No OBJECT: the nearest folder name that is not a filter letter or a lights folder, its date dropped
    ('tcrb_20250603\\V' → 'tcrb')."""
    for p in reversed(parts[1:]):
        if len(p) <= 2 or _LIGHT_DIR_RX.match(p):
            continue
        return _strip_date(p)
    return parts[-1]


def _strip_date(name: str) -> str:
    """'TrES-1b_20250611' → 'TrES-1b', 'HD-219134_2026-10-08' → 'HD-219134'."""
    return re.sub(r"[_\s-]*(\d{8}|\d{4}-\d{2}-\d{2})$", "", name) or name


def is_real_night(n: Night) -> bool:
    """A night folder in its own right: its name is a date (10Nov26, '15Nov26 MOBS (Joanna)'), or its lights sit in a
    Lights/Science folder right under it. Such a night is never folded into another one."""
    return (ingest.night_from_folder(os.path.basename(n.folder)) is not None
            or (norm_path(os.path.dirname(n.lights_dir)) == norm_path(n.folder)
                and bool(_LIGHT_DIR_RX.match(os.path.basename(n.lights_dir)))))


def _dated(n: Night) -> bool:
    return ingest.night_from_folder(os.path.basename(n.folder)) is not None


def can_host(n: Night, guest: Night | None = None) -> bool:
    """May take in lights filed below it: a real night folder, or a loose-frames night folder deeper than a target
    folder (Matthew Garrod\\Qatar-1b_20250621) that holds no dated night folders and at least as many lights as
    the guest (a stray frame never takes in a night). Never a Work or target folder."""
    if is_real_night(n):
        return True
    if len(_star_parts(n.rel)) < 3:                   # 1.4.1: a star's camera folder is no night folder either
        return False
    if guest is not None and guest.n_lights > n.n_lights:
        return False
    return not any(ingest.night_from_folder(d) for d in _listdir(n.folder) if os.path.isdir(os.path.join(n.folder, d)))


def _merge(nights: list, library: str = "") -> list:
    """Lights folders inside one night folder are one night: a second Lights folder ('Lights post-flip'), and
    lights filed in a sub-folder of the night ('Defocus Test\\HD219134-150', 'bad') are kept as its extra lights.
    Only a real night folder takes in another's lights, and a real night folder is never taken in: a stray frame left
    in a target folder stays a stray, beside the night it was shot on."""
    nights.sort(key=lambda n: (norm_path(n.folder).count("/"), -n.n_lights))
    out: list = []
    by_folder: dict = {}
    for n in nights:
        f = norm_path(n.folder)
        host = by_folder.get(f)
        if host is not None:                          # the same night folder: a second Lights folder
            host.extra.append((n.lights_dir, n.n_lights))
            host.extra_alike = host.extra_alike and not n.exposures and _same_exposure(n.exptime, host.exptime)
            continue
        q = f
        while "/" in q and host is None:
            q = q.rsplit("/", 1)[0]
            host = by_folder.get(q)
        if host is not None and host.night == n.night and can_host(host, n) and (
                not is_real_night(n) or (_dated(host) and not _dated(n))):
            host.extra.append((n.lights_dir, n.n_lights))
            host.extra_alike = host.extra_alike and not n.exposures and _same_exposure(n.exptime, host.exptime)
            continue
        by_folder[f] = n
        out.append(n)
    return out


def _outputs_and_more(n: Night, others: set, sizes: dict | None = None, fresh_sizes: dict | None = None,
                      meta: dict | None = None, fresh_meta: dict | None = None) -> None:
    """Flats, results folders, the ingest log, the note and the size of one night (light reads only). The flats'
    focus and the SHOBS-P version are kept with the folders' change times (meta), so they are read once."""
    names = _listdir(n.folder)
    meta = meta if meta is not None else {}
    fresh_meta = fresh_meta if fresh_meta is not None else {}
    for d in names:
        p = os.path.join(n.folder, d)
        if not os.path.isdir(p):
            continue
        dl = d.lower()
        calib = dl.startswith("calibration")
        by_hand = bool(n.lco) and dl.startswith("raw_flat") and "dusk" not in dl    # 1.4.2: an LCO run filed by hand
        if (dl in FLAT_DIR_NAMES or calib or by_hand) and not n.flat_dir:
            fl = [x for x in _listdir(p) if is_fits(x) and (not calib or "flat" in x.lower())]
            if calib and not fl:
                continue
            n.flat_dir, n.n_flats = p, len(fl)
        elif (is_output_name(d) or _EXOTIC_RX.search(d)) and p != n.lights_dir:
            files = []
            for root, dirs, fs in walk(p, 6):
                dirs[:] = [x for x in dirs if x.lower() not in ("working_artifacts", "temp")]
                for x in fs:
                    if x.lower() in JUNK_FILES:
                        continue
                    files.append(os.path.relpath(os.path.join(root, x), p))
            n.outputs.append(Output(folder=p, files=sorted(files), misspelled="ouput" in dl))
    if "ingest_log.txt" in names:
        try:
            with open(os.path.join(n.folder, "ingest_log.txt"), encoding="utf-8", errors="replace") as fh:
                n.ingested = fh.readline().strip()
        except OSError:
            pass
    n.note = read_note(n.folder)
    n.ledger, n.ledger_problem = [], ""
    if any(x.lower() == ledger.LEDGER_FILE for x in names):
        try:
            n.ledger = ledger.read(n.folder)
        except ledger.Unreadable as exc:
            n.ledger_problem = str(exc)
    key = norm_path(n.folder)
    stamp = [_stamp(n.flat_dir) if n.flat_dir else None] + [_stamp(o.folder) for o in n.outputs] + \
        [len(o.files) for o in n.outputs]
    got = meta.get(key)
    if isinstance(got, dict) and got.get("stamp") == stamp:
        n.flat_focus, n.made_by = got.get("flat_focus"), got.get("made_by") or ""
    else:
        if n.flat_dir and n.n_flats:
            fl = [x for x in _listdir(n.flat_dir) if is_fits(x)]
            fl = [x for x in fl if "flat" in x.lower()] or fl
            try:
                n.flat_focus = fitsinfo.num(fitsinfo.read_header(os.path.join(n.flat_dir, fl[0])), "FOCUSPOS",
                                            "FOCPOS")
            except (OSError, fitsinfo.BadFits, ValueError, IndexError):
                pass
        n.made_by = _made_by(n)
    fresh_meta[key] = {"stamp": stamp, "flat_focus": n.flat_focus, "made_by": n.made_by}
    n.size = _size(n, others, sizes if sizes is not None else {}, fresh_sizes if fresh_sizes is not None else {})


def _made_by(n: Night) -> str:
    """The newest SHOBS-P version named in a settings file in the night's results."""
    best = ""
    for o in n.outputs:
        for rel in o.files:
            if not rel.lower().endswith("_settings.txt"):
                continue
            try:
                with open(os.path.join(o.folder, rel), encoding="utf-8", errors="replace") as fh:
                    line = fh.readline()
            except OSError:
                continue
            m = re.match(r"\s*(SHOBS-P\s+\d+(?:\.\d+)+)", line)
            if m and _ver(m[1]) > _ver(best):
                best = m[1]
    return best


def _ver(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", s or ""))


def _size(n: Night, others: set, sizes: dict, fresh: dict) -> int:
    """Bytes in the night folder; a hand-filed target folder that is also a night leaves out the other nights filed
    below it. A folder's own total and its sub-folders are kept with its change time: an unchanged folder (adding,
    removing or renaming anything changes it) is not listed again, only looked at."""
    total = 0
    stack = [n.folder]
    while stack:
        root = stack.pop()
        key = norm_path(root)
        if key in others:
            continue
        st = _stamp(root)
        got = sizes.get(key)
        if isinstance(got, list) and len(got) == 3 and st and got[0] == st[0] and isinstance(got[2], list):
            here, subs = got[1], got[2]
        else:
            subs, files = _scan(root)
            here = 0
            for f in files:
                try:
                    here += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        if st:
            fresh[key] = [st[0], here, subs]
        total += here
        stack.extend(os.path.join(root, d) for d in subs)
    return total


def _unread(cat: Catalogue, tops: list) -> None:
    """Folders in the library that hold no night: target folders with none, and a target folder's own sub-folders
    (and those of its camera folder, 1.4.1) that are neither a night, results, a series folder nor calibration."""
    nights = [norm_path(n.folder) for n in cat.nights] + [norm_path(n.lights_dir) for n in cat.nights]

    def holds_night(p: str) -> bool:
        q = norm_path(p)
        return any(x == q or x.startswith(q + "/") for x in nights)

    for top in tops:
        tdir = os.path.join(cat.library, top)
        for t in _listdir(tdir):
            tp = os.path.join(tdir, t)
            if not os.path.isdir(tp) or t.startswith((".", "_")):
                continue
            if not holds_night(tp):
                cat.unread.append((os.path.relpath(tp, cat.library), _why_unread(tp)))
                continue
            subs = []
            for s in _listdir(tp):
                sp = os.path.join(tp, s)
                subs.append((s, sp))
                if s.lower() in CAMERA_DIRS and os.path.isdir(sp) and holds_night(sp):
                    subs += [(x, os.path.join(sp, x)) for x in _listdir(sp)]
            for s, sp in subs:
                sl = s.lower()
                if (not os.path.isdir(sp) or s.startswith((".", "_")) or holds_night(sp) or sl in SKIP_DIRS
                        or "series" in sl or _EXOTIC_RX.search(s)):
                    continue
                if is_output_name(s):
                    if "ouput" in sl and not any(norm_path(sp) == norm_path(o.folder) for n in cat.nights
                                                 for o in n.outputs):
                        cat.unread.append((os.path.relpath(sp, cat.library), "a results folder spelled 'Ouput'"))
                    continue
                if any(x.lower().endswith(".cvseries") for x in _listdir(sp)):
                    continue
                cat.unread.append((os.path.relpath(sp, cat.library), _why_unread(sp)))


OTHER_TOP = "not under Exoplanet, Variables, Discovery or Unsorted, where SHOBS-DATA reads nights"
_SYSTEM_TOPS = {"$recycle.bin", "system volume information", "recycler", "lost+found", "config.msi"}


def _other_tops(library: str) -> list:
    """1.1.0 (Fable review DATA-9): the library's other top folders (Comets, an observer's own folder…) were left out
    with no word. They are named, unread, so a user pointing SHOBS-DATA at an existing library sees why part of it
    is missing. Not walked (a data drive's root can hold anything): named only."""
    known = {w.lower() for w in (*WORKS, "Unsorted", "Darks", "Bias")}
    out = []
    for n in _listdir(library):
        if (n.lower() in known or n.lower() in _SYSTEM_TOPS or n.startswith((".", "_", "$"))
                or not os.path.isdir(os.path.join(library, n))):
            continue
        out.append((n, OTHER_TOP))
    return out


def _why_unread(p: str) -> str:
    any_fits = gz = False
    for root, dirs, files in walk(p):
        if any(is_fits(f) for f in files):
            any_fits = True
        if any(f.lower().endswith((".fits.gz", ".fit.gz", ".fts.gz")) for f in files):
            gz = True
        if any_fits and gz:
            break
    if gz:
        return "frames still zipped (.gz)"
    if not any_fits:
        return "no frames in it"
    return "no lights with a date in them"


# ---- series -----------------------------------------------------------------------------------------------------------
def _series(cat: Catalogue, cache: dict, fresh: dict, step=None, cancel=None) -> None:
    """Every SHOBS-P series file under the target folders of the nights found, and which nights each holds."""
    roots = set()
    for n in cat.nights:
        roots.add(target_root(cat.library, n))
    files = []
    for r in sorted(roots):
        for root, dirs, fs in walk(r, 6):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not _EXOTIC_RX.search(d)
                       and d.lower() not in LIGHT_DIR_NAMES]
            for f in fs:
                stem, ext = os.path.splitext(f)
                if ext.lower() == ".cvseries" and not _SERIES_COPY_RX.search(stem):
                    files.append((os.path.join(root, f), r))
    for i, (p, troot) in enumerate(sorted(set(files))):
        if cancel is not None and cancel.is_set():
            return
        if step:
            step(f"Reading the series files: {i + 1} of {len(files)}")
        key = norm_path(p)
        stamp = _stamp(p)
        got = cache["series"].get(key)
        if isinstance(got, dict) and got.get("stamp") == stamp:
            entry = got
        else:
            entry = {"stamp": stamp, "star": "", "folders": []}
            try:
                with open(p, encoding="utf-8-sig") as fh:
                    d = json.load(fh)
                if not isinstance(d, dict):
                    raise TypeError("not a series file")
                meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
                entry["star"] = str(meta.get("star_id") or "")
                fl = set()
                for o in d.get("observations") or []:
                    path = str(o.get("path") or "") if isinstance(o, dict) else ""
                    if path:
                        fl.add(norm_path(os.path.dirname(path.replace("\\", "/"))))
                entry["folders"] = sorted(fl)
            except (OSError, ValueError, AttributeError, TypeError):
                entry["bad"] = True
                settings.log(f"catalogue: could not read the series file {p}")
        fresh["series"][key] = entry
        s = Series(path=p, star=entry.get("star") or os.path.splitext(os.path.basename(p))[0],
                   key=ingest.norm_name(entry.get("star") or ""), folders=set(entry.get("folders") or []),
                   root=troot, bad=bool(entry.get("bad")))
        s.tails = {tail(x) for x in s.folders}
        sdir = os.path.dirname(p)
        s.times = [os.path.join(sdir, x) for x in _listdir(sdir) if _TIMES_RX.search(x) and not _TIMES_COPY_RX.search(x)]
        cat.series.append(s)
    for n in cat.nights:
        for d in n.lights_dirs:
            lk, lt = norm_path(d), tail(d)
            for s in cat.series:
                if s in n.series:
                    continue
                if lk in s.folders or lt in s.tails or any(x.startswith(lk + "/") for x in s.folders):
                    n.series.append(s)
    for s in cat.series:
        s.n_nights = sum(1 for n in cat.nights if s in n.series)
        try:
            s.mtime = os.path.getmtime(s.path)
        except OSError:
            s.mtime = 0.0
    for n in cat.nights:                              # the series holding most nights first (the main one)
        n.series.sort(key=lambda s: (-s.n_nights, -s.mtime, s.name.lower()))


def target_root(library: str, n: Night) -> str:
    """The target folder a night is filed under (Work\\Target), or the night folder when it is right in a Work
    folder."""
    parts = n.rel.split(os.sep)
    return os.path.join(library, *parts[:2]) if len(parts) >= 2 else n.folder


def _whole_series_reports(cat: Catalogue) -> None:
    """A report in a night's Output that spans nights (AAVSO_…_26-SEP-2026_to_14-NOV-2026_…) belongs with the series
    of that night (when there is one)."""
    for n in cat.nights:
        for o in n.outputs:
            for rel in o.files:
                b = os.path.basename(rel)
                if b.upper().startswith("AAVSO_") and b.lower().endswith(".txt") and "_settings" not in b.lower() \
                        and is_whole_series(b):
                    for s in n.series:
                        p = os.path.join(o.folder, rel)
                        if p not in s.reports:
                            s.reports.append(p)
    for s in cat.series:
        s.reports.sort(key=lambda r: (_span_end(os.path.basename(r)), r))


def is_whole_series(name: str) -> bool:
    """A report named for a span of more than two nights (a one-night 'to' report spans two dates)."""
    m = _SPAN_RX.search(name)
    if not m:
        return False
    try:
        a = datetime.strptime(m[1].title(), "%d-%b-%Y")
        b = datetime.strptime(m[2].title(), "%d-%b-%Y")
    except ValueError:
        return False
    return (b - a).days > 1


def span_words(name: str) -> str:
    m = _SPAN_RX.search(name)
    if not m:
        return ""
    try:
        a = datetime.strptime(m[1].title(), "%d-%b-%Y")
        b = datetime.strptime(m[2].title(), "%d-%b-%Y")
    except ValueError:
        return ""
    return f"{a.day}{ingest.MON[a.month - 1]}–{b.day}{ingest.MON[b.month - 1]}"


# ---- what a night's results are --------------------------------------------------------------------------------------
KIND_ORDER = ("AAVSO report", "ExoFOP package", "ExoClock file", "transit fit", "light curve", "times of extremum",
              "field image", "suspects", "EXOTIC run", "other files")


def result_kinds(n: Night) -> dict:
    """{kind: [paths]} for the night's own results (whole-series reports left out: they go with the series). Worked
    out once per night per read (the list asks for it several times per fill)."""
    key = (id(n.outputs), sum(len(o.files) for o in n.outputs), len(n.series))
    if n.kinds_cache is not None and n.kinds_cache[0] == key:
        return n.kinds_cache[1]
    got = _result_kinds(n)
    n.kinds_cache = (key, got)
    return got


def _result_kinds(n: Night) -> dict:
    out: dict = {}
    for o in n.outputs:
        if _EXOTIC_RX.search(o.name):
            out.setdefault("EXOTIC run", []).append(o.folder)
            continue
        seen_exotic = set()
        for rel in o.files:
            p = os.path.join(o.folder, rel)
            parts = rel.replace("\\", "/").split("/")
            b = parts[-1]
            bl = b.lower()
            ex = next((x for x in parts[:-1] if _EXOTIC_RX.search(x)), None)
            if ex:
                if ex not in seen_exotic:
                    seen_exotic.add(ex)
                    out.setdefault("EXOTIC run", []).append(os.path.join(o.folder, *parts[:parts.index(ex) + 1]))
                continue
            pkg_at = next((i for i, x in enumerate(parts[:-1]) if x.lower().startswith("exofop_")
                           or "_jaba_" in x.lower()), None)
            if pkg_at is not None or bl.startswith("exofop_") or _PKG_ZIP_RX.search(bl):
                # a package folder counts once, even inside a re-run's folder; a zip counts as itself; loose
                # ExoFOP_ files in a sub-folder count as that folder's one package
                if pkg_at is not None:
                    key = os.path.join(*parts[:pkg_at + 1])
                elif _PKG_ZIP_RX.search(bl):
                    key = os.path.join(*parts)
                else:
                    key = parts[0]
                lst = out.setdefault("ExoFOP package", [])
                q = os.path.join(o.folder, key)
                if q not in lst:
                    lst.append(q)
                continue
            if len(parts) > 1:
                continue                               # other sub-folder contents: counted by their folder
            if bl.startswith("aavso_") and bl.endswith(".txt"):
                if "_settings" in bl:
                    continue
                if is_whole_series(b) and n.series:
                    continue
                out.setdefault("AAVSO report", []).append(p)
            elif bl.startswith("exoclock_"):
                if "info" in bl:
                    continue
                out.setdefault("ExoClock file", []).append(p)
            elif "transit" in bl or bl.endswith("_fit.txt"):
                out.setdefault("transit fit", []).append(p)
            elif "lightcurve" in bl or "_hjd_" in bl or "light_curve" in bl:
                out.setdefault("light curve", []).append(p)
            elif "times_of_extremum" in bl:
                out.setdefault("times of extremum", []).append(p)
            elif "field" in bl and bl.endswith(".png"):
                out.setdefault("field image", []).append(p)
            elif "suspects" in bl:
                out.setdefault("suspects", []).append(p)
            else:
                out.setdefault("other files", []).append(p)
    pk = out.get("ExoFOP package")
    if pk:                                          # X.zip and the X folder it unzips to are one package (the zip)
        zips = {norm_path(p[:-4]) for p in pk if p.lower().endswith(".zip")}
        out["ExoFOP package"] = [p for p in pk if p.lower().endswith(".zip") or norm_path(p) not in zips]
    return {k: out[k] for k in KIND_ORDER if k in out}


def results_words(n: Night, short: bool = True) -> str:
    """'AAVSO report, ExoFOP package, transit fit' (+ 'whole-series report, listed with the series')."""
    kinds = result_kinds(n)
    words = []
    for k, v in kinds.items():
        if k == "other files" and short:
            continue
        words.append(k if len(v) == 1 or k in ("light curve", "field image", "other files", "transit fit")
                     else f"{len(v)} {k}s" if not k.endswith("s") else f"{len(v)} {k}")
    has_series_report = any(is_whole_series(os.path.basename(r)) for o in n.outputs for r in o.files
                            if os.path.basename(r).upper().startswith("AAVSO_")) and n.series
    if has_series_report:
        words.append("plus a whole-series report, listed with the series")
    if not words:
        if n.misspelled:
            return f"⚠ A folder named {n.misspelled[0].name} (not Output)" + ("" if n.reduced else ", empty")
        if n.reduced:
            return "other files only"
        return "—" if not n.outputs else "— (Output is empty)"
    s = ", ".join(words)
    if n.misspelled:
        bad = max(n.misspelled, key=lambda o: len(o.files))
        s = f"⚠ In a folder named {bad.name}, not Output: " + s
    return s


def series_words(n: Night) -> str:
    """The main series (holding most nights) and how many other series files also hold the night."""
    if not n.series:
        return "—"
    more = len(n.series) - 1
    return "✓ " + n.series[0].name + (f" (+{more} more)" if more else "")


def size_words(b: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024 or unit == "TB":
            return f"{b:.0f} {unit}" if unit in ("B", "KB") or b >= 100 else f"{b:.1f} {unit}"
        b /= 1024
    return ""


def lights_words(n: Night) -> str:
    e, more = n.exptime, sum(x[1] for x in n.extra)
    if n.exposures:                                   # 1.4.1: '361 × 120 s' was said of 360 × 60 s and a test frame
        most = f"mostly {e:g} s" if 2 * n.exposures[0][1] > n.n_lights else "mixed exposures"
        return f"{n.n_lights}, {most}" + (f" (+ {more})" if more else "")
    if more and not n.extra_alike:                    # the lights filed inside have exposures of their own
        return f"{n.n_lights}" + ("" if e is None else f" × {e:g} s") + f" (+ {more})"
    count = f"{n.n_lights}" + (f" + {more}" if more else "")
    return count if e is None else f"{count} × {e:g} s"


def exposure_words(n: Night) -> str:
    """The night page's list of a mixed night's exposures: '360 × 60 s, 1 × 120 s'; '' when they are all alike."""
    more = len(n.exposures) - 6
    return ", ".join(f"{k} × {e:g} s" for e, k in n.exposures[:6]) + (f" and {more} more" if more > 0 else "")


# ---- finding and grouping -------------------------------------------------------------------------------------------
def parse_day(text: str) -> date | None:
    """'1Dec26', '1 Dec 2026', '2026-12-01' → a date ("" or not a date → None)."""
    s = str(text or "").strip()
    if not s:
        return None
    d = ingest.night_from_folder(s)
    if d:
        return d
    for fmt in ("%d %b %Y", "%d %B %Y", "%d%b%Y", "%b %d %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def day_problem(text: str) -> str:
    if str(text or "").strip() and parse_day(text) is None:
        return f"'{text.strip()}' is not a date: type it like 1Dec26 or 2026-12-01."
    return ""


def matches(n: Night, find: str) -> bool:
    """A star's name with spaces and capitals ignored (HD219134 = HD 219134), any part of a folder name, or the
    night's note."""
    q = str(find or "").strip()
    if not q:
        return True
    qa = alnum(q)
    if qa and (qa in alnum(n.target) or qa in alnum(n.obj)):
        return True
    qk = ingest.norm_name(q)                          # 'HD 219134 b' = HD219134
    if qk and n.key and (qk == n.key or (len(qk) >= 3 and qk in n.key)):
        return True
    rels = [n.rel] + [os.path.relpath(d, n.folder) for d, _c in n.extra]
    for rel in rels:
        if q.lower() in rel.lower():
            return True
        if qa and any(qa in alnum(part) for part in re.split(r"[\\/]", rel)):
            return True
    if qa and n.night and qa in alnum(n.night_label):          # '24Oct26' finds a folder running 19-24 Oct
        return True
    return bool(q.lower() in n.note.lower())


def select(cat: Catalogue, find: str = "", work: str = "All", start: date | None = None, end: date | None = None,
           results: str = "Any") -> list:
    out = []
    for n in cat.nights:
        if work != "All":
            if work == "Unsorted":
                if n.work in WORKS:
                    continue
            elif n.work.lower() != work.lower():
                continue
        if start and (n.night is None or n.latest < start):
            continue
        if end and (n.night is None or n.night > end):
            continue
        if results == "Reduced" and not n.reduced:
            continue
        if results == "Not reduced" and n.reduced:
            continue
        if results.startswith("Pending") and not is_pending(n):
            continue
        if not matches(n, find):
            continue
        out.append(n)
    return out


# ---- the ledger (M4) ------------------------------------------------------------------------------------------------
RESULTS_CHOICES = ("Any", "Reduced", "Not reduced", "Pending (not sent yet)")


def ledger_rows(n: Night) -> list:
    """The night's ledger as shown on its page: a row per result usually sent, plus the rows the user added."""
    return ledger.rows(n.folder, result_kinds(n), n.ledger, n.work)


def is_pending(n: Night) -> bool:
    """Something made and not sent yet. A night whose ledger file can't be read is not counted (its page says so)."""
    return not n.ledger_problem and any(r.status == ledger.PENDING for r in ledger_rows(n))


def sent_words(n: Night) -> str:
    if n.ledger_problem:
        return "⚠ ledger file unreadable"
    return ledger.sent_words(ledger_rows(n))


def by_night(nights: list) -> list:
    """[(date, [Night])] newest first."""
    groups: dict = {}
    for n in nights:
        groups.setdefault(n.night, []).append(n)
    return sorted(groups.items(), key=lambda kv: kv[0] or date.min, reverse=True)


def by_target(nights: list) -> list:
    """[(key, display name, [Night])], the star with the newest night first; each star's nights newest first."""
    groups: dict = {}
    for n in nights:
        groups.setdefault(n.key or alnum(n.target), []).append(n)
    out = []
    for k, ns in groups.items():
        ns.sort(key=lambda n: n.night or date.min, reverse=True)
        names: dict = {}
        for n in ns:
            names[n.target] = names.get(n.target, 0) + 1
        name = max(names, key=lambda x: (names[x], " " in x, x))
        out.append((k, name, ns))
    out.sort(key=lambda g: (max((n.latest or date.min) for n in g[2]), g[1].lower()), reverse=True)
    return out


def ago_words(d: date | None, today: date | None = None) -> str:
    if d is None:
        return ""
    today = today or date.today()
    days = (today - d).days
    if days <= 0:
        return "tonight" if days == 0 else "in the future"
    if days == 1:
        return "1 day ago"
    if days < 60:
        return f"{days} days ago"
    if days < 730:
        return f"{days // 30} months ago"
    return f"{days // 365} years ago"


def night_head(d: date | None, nights: list) -> str:
    if d is None:
        return "No date"
    nxt = date.fromordinal(d.toordinal() + 1)
    if nxt.month == d.month:
        span = f"{d.day}–{nxt.day} {ingest.MON[d.month - 1]} {d.year}"
    elif nxt.year == d.year:
        span = f"{d.day} {ingest.MON[d.month - 1]}–{nxt.day} {ingest.MON[nxt.month - 1]} {d.year}"
    else:
        span = f"{d.day} {ingest.MON[d.month - 1]} {d.year}–{nxt.day} {ingest.MON[nxt.month - 1]} {nxt.year}"
    targets = len({n.key for n in nights})
    lights = sum(n.all_lights for n in nights)
    mobs = sum(1 for n in nights if n.mobs)
    extra = f", {mobs} from MicroObservatory" if mobs else ""
    return (f"Night of {span} ({ingest.night_name(d)}) · {ingest.nof(targets, 'target')}{extra} · "
            f"{lights} lights · {size_words(sum(n.size for n in nights))}")


def target_head(name: str, nights: list, cat: Catalogue | None = None, today: date | None = None) -> str:
    works = sorted({n.work for n in nights})
    red = sum(1 for n in nights if n.reduced)
    dated = [n.night for n in nights if n.night]
    first, last = (min(dated), max(n.latest for n in nights if n.night)) if dated else (None, None)
    mobs = sum(1 for n in nights if n.mobs)
    extra = f", {mobs} from MicroObservatory" if mobs else ""
    s = f"{name} · {' / '.join(works)} · {ingest.nof(len(nights), 'night')}{extra} ({red} reduced)"
    if first and first != last:
        s += f" · first {ingest.night_name(first)}"
    if last:
        s += f" · last {ingest.night_name(last)}, {ago_words(last, today)}"
    return s


def target_series(nights: list) -> list:
    out = []
    for n in nights:
        for s in n.series:
            if s not in out:
                out.append(s)
    return out


def series_line(nights: list, cat: Catalogue) -> str:
    """'Series: X.cvseries (6 of the 7 nights; 12Nov26 is in no series) · whole-series AAVSO report …'"""
    ss = sorted(target_series(nights), key=lambda s: (-s.n_nights, -s.mtime, s.name.lower()))
    roots = {norm_path(target_root(cat.library, n)) for n in nights}
    key = nights[0].key if nights else ""
    loose = [s for s in cat.series if s not in ss and not s.n_nights and
             (norm_path(s.root) in roots or (s.key and s.key == key))]
    if not ss and not loose:
        return ""
    bits = []
    for s in ss:
        held = sum(1 for n in nights if s in n.series)
        bits.append(f"{s.name} in {os.path.basename(os.path.dirname(s.path))} ({held} of the {len(nights)} nights)")
    outside = [n for n in nights if not n.series]
    if len(bits) > 2:
        bits = bits[:1] + [f"{len(bits) - 1} other series files ({', '.join(s.name for s in ss[1:4])}"
                           f"{' …' if len(ss) > 4 else ''})"]
    line = "Series: " + "; ".join(bits) if bits else ""
    if ss and outside:
        names = ", ".join(n.night_label for n in outside[:4]) + (" …" if len(outside) > 4 else "")
        line += f" · not in any series: {names}"
    reps = [r for s in ss for r in s.reports]
    if reps:
        newest = max(reps, key=lambda r: _span_end(os.path.basename(r)))
        night_dir = os.path.basename(os.path.dirname(os.path.dirname(newest)))
        line += f" · whole-series AAVSO report {span_words(os.path.basename(newest))} (in {night_dir}\\" \
                f"{os.path.basename(os.path.dirname(newest))})"
    times = [t for s in ss for t in s.times]
    if times:
        line += " · times-of-extremum CSV"
    for s in loose:
        line += f"{' · ' if line else ''}series file {s.name} " + \
            ("could not be read" if s.bad else "holds no night found here")
    return line


def _span_end(name: str):
    m = _SPAN_RX.search(name)
    if not m:
        return datetime.min
    try:
        return datetime.strptime(m[2].title(), "%d-%b-%Y")
    except ValueError:
        return datetime.min


# ---- links: show where a thing is (John, 2 Dec: open its location, never the file itself) ----------------------------
def reveal_command(path: str) -> list | str | None:
    """The command that shows path in the file manager: a folder opened, a file's folder opened with the file
    selected. Never opens the file itself: on Windows anything that is not a folder goes by /select. Explorer reads
    its own command line and splits it at commas, so the path is always in quotes (a list would quote it only when
    it has a space)."""
    p = os.path.normpath(path)
    is_dir = os.path.isdir(p)
    if sys.platform == "win32":
        p = p.replace('"', "")
        return f'explorer "{p}"' if is_dir else f'explorer /select,"{p}"'
    if sys.platform == "darwin":
        return ["open", p] if is_dir else ["open", "-R", p]
    return ["xdg-open", p if is_dir else os.path.dirname(p)]


def reveal(path: str) -> bool:
    import subprocess
    cmd = reveal_command(path)
    if not cmd or not os.path.exists(path):
        return False
    try:
        subprocess.Popen(cmd)
        return True
    except OSError:
        return False


# ---- the note, the rename, the export ---------------------------------------------------------------------------------
def read_note(folder: str) -> str:
    """The night's note (UTF-8, or the Windows code page for a note typed in Notepad long ago)."""
    p = os.path.join(folder, NOTE_FILE)
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(p, encoding=enc) as fh:
                return fh.read().strip()
        except UnicodeDecodeError:
            continue
        except OSError:
            return ""
    return ""


def write_note(folder: str, text: str) -> None:
    """Write (or, for an empty note, remove) the night's note file, whole or not at all."""
    p = os.path.join(folder, NOTE_FILE)
    text = (text or "").strip()
    if not text:
        if os.path.exists(p):
            os.remove(p)
        return
    tmp = f"{p}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def fixed_name(name: str) -> str:
    return re.sub(r"ouput", lambda m: "Output" if m[0][0] == "O" else "output", name, flags=re.I)


def rename_problem(o: Output) -> str:
    new = os.path.join(os.path.dirname(o.folder), fixed_name(o.name))
    if not os.path.isdir(o.folder):
        return f"{o.name} is not there any more (read the library again)."
    if os.path.exists(new):
        return f"There is already a folder named {os.path.basename(new)} beside it."
    return ""


def rename_output(o: Output) -> str:
    new = os.path.join(os.path.dirname(o.folder), fixed_name(o.name))
    why = rename_problem(o)
    if why:
        raise OSError(why)
    os.rename(o.folder, new)
    return new


CSV_COLS = ("Night", "Target", "Work", "Lights", "Exposure s", "Filter", "Flats", "From", "Results", "Sent",
            "Made by", "In a series", "Size MB", "Note", "Folder")


def export_csv(path: str, nights: list) -> None:
    tmp = path + ".tmp"
    try:
        _write_csv(tmp, nights)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _write_csv(tmp: str, nights: list) -> None:
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLS)
        for n in nights:
            w.writerow([(n.night.isoformat() + (f" to {n.last_night.isoformat()}" if n.last_night else ""))
                        if n.night else "", n.target, n.work, n.all_lights,
                        "" if n.exptime is None else f"{n.exptime:g}" + (
                            " (mixed)" if n.exposures or (n.extra and not n.extra_alike) else ""), n.filter, n.n_flats, n.source_words(),
                        results_words(n).replace("⚠ ", ""), sent_words(n).replace("⚠ ", ""), n.made_by,
                        "; ".join(s.name for s in n.series),
                        f"{n.size / 1048576:.0f}", n.note.replace("\n", " "), n.folder])


def summary(cat: Catalogue, shown: list) -> str:
    red = sum(1 for n in shown if n.reduced)
    pend = sum(1 for n in shown if is_pending(n))
    nights = len({n.night for n in shown})
    if len(shown) == len(cat.nights):
        lead = f"{ingest.nof(nights, 'night')}, {ingest.nof(len(shown), 'target-night')} ({red} reduced"
    else:
        lead = (f"showing {ingest.nof(nights, 'night')}, {len(shown)} of "
                f"{ingest.nof(len(cat.nights), 'target-night')} ({red} reduced")
    lead += f", {pend} with results not sent yet)" if pend else ")"
    bad = sum(1 for n in shown if n.ledger_problem)
    if bad:
        lead += f"; ⚠ {ingest.nof(bad, 'night')} with a ledger file that can't be read"
    return f"Catalog: {lead}."
