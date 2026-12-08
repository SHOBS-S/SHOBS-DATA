"""SHOBS-DATA M4: the ledger, where each night's results went (John, 2-3 Dec 2026).

One small file per night, night_ledger.json in the night folder beside night_note.txt, so the record travels with the
night (a copied or moved library keeps it). Only what the user said is written there; everything else is worked out
from the night's Output folder each time the library is read:

  * a row for each result that is usually sent somewhere: AAVSO reports, ExoFOP packages, ExoClock files and
    times-of-extremum CSVs found in the night's results (whole-series reports go with the series, not here);
  * a row the user added by hand (Add a row…), e.g. "times of maximum, emailed to the Campaign #938 team";
  * each row is Pending (made, not sent yet: the default), Sent (to, date if known, a reference such as a WebObs
    submission or an ExoFOP tag) or Not planned (kept out of Pending).

A ledger file that cannot be read is never written over: the night says so and its ledger buttons are greyed, so a
damaged file can be fixed by hand without SHOBS-DATA losing what was in it."""
from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime

LEDGER_FILE = "night_ledger.json"
FORMAT = 1
PENDING, SENT, NOT_PLANNED = "pending", "sent", "not planned"
STATUSES = (PENDING, SENT, NOT_PLANNED)

# the kinds of result (catalogue.result_kinds) that get a ledger row by themselves, and where they usually go
SENDABLE = ("AAVSO report", "ExoFOP package", "ExoClock file", "times of extremum")
PLACES = ("AAVSO WebObs", "AAVSO Exoplanet Database", "ExoFOP", "ExoClock", "Exoplanet Watch", "AAVSO campaign team")
SHORT = {"AAVSO WebObs": "AAVSO", "AAVSO Exoplanet Database": "AAVSO", "Exoplanet Watch": "ExoWatch",
         "AAVSO campaign team": "campaign"}


class Unreadable(OSError):
    """The night's ledger file is there but is not a ledger SHOBS-DATA can read: it is left as it is."""


def usual_place(kind: str, work: str) -> str:
    if kind == "AAVSO report":
        return "AAVSO Exoplanet Database" if (work or "").lower() == "exoplanet" else "AAVSO WebObs"
    if kind == "ExoFOP package":
        return "ExoFOP"
    if kind == "ExoClock file":
        return "ExoClock"
    return ""                                        # times of extremum: a campaign team, an email… the user says


def rel_key(rel: str) -> str:
    return rel.replace("\\", "/").strip("/").lower()


KNOWN = ("status", "result", "file", "to", "date", "ref", "id")


def _check(e, i: int = 0) -> dict:
    """One stored row, its text tidied; anything SHOBS-DATA does not know (another key a later version or a hand edit
    added) is kept as it is under '_extra' and written back. A row that cannot be understood raises Unreadable, so
    the whole file is left alone rather than the row being lost at the next write."""
    where = f"row {i + 1}"
    if not isinstance(e, dict):
        raise Unreadable(f"{LEDGER_FILE}: {where} is not a row")
    st = e.get("status")
    if st not in STATUSES:
        raise Unreadable(f"{LEDGER_FILE}: {where} has the status {st!r} (it should be one of "
                         f"{', '.join(repr(x) for x in STATUSES)})")
    out = {"status": st}
    for k in KNOWN[1:]:
        v = e.get(k)
        if v is None or v == "":
            continue
        if not isinstance(v, str):
            raise Unreadable(f"{LEDGER_FILE}: {where} has {k} {v!r}, not text")
        if v.strip():
            out[k] = v.strip()
    if "file" not in out and "id" not in out:
        raise Unreadable(f"{LEDGER_FILE}: {where} names neither a file nor a row id")
    if "file" in out and "id" in out:
        raise Unreadable(f"{LEDGER_FILE}: {where} names both a file and a row id")
    if "date" in out and parse_iso(out["date"]) is None:
        raise Unreadable(f"{LEDGER_FILE}: {where} has the date {out['date']!r} (it should be like 2026-12-02)")
    extra = {k: v for k, v in e.items() if k not in KNOWN and k != "_extra"}
    if "_extra" in e:                            # SHOBS-DATA's own carrier: never in a file; never over a known key
        x = e["_extra"]
        if not isinstance(x, dict) or any(k in KNOWN or k == "_extra" for k in x):
            raise Unreadable(f"{LEDGER_FILE}: {where} has a key '_extra' SHOBS-DATA can't use")
        extra.update(x)
    if extra:
        out["_extra"] = extra
    return out


def entry_key(e: dict) -> str:
    return rel_key(e["file"]) if e.get("file") else "id:" + e.get("id", "")


def _path(folder: str) -> str:
    """The night's ledger file: its own name, or the same name in other capitals (renamed by hand)."""
    p = os.path.join(folder, LEDGER_FILE)
    if os.path.exists(p):
        return p
    try:
        for name in os.listdir(folder):
            if name.lower() == LEDGER_FILE:
                return os.path.join(folder, name)
    except OSError:
        pass
    return p


def read(folder: str) -> list:
    """The stored rows of the night in folder ([] when it has no ledger yet). Raises Unreadable for a file that is
    damaged, from a newer SHOBS-DATA, or holds a row it cannot understand, and when the night folder itself can't be
    reached (a dropped drive must never look like 'no ledger yet', or the next write would replace the real one)."""
    p = _path(folder)
    try:
        with open(p, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        if os.path.isdir(folder):
            return []
        raise Unreadable(f"the night folder {folder} can't be reached") from None
    except (OSError, ValueError, RecursionError) as exc:
        raise Unreadable(f"{LEDGER_FILE} could not be read ({exc.__class__.__name__}: {exc})") from exc
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        raise Unreadable(f"{LEDGER_FILE} is not a ledger this version of SHOBS-DATA understands")
    fmt = data.get("format", FORMAT)
    if isinstance(fmt, bool) or fmt != FORMAT:
        raise Unreadable(f"{LEDGER_FILE} is not a ledger this version of SHOBS-DATA understands (format {fmt!r})")
    out, keys = [], set()
    for i, e in enumerate(data["rows"]):
        r = _check(e, i)
        k = entry_key(r)
        if k in keys:
            raise Unreadable(f"{LEDGER_FILE}: row {i + 1} repeats {r.get('file') or 'the row id ' + r['id']}")
        keys.add(k)
        out.append(r)
    return out


def write(folder: str, stored: list, written_by: str = "") -> None:
    """Write the night's ledger whole or not at all (a temp file flushed to disk, then put in place); no rows left →
    the file is removed (like an empty note)."""
    p = _path(folder)
    rows, keys = [], set()
    for i, e in enumerate(stored):
        r = dict(_check(e, i))
        k = entry_key(r)
        if k in keys:                            # never write a file the next read would refuse
            raise ValueError(f"two ledger rows for {r.get('file') or r.get('id')}")
        keys.add(k)
        r.update(r.pop("_extra", {}))
        rows.append(r)
    top = {}                                     # other keys beside 'rows' (a later version's, a hand edit's): kept
    try:
        with open(p, encoding="utf-8-sig") as fh:
            old = json.load(fh)
        if isinstance(old, dict):
            top = {k: v for k, v in old.items() if k not in ("format", "written_by", "rows")}
    except (OSError, ValueError, RecursionError):
        pass
    if not rows:
        if os.path.exists(p):
            os.remove(p)
        return
    tmp = f"{p}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({**top, "format": FORMAT, "written_by": written_by, "rows": rows}, fh, indent=1,
                      ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def parse_iso(s: str) -> date | None:
    try:
        return datetime.strptime(str(s), "%Y-%m-%d").date()
    except ValueError:
        return None


@dataclass
class Row:
    result: str                      # 'AAVSO report' or what the user typed
    file: str = ""                   # the result file or folder, relative to the night folder ('' for a hand row)
    to: str = ""
    status: str = PENDING
    date: str = ""                   # ISO, '' when not known
    ref: str = ""
    id: str = ""                     # a hand-added row's own id
    there: bool = True               # the file is still in the night's results
    usual: str = ""                  # where this kind of result usually goes (a row left there is not stored)
    extra: dict = field(default_factory=dict)   # keys SHOBS-DATA does not know, kept and written back

    @property
    def key(self) -> str:
        return rel_key(self.file) if self.file else "id:" + self.id

    @property
    def name(self) -> str:
        return os.path.basename(self.file.replace("\\", "/")) if self.file else ""

    def shown(self, whole: bool = False) -> str:
        """The file as the page shows it: its name, with the sub-folder inside Output when it is in one
        ('Rerun with 90s no flats/K2-113b_…zip'), so two results of the same name are told apart; whole: with the
        results folder too (a night with more than one)."""
        parts = [x for x in self.file.replace("\\", "/").split("/") if x]
        if whole:
            return "/".join(parts)
        return "/".join(parts[1:]) if len(parts) > 2 else (parts[-1] if parts else "")

    @property
    def by_hand(self) -> bool:
        return not self.file


def _alias(k: str) -> str:
    """A package's other form: X.zip ↔ the X folder it unzips to (catalogue counts the two as one package)."""
    return k[:-4] if k.endswith(".zip") else k + ".zip"


def rows(folder: str, kinds: dict, stored: list, work: str = "") -> list:
    """The night's ledger as shown: a row per sendable result in kinds ({kind: [absolute paths]}), each with what the
    user stored for it, then rows stored for files no longer there (kept: a sent report stays sent), then hand rows.
    A package stored as X (its folder) still matches when only X.zip is found, and the other way round."""
    by_key = {entry_key(e): e for e in stored}
    current = []
    for kind in SENDABLE:
        for p in kinds.get(kind, []):
            rel = os.path.relpath(p, folder).replace("\\", "/")
            k = rel_key(rel)
            if all(k != c[2] for c in current):
                current.append((kind, rel, k))
    cur_keys = {c[2] for c in current}
    used: set = set()
    out = []
    for kind, rel, k in current:
        e = by_key.get(k)
        if e is None and kind == "ExoFOP package":
            alt = _alias(k)
            if alt in by_key and alt not in cur_keys and alt not in used:
                e = by_key[alt]
                used.add(alt)
        e = e or {}
        out.append(Row(result=e.get("result") or kind, file=rel, to=e.get("to") or usual_place(kind, work),
                       status=e.get("status", PENDING), date=e.get("date", ""), ref=e.get("ref", ""),
                       usual=usual_place(kind, work), extra=dict(e.get("_extra") or {})))
    for e in stored:
        k = entry_key(e)
        if e.get("file") and k not in cur_keys and k not in used:
            out.append(Row(result=e.get("result") or "result", file=e["file"], to=e.get("to", ""),
                           status=e["status"], date=e.get("date", ""), ref=e.get("ref", ""), there=False,
                           extra=dict(e.get("_extra") or {})))
    for e in stored:
        if not e.get("file"):
            out.append(Row(result=e.get("result") or "(no name)", to=e.get("to", ""), status=e["status"],
                           date=e.get("date", ""), ref=e.get("ref", ""), id=e.get("id", ""),
                           extra=dict(e.get("_extra") or {})))
    return out


def counts(rs: list) -> dict:
    c = {PENDING: 0, SENT: 0, NOT_PLANNED: 0}
    for r in rs:
        c[r.status] += 1
    return c


def date_words(iso: str) -> str:
    d = parse_iso(iso)
    if d is None:
        return ""
    import ingest                                   # the app's own date style (1Dec26, or 2026-12-01: DATA-11)
    return ingest.day_name(d)


def short_place(to: str) -> str:
    return SHORT.get(to, to) if to else ""


def sent_words(rs: list) -> str:
    """For the Catalogue's Sent column: 'AAVSO ✔ · ExoFOP pending' ('—' with nothing to send)."""
    bits = []
    for r in rs:
        if r.status == NOT_PLANNED:
            continue
        where = short_place(r.to) or r.result
        bits.append(f"{where} ✔" if r.status == SENT else f"{where} pending")
    seen, out = set(), []
    for b in bits:                                  # 'AAVSO ✔ · AAVSO ✔' → 'AAVSO ✔ ×2'
        if b in seen:
            continue
        seen.add(b)
        k = bits.count(b)
        out.append(b + (f" ×{k}" if k > 1 else ""))
    return " · ".join(out) if out else "—"


def stored_from(rs: list) -> list:
    """The rows worth keeping in the file: anything the user said (a still-pending result row with nothing changed is
    not stored: it is found again from the Output folder)."""
    out = []
    for r in rs:
        if r.by_hand:
            e = {"id": r.id, "result": r.result, "status": r.status}
        elif r.status == PENDING and not r.ref and not r.date and r.there and r.to == r.usual and not r.extra:
            continue
        else:
            e = {"file": r.file, "result": r.result, "status": r.status}
        for k in ("to", "date", "ref"):
            v = getattr(r, k)
            if v:
                e[k] = v
        if r.extra:
            e["_extra"] = dict(r.extra)
        out.append(e)
    return out


def change(folder: str, kinds: dict, work: str, keys: list, status: str, to: str | None = None,
           day: date | None | str = "keep", ref: str | None = None, written_by: str = "") -> list:
    """Set the rows in keys to status (and, when given, where they went, the day and a reference), read fresh from
    the night's ledger first so nothing another window wrote is lost. Returns the night's new rows."""
    if status not in STATUSES:
        raise ValueError(status)
    rs = rows(folder, kinds, read(folder), work)
    want = set(keys)
    for r in rs:
        if r.key not in want:
            continue
        r.status = status
        if to is not None:
            r.to = to.strip()
        if day != "keep":
            r.date = day.isoformat() if isinstance(day, date) else ""
        if ref is not None:
            r.ref = ref.strip()
        if status == PENDING and day == "keep":    # back to pending: when and where it was sent no longer hold
            r.date, r.ref = "", ""
        if status != SENT:                         # a date is when it was sent; a not-planned row keeps its note
            r.date = ""
    write(folder, stored_from(rs), written_by)
    return rs


def add(folder: str, kinds: dict, work: str, result: str, to: str = "", status: str = PENDING,
        day: date | None = None, ref: str = "", written_by: str = "") -> list:
    """A row added by hand (something sent that is not a file in Output)."""
    result = (result or "").strip()
    if not result:
        raise ValueError("a row needs a name")
    if status not in STATUSES:
        raise ValueError(status)
    stored = read(folder)
    ids = {e.get("id") for e in stored}
    new_id = uuid.uuid4().hex[:10]
    while new_id in ids:
        new_id = uuid.uuid4().hex[:10]
    stored.append(_check({"id": new_id, "result": result, "to": to.strip(), "status": status,
                          "date": day.isoformat() if day and status == SENT else "", "ref": ref.strip()}))
    rs = rows(folder, kinds, stored, work)
    write(folder, stored_from(rs), written_by)
    return rs


def remove(folder: str, kinds: dict, work: str, keys: list, written_by: str = "") -> list:
    """Take hand rows, and rows whose file is no longer there, out of the ledger. A result still in Output cannot be
    removed (it is found again): mark it Not planned instead."""
    rs = rows(folder, kinds, read(folder), work)
    want = set(keys)
    keep = [r for r in rs if not (r.key in want and (r.by_hand or not r.there))]
    write(folder, stored_from(keep), written_by)
    return keep


def rename_folder(folder: str, old: str, new: str, written_by: str = "") -> int:
    """A results folder of the night was renamed (Ouput → Output): its rows follow it. Returns how many moved."""
    stored = read(folder)
    moved, out, at = 0, [], {}
    for e in stored:
        if e.get("file"):
            parts = e["file"].replace("\\", "/").split("/")
            if parts[0].lower() == old.lower():
                e = dict(e, file="/".join([new] + parts[1:]))
                moved += 1
                k = entry_key(e)
                if k in at:                      # a row left from an earlier folder of the new name: the moved
                    out[at[k]] = e               # row wins (its file is the one there now)
                    continue
        k = entry_key(e)
        if k in at:                              # the moved row is already in: the old one goes
            continue
        at[k] = len(out)
        out.append(e)
    if moved:
        write(folder, out, written_by)
    return moved


_REF_RX = re.compile(r"\s+")


def one_line(s: str) -> str:
    return _REF_RX.sub(" ", s or "").strip()
