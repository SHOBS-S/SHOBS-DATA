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
from dataclasses import dataclass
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


def _clean(e) -> dict | None:
    """One stored row as SHOBS-DATA writes it (odd values dropped, never guessed into something else)."""
    if not isinstance(e, dict):
        return None
    st = e.get("status")
    if st not in STATUSES:
        return None
    out = {"status": st}
    for k in ("result", "file", "to", "date", "ref", "id"):
        v = e.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()
    if "file" not in out and "id" not in out:        # neither a result file nor a hand-added row
        return None
    if "date" in out and parse_iso(out["date"]) is None:
        out.pop("date")
    return out


def read(folder: str) -> list:
    """The stored rows of the night in folder ([] when it has no ledger yet). Raises Unreadable for a damaged file."""
    p = os.path.join(folder, LEDGER_FILE)
    try:
        with open(p, encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise Unreadable(f"{LEDGER_FILE} could not be read ({exc.__class__.__name__}: {exc})") from exc
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list) or (isinstance(data.get("format"), int) and data["format"] > FORMAT):
        raise Unreadable(f"{LEDGER_FILE} is not a ledger this version of SHOBS-DATA understands")
    return [r for r in (_clean(e) for e in rows) if r]


def write(folder: str, stored: list, written_by: str = "") -> None:
    """Write the night's ledger whole or not at all; no rows left → the file is removed (like an empty note)."""
    p = os.path.join(folder, LEDGER_FILE)
    rows = [r for r in (_clean(e) for e in stored) if r]
    if not rows:
        if os.path.exists(p):
            os.remove(p)
        return
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"format": FORMAT, "written_by": written_by, "rows": rows}, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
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

    @property
    def key(self) -> str:
        return rel_key(self.file) if self.file else "id:" + self.id

    @property
    def name(self) -> str:
        return os.path.basename(self.file.replace("\\", "/")) if self.file else ""

    @property
    def shown(self) -> str:
        """The file as the page shows it: its name, with the sub-folder inside Output when it is in one
        ('Rerun with 90s no flats/K2-113b_…zip'), so two results of the same name are told apart."""
        parts = [x for x in self.file.replace("\\", "/").split("/") if x]
        return "/".join(parts[1:]) if len(parts) > 2 else (parts[-1] if parts else "")

    @property
    def by_hand(self) -> bool:
        return not self.file


def rows(folder: str, kinds: dict, stored: list, work: str = "") -> list:
    """The night's ledger as shown: a row per sendable result in kinds ({kind: [absolute paths]}), each with what the
    user stored for it, then rows stored for files no longer there (kept: a sent report stays sent), then hand rows."""
    by_key = {}
    for e in stored:
        k = rel_key(e["file"]) if e.get("file") else "id:" + e.get("id", "")
        by_key[k] = e
    out, seen = [], set()
    for kind in SENDABLE:
        for p in kinds.get(kind, []):
            rel = os.path.relpath(p, folder).replace("\\", "/")
            k = rel_key(rel)
            if k in seen:
                continue
            seen.add(k)
            e = by_key.get(k, {})
            out.append(Row(result=e.get("result") or kind, file=rel, to=e.get("to") or usual_place(kind, work),
                           status=e.get("status", PENDING), date=e.get("date", ""), ref=e.get("ref", ""),
                           usual=usual_place(kind, work)))
    for e in stored:
        if e.get("file") and rel_key(e["file"]) not in seen:
            seen.add(rel_key(e["file"]))
            out.append(Row(result=e.get("result") or "result", file=e["file"], to=e.get("to", ""),
                           status=e["status"], date=e.get("date", ""), ref=e.get("ref", ""), there=False))
    for e in stored:
        if not e.get("file"):
            out.append(Row(result=e.get("result") or "(no name)", to=e.get("to", ""), status=e["status"],
                           date=e.get("date", ""), ref=e.get("ref", ""), id=e.get("id", "")))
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
    import ingest                                   # the app's own night-name style (1Dec26)
    return ingest.night_name(d)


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
        elif r.status == PENDING and not r.ref and not r.date and r.there and r.to == r.usual:
            continue
        else:
            e = {"file": r.file, "result": r.result, "status": r.status}
        for k in ("to", "date", "ref"):
            v = getattr(r, k)
            if v:
                e[k] = v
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
    stored.append({"id": uuid.uuid4().hex[:10], "result": result, "to": to.strip(), "status": status,
                   "date": day.isoformat() if day else "", "ref": ref.strip()})
    rs = rows(folder, kinds, [r for r in (_clean(e) for e in stored) if r], work)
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


_REF_RX = re.compile(r"\s+")


def one_line(s: str) -> str:
    return _REF_RX.sub(" ", s or "").strip()
