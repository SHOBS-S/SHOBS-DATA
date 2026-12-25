"""SHOBS-DATA 1.4.2 (#15): sorting Las Cumbres Observatory (LCO) frames for the library.

LCO's telescopes are not yours, and there are many of them, so their frames never share a row, a night folder or a dark
or bias set with your own, or with one another:

  <library>\\Exoplanet|Variables|Discovery\\<target>\\LCO\\Texas sq31\\<night>\\Lights, Flats, Bias, Darks

A telescope is site + telescope + camera (LCO moves cameras from site to site). "Texas sq31" names the site and the
camera, as John named his folders on 24 Dec 2026; the telescope is added ("Texas sq31 0m4-16") only when that folder
already holds another telescope's frames.

Calibration goes with the lights it can calibrate: the same telescope and camera, the same frame size (LCO also shoots a
small window) and binning, and for flats the same filter.
  bias, darks   those within a day of the run, else the nearest night's
  flats         the nearest dawn set; when there is none, the nearest dusk set. Dawn and dusk flats are never mixed: a
                dusk set beside a dawn one goes in a folder of its own ("Flats dusk")
What suits no run in the source stays on the source, and a note says how many.

The frames stay fpacked (.fits.fz), byte for byte as LCO delivers them. LCO's reduced frames (…e91) are the night's lights
when the raw ones are not there; beside the raw ones, they and LCO's own masters go in the night's "LCO reduced" folder."""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

import fitsinfo
import lco_header

LCO_DIR = "LCO"
REDUCED_DIR = "LCO reduced"
DUSK_DIR = "Flats dusk"
SITES = {"ELP": "Texas", "TFN": "Tenerife", "OGG": "Hawaii", "LSC": "Chile", "CPT": "South Africa",
         "COJ": "Australia", "TLV": "Israel", "NGQ": "Tibet", "SOR": "Chile SOAR"}
NEAR_NIGHTS = 1                                       # bias and darks this many nights either side go together
FAR_NIGHTS = 14                                       # calibration farther than this from a run is not used unasked


def scope_of(h: dict):
    """(site, telescope, camera) of an LCO header (translated or not): ('ELP', '0m4-14', 'sq31'); None for others."""
    if not lco_header.is_lco(h):
        return None
    site = str(h.get("SITEID") or "").strip().upper()
    scope = lco_header.bare_name(str(h.get("TELESCOP") or "").strip())
    cam = lco_header.bare_name(str(h.get("INSTRUME") or "").strip())
    return site, scope or "?", cam or "?"


def scope_words(scope) -> str:
    """'Texas sq31' for a folder and the table."""
    site, _tel, cam = scope
    return f"{SITES.get(site, site)} {cam}"


def night_of(h: dict, when, lon):
    """The night a frame belongs to: noon to noon by the telescope's own longitude. The site clock in Settings is
    yours, so it never applies here."""
    if when is None:
        return None
    if lon is None:
        day = str(h.get("DAY-OBS") or "").strip()
        try:
            return datetime.strptime(day, "%Y%m%d").date()
        except ValueError:
            lon = 0.0
    return (when.astimezone(timezone.utc) + timedelta(hours=lon / 15.0 - 12.0)).date()


def session_of(when, lon) -> str:
    """'dawn' or 'dusk' for a sky flat, by the sun's time at the telescope."""
    if when is None or lon is None:
        return ""
    return "dawn" if (when.astimezone(timezone.utc) + timedelta(hours=lon / 15.0)).hour < 12 else "dusk"


def file_key(path: str) -> str:
    """An LCO file name is one exposure's own, everywhere; packed or not makes no difference."""
    n = os.path.basename(path).lower()
    return n[:-3] if n.endswith(".fz") else n


def exposure_key(path: str) -> str:
    """One exposure, whatever was done to it: LCO's raw (…-e00) and reduced (…-e91) files of it share this."""
    return re.sub(r"-[a-z]\d\d\.(fits|fit|fts)$", "", file_key(path))


def level_of(path: str) -> str:
    """'raw' (…-e00), 'reduced' (…-e91), or '' for a file not named as LCO names its frames (it says nothing)."""
    m = re.search(r"-[a-z](\d\d)\.(fits|fit|fts)$", file_key(path))
    return "" if not m else "raw" if m.group(1) == "00" else "reduced"


def _setup(f):
    """What calibration must share with the lights: telescope and camera, frame size, binning."""
    return f.lco, f.shape, f.binning


def _days(a, b) -> int:
    return abs((a - b).days) if a and b else 9999


def _telescope_in(folder: str):
    """The telescope of the first LCO frame filed under a folder, or None."""
    looked = 0
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            if f.lower().endswith(fitsinfo.FZ_EXT):
                looked += 1
                try:
                    got = scope_of(fitsinfo.read_header(os.path.join(root, f)))
                except (OSError, fitsinfo.BadFits):
                    got = None
                if got:
                    return got
                if looked >= 5:
                    return None
    return None


def scope_folder(target_dir: str, scope) -> str:
    """The telescope's folder under the target's: LCO\\Texas sq31, with the telescope added when a folder of that name
    holds another telescope's frames."""
    base = os.path.join(target_dir, LCO_DIR, scope_words(scope))
    there = _telescope_in(base) if os.path.isdir(base) else None
    if there and there != scope:
        return f"{base} {scope[1]}"
    return base


def already_filed(folder: str, names: set, but: str) -> str:
    """A folder under the star's LCO folder that already holds one of these lights, other than the Lights folder they would go to
    (a run filed by hand before SHOBS-DATA took LCO frames); '' when none does."""
    own = {os.path.normcase(os.path.normpath(os.path.join(but, d)))
           for d in ("Lights", "Flats", "Bias", "Darks", DUSK_DIR, REDUCED_DIR)}     # what an earlier ingest put there
    for root, dirs, files in os.walk(folder):
        if os.path.normcase(os.path.normpath(root)) in own:
            dirs[:] = []
            continue
        dirs.sort()
        if any(exposure_key(f) in names for f in files if f.lower().endswith((".fz", ".fits", ".fit", ".fts"))):
            return root
    return ""


def drop_same(frames: list, skipped: list) -> list:
    """The same exposure in two folders of the source (each run's download brings the same bias and flats) goes in
    once."""
    seen, out = {}, []
    for f in frames:
        k = file_key(f.path) if f.lco else None
        if k is not None and k in seen:
            skipped.append((f.path, "the same LCO exposure as " + seen[k]))
            continue
        if k is not None:
            seen[k] = f.path
        out.append(f)
    return out


def _nearest_nights(frames: list, night, spread: int) -> list:
    """The frames within spread nights of night; when there are none, those of the nearest night (up to FAR_NIGHTS)."""
    near = [f for f in frames if _days(f.night, night) <= spread]
    if near or not frames:
        return near
    best = min(_days(f.night, night) for f in frames)
    return [f for f in frames if _days(f.night, night) == best] if best <= FAR_NIGHTS else []


def _nearest_session(flats: list, when, session: str) -> list:
    """The flats of the one dawn (or dusk) nearest the run."""
    sets: dict = {}
    for f in flats:
        if f.session == session and f.night is not None:
            sets.setdefault(f.night, []).append(f)
    if not sets or when is None:
        return []

    def off(fl):
        mid = sorted(x.when for x in fl)[len(fl) // 2]
        return abs((mid - when).total_seconds())
    best = min(sets.values(), key=off)
    return best if off(best) <= FAR_NIGHTS * 86400 else []


def group(plan, frames: list, ask_vsx, step, cancel=None) -> None:
    """One row per run (target, night, telescope), with the calibration that suits it, added to the plan."""
    import ingest
    import lookup
    raw_keys = {(f.lco, f.night, ingest.row_key(f.obj)) for f in frames if f.kind == "light" and not f.precal}
    rows: dict = {}
    extra = []                                        # LCO's reduced frames and masters, beside the raw ones
    for f in frames:
        if f.kind != "light":
            continue
        name = f.obj or (ingest.pointing_label(f.ra, f.dec) if f.ra is not None else "Unnamed target")
        key = (f.lco, f.night, ingest.row_key(name))
        if f.precal and (f.lco, f.night, ingest.row_key(f.obj)) in raw_keys:
            extra.append(f)
            continue
        g = rows.get(key)
        if g is None:
            g = rows[key] = ingest.Group(kind="target", label=name, night=f.night, lco=f.lco)
        g.frames.append(f)
    looked: dict = {}
    used: set = set()
    cal = [f for f in frames if f.kind != "light" and not f.precal]
    extra += [f for f in frames if f.kind != "light" and f.precal]
    for g in sorted(rows.values(), key=lambda x: (x.night or ingest.date.min, x.label.lower(), scope_words(x.lco))):
        if cancel is not None and cancel.is_set():
            return
        lights = list(g.frames)
        ras, decs = sorted(f.ra for f in lights if f.ra is not None), sorted(f.dec for f in lights if f.dec is not None)
        ra, dec = (ras[len(ras) // 2], decs[len(decs) // 2]) if ras and decs else (None, None)
        g.existing = g.matched = ingest.match_target(g.label, ra, dec, plan.targets)
        if g.existing:
            g.work, g.work_why, g.target_name = g.existing.work, "already in the library", g.existing.name
        else:
            if g.label not in looked:
                step(f"Guessing the kind of work for {g.label}")
                looked[g.label] = lookup.guess_work(g.label, ask_vsx)
            g.work, g.work_why = looked[g.label]
            g.target_name = ingest.safe_name(g.label)
        plan._place(g)
        reduced = all(f.precal for f in lights)
        when = sorted(f.when for f in lights if f.when)
        when = when[len(when) // 2] if when else None
        setups = {_setup(f) for f in lights}
        if reduced:
            g.checks.append(("✔ reduced by LCO", "✔ LCO's own reduced frames: bias, dark and flat are done, so no "
                             "calibration goes with them."))
        else:
            for kind, folder_words in (("bias", "bias"), ("dark", "darks")):
                got = []
                for s in setups:
                    got += _nearest_nights([f for f in cal if f.kind == kind and _setup(f) == s], g.night, NEAR_NIGHTS)
                g.frames.extend(got)
                used.update(id(f) for f in got)
            for s in sorted(setups, key=str):
                for flt in sorted({f.filter for f in lights if _setup(f) == s}):
                    mine = [f for f in cal if f.kind == "flat" and _setup(f) == s and f.filter == flt]
                    dawn, dusk = _nearest_session(mine, when, "dawn"), _nearest_session(mine, when, "dusk")
                    g.flats.extend(dawn or dusk)
                    if dawn and dusk:
                        g.flats.extend(dusk)
                        g.spare.update(f.path for f in dusk)
                    if not dawn and not dusk:
                        g.checks.append(("no flats", f"No {flt or 'matching'} flats from this telescope at this frame size "
                                         "in this source."))
            used.update(id(f) for f in g.flats)
        n = fitsinfo.pieces(lights[0].path)
        if n > 1:
            g.checks.append(("⚠ frames in pieces", f"⚠ These raw frames come in {n} pieces (one per amplifier), so SHOBS-P "
                             "cannot read them as one image: download LCO's reduced frames (their names end in e91) too."))
        plan.groups.append(g)
        _other_level_there(plan, g, lights)
        if not g.blocked and any(f.kind == "light" for f in g.frames):
            _filed_before(plan, g, lights)
    left = [f for f in cal if id(f) not in used]
    for f in extra:                                   # with the run of the same telescope, nearest in time
        near = [g for g in rows.values() if g.lco == f.lco and _days(g.night, f.night) <= NEAR_NIGHTS]
        if f.kind == "light":
            near = [g for g in near if g.night == f.night and ingest.row_key(g.label) == ingest.row_key(f.obj)] or near
        if near:
            f.kind = "lco"
            min(near, key=lambda g: _days(g.night, f.night)).frames.append(f)
        else:
            left.append(f)
    if left:
        for f in left:
            plan.skipped.append((f.path, "LCO calibration that suits no run in this source"))
        n = len(left)
        plan.notes.append(f"{ingest.nof(n, 'LCO calibration frame')} {'suits' if n == 1 else 'suit'} no run in this source "
                          "(another telescope, frame size, filter or night), or a nearer set was used: "
                          f"{'it stays' if n == 1 else 'they stay'} on the source, untouched.")


def _untick(g) -> None:
    import ingest
    g.on = False
    g.flats_off = {st.key for st in ingest.flat_sets(g.flats)}


def _other_level_there(plan, g, lights) -> None:
    """Fable D142-8: the run's Lights folder already holds the same exposures at LCO's other level. Raw and reduced frames
    never share a Lights folder: reduced ones arriving beside raw ones go to "LCO reduced"; raw ones arriving where the
    reduced ones are the lights wait until the user has moved those."""
    there = os.path.join(g.folder, "Lights")
    try:
        names = [n for n in os.listdir(there) if n.lower().endswith((".fz", ".fits", ".fit", ".fts"))]
    except OSError:
        return
    levels = {level_of(n) for n in names}
    if all(f.precal for f in lights):
        if "raw" in levels:
            for f in lights:
                f.kind = "lco"
            g.checks[:] = [("reduced, beside the raw", "This run's raw frames are in your library already, so LCO's reduced "
                            f"ones go in the night's {REDUCED_DIR} folder, not among its lights.")]
    elif "reduced" in levels:                         # any at all: other exposures of the run would mix just the same
        _untick(g)
        g.blocked = "Move the reduced frames first"
        g.checks.insert(0, ("⚠ reduced frames are there", "⚠ The night's Lights folder holds LCO's reduced frames of this "
                            "run (their names end in e91), and raw and reduced frames must not be mixed: the row can't "
                            f"be ticked. To use the raw frames, move the reduced ones from {there} to a folder named "
                            f"{REDUCED_DIR} beside it, then scan again."))
        import ingest
        plan.notes.append(f"⚠ The {scope_words(g.lco)} run of {g.label}, {ingest.night_name(g.night, plan.style)}, is in your "
                          f"library as LCO's reduced frames: its raw frames are not copied among them. Move the reduced "
                          f"ones from {there} to a folder named {REDUCED_DIR} beside it, then scan again.")


def _filed_before(plan, g, lights) -> bool:
    """A run already in the library in a folder named by hand: unticked, so it is not filed a second time. Looked for in
    the star's whole LCO folder (Fable D142-11: LCO\\ELP sq31\\…, or right under LCO)."""
    import ingest
    base = os.path.dirname(os.path.dirname(g.folder)) if g.folder else ""
    if not base or not os.path.isdir(base):
        return False
    where = already_filed(base, {exposure_key(f.path) for f in lights}, g.folder)
    if where:
        _untick(g)
        g.filed = where
        mine = {level_of(f.path) for f in lights}
        theirs = {level_of(n) for n in os.listdir(where) if n.lower().endswith(".fz")} - {""}
        if mine == {"reduced"} and theirs == {"raw"}:
            plan.notes.append(f"The raw frames of the {scope_words(g.lco)} run of {g.label}, "
                              f"{ingest.night_name(g.night, plan.style)}, are already in your library, in {where}: the row of "
                              "LCO's reduced ones starts unticked.")
            return True
        plan.notes.append(f"The {scope_words(g.lco)} run of {g.label}, {ingest.night_name(g.night, plan.style)}, is already in "
                          f"your library, in {where}: its row is unticked, so nothing is copied twice.")
    return bool(where)


def checks(g) -> list:
    """The dark check of an LCO row: only its own telescope's bias and darks can calibrate it."""
    import ingest
    lights = [f for f in g.frames if f.kind == "light"]
    if not lights or all(f.precal for f in lights):
        return []
    nb, nd = g.count("bias"), g.count("dark")
    exps = sorted({round(f.exptime, 3) for f in lights if f.exptime is not None})
    e = " and ".join(f"{x:g} s" for x in exps) or "its"
    if not nb:
        return [("⚠ no LCO bias", f"⚠ No bias from this telescope came with the {e} lights, and yours are from another "
                 "camera. Download the night's bias frames before reducing it.")]
    if nd:
        return [("✔ its own bias, darks", f"✔ The {e} lights calibrate with {ingest.nof(nb, 'bias', 'bias')} and "
                 f"{ingest.nof(nd, 'dark')} from the same telescope.")]
    if exps and exps[-1] > SHORT_EXP:
        return [("its own bias; no darks", f"The {e} lights have {ingest.nof(nb, 'bias', 'bias')} from the same telescope but no "
                 "darks. At LCO's camera temperature the dark current is small, but at this exposure it is worth "
                 "downloading them.")]
    return [("✔ its own bias", f"✔ The {e} lights calibrate with {ingest.nof(nb, 'bias', 'bias')} from the same telescope (no "
             "darks needed at this exposure).")]


SHORT_EXP = 30.0                                      # s: LCO's cameras gather under 1 electron a pixel in this time
