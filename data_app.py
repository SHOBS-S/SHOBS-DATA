"""SHOBS-DATA: Shiloh Hill Observatory Data Ingest and Library.

Pages: Ingest (scan a source, check where each night goes, Copy and verify; its Ingest history… window lists every
ingest), Quality check (M5, grayed until then), Catalog (every night, its results and, M4, the ledger of where they
went), Settings (the library and the night-folder names; also the first-run page). The work is in ingest.py,
catalogue.py and ledger.py; this file is only the window.
House rules: one busy bar at the lower left with words (counts in the words); every button darkens when pressed and
is greyed (with the reason on hover) when it cannot work, never a live button that scolds; ✖/⚠ only for things that
need action; nothing is deleted without asking."""
from __future__ import annotations

import math
import os
import queue
import re
import sys
import threading
import time
import traceback
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, ttk
from tkinter import font as tkfont

import numpy as np

import catalogue
import credits as cr
import fitsinfo
import ingest
import ledger
import qc
import settings
import skymap
import style
from style import px

APP_DIR = os.path.dirname(os.path.abspath(__file__))
APP_USER_MODEL_ID = "ShilohHill.SHOBS-DATA"
PAGES = ("Ingest", "Quality check", "Catalog", "Sky map", "Settings")   # 1.3.0: Sky map is page 4
QUALITY_PAGE = PAGES.index("Quality check")
SETTINGS_PAGE = PAGES.index("Settings")
WELCOME_SUBTITLE = "Where your library is and how night folders are named."
SUBTITLES = {
    "Ingest": "Copy a night's frames from the ASIAIR, the camera's own storage or any folder into your library, each "
              "copy proven against its original. The originals are never changed.",
    "Catalog": "Every night in the library and where its results went. Folders filed by hand count too. Click any "
                 "folder or file name to see where it is.",
    "Quality check": "Looks at every light frame of the nights you tick, before you reduce them: clouds, the sky, star "
                     "size and shape, the target, gaps. Runs only when you press Run checks; the limits are on the "
                     "Settings page.",
    "Sky map": "Where every night in the library pointed, drawn from the frames' own headers. Each night is its "
               "true-size field; on the whole sky, where those are too small to see, a dot marks each target.",
    "Settings": "Where your library is, how night folders are named, and which flats go with which lights.",
}


def set_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


def volume_label(path: str) -> str:
    """'E:\\  (ASISSD)' on Windows when the drive has a label; else the path."""
    if sys.platform != "win32" or not path:
        return path
    try:
        import ctypes
        root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
        buf = ctypes.create_unicode_buffer(261)
        if ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0) and buf.value:
            return f"{path}  ({buf.value})"
    except Exception:
        pass
    return path


def human_bytes(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:,.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1000.0
    return f"{n:.1f} TB"


def human_time(s: float) -> str:
    s = int(round(s))
    if s < 60:
        return f"{s} s"
    return f"{s // 60} min {s % 60:02d} s"


def open_folder(path: str) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(path)                 # noqa: S606
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", path])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        settings.log(f"open folder {path}: {exc!r}")


class Probe:
    """Answers that touch a drive (is the folder there? how much room? is this source inside the library?) worked out
    off the window's thread, so a sleeping or unreachable drive never freezes the window; the gates read the last
    answer (None until there is one). Only what was asked in the last few seconds is looked at again, newest first,
    so typing a path key by key never buries the one that matters."""

    KEEP_S = 4.0
    KEEP_ANSWERS = 500

    def __init__(self, sync: bool = False):
        self.sync = sync                      # tests: answer at once on the asking thread
        self.asked: dict = {}                 # key → (when asked, function)
        self.answers: dict = {}
        self.stamp: dict = {}                 # key → when it was answered
        self._logged: set = set()
        self.lock = threading.Lock()
        self.wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def value(self, key, fn):
        import time
        if self.sync:
            self._answer(key, fn)
        with self.lock:
            new = key not in self.asked
            self.asked[key] = (time.time(), fn)
            ans = self.answers.get(key)
        if new:
            self.wake.set()
        return ans

    def is_dir(self, path: str, since: float = 0.0):
        """True / False, or None while not yet known (or, with since, known only from before that time)."""
        if not path:
            return False
        ans = self.value(("dir", path), lambda: os.path.isdir(path))
        if since:
            with self.lock:
                if self.stamp.get(("dir", path), 0.0) < since:
                    return None
        return ans

    def room(self, path: str):
        def free():                           # -1: cannot be reached (None means: not known yet)
            import shutil as _sh
            try:
                return _sh.disk_usage(path).free if os.path.isdir(path) else -1
            except OSError:
                return -1
        return self.value(("free", path), free)

    def problem(self, source: str, library: str):
        return self.value(("problem", source, library), lambda: ingest.source_problem(source, library))

    def now(self, *paths: str) -> None:
        """A press: look at these folders at once (the gates' answers may be a moment old)."""
        for p in paths:
            if p:
                for key, fn in ((("dir", p), lambda p=p: os.path.isdir(p)),):
                    self._answer(key, fn)
                with self.lock:
                    stale = [k for k in self.answers if k[0] in ("free", "problem") and p in k[1:]]
                for k in stale:
                    with self.lock:
                        fn = self.asked.get(k, (0, None))[1]
                    if fn:
                        self._answer(k, fn)

    def _answer(self, key, fn) -> None:
        try:
            ans = fn()
        except Exception as exc:                  # an answer every time, never "not known" for good
            if key not in self._logged:
                self._logged.add(key)
                settings.log(f"probe {key!r}: {exc!r}")
            ans = {"dir": False, "problem": "", "free": -1}.get(key[0])
        import time
        with self.lock:
            self.answers[key] = ans
            self.stamp[key] = time.time()

    def _loop(self):
        import time
        while True:
            now = time.time()
            with self.lock:
                for k in [k for k, (t, _f) in self.asked.items() if now - t > self.KEEP_S]:
                    del self.asked[k]             # not looked at again until asked again (its answer is kept)
                if len(self.stamp) > self.KEEP_ANSWERS:   # keep the newest answers (by count, never by age)
                    for k in sorted(self.stamp, key=self.stamp.get)[:len(self.stamp) - self.KEEP_ANSWERS]:
                        if k not in self.asked:
                            self.answers.pop(k, None)
                            self.stamp.pop(k, None)
                todo = sorted(self.asked.items(), key=lambda kv: -kv[1][0])
            for key, (_t, fn) in todo:
                if self.wake.is_set():            # a new question came in: start again, newest first
                    break
                with self.lock:
                    alive = key in self.asked and time.time() - self.asked[key][0] <= self.KEEP_S
                if alive:
                    self._answer(key, fn)
            self.wake.wait(1.0)
            self.wake.clear()


# ---- small parts ----------------------------------------------------------------------------------------------------
def keep_columns(tree: ttk.Treeview, holder, vsb: ttk.Scrollbar) -> ttk.Scrollbar:
    """Fable 1.0.0 S2: on a small screen (1366x768) a table's columns were squeezed to slivers (Sent 20 px). Fixed
    columns now keep their designed width and stretch columns at least 70 % of theirs; a sideways scrollbar shows only
    while the window is too narrow for them all, so a big screen looks as before. The table, its up-down bar and the
    sideways bar sit on a grid, so neither bar is ever squeezed out (check 2, S-a)."""
    shown = (("#0",) if "tree" in str(tree.cget("show")) else ()) + tuple(tree["columns"])
    for c in shown:
        w = int(tree.column(c, "width"))
        tree.column(c, minwidth=int(w * 0.7) if tree.column(c, "stretch") else w)
    hsb = ttk.Scrollbar(holder, orient=tk.HORIZONTAL, command=tree.xview)
    tree.pack_forget()
    vsb.pack_forget()
    holder.grid_rowconfigure(0, weight=1)
    holder.grid_columnconfigure(0, weight=1)
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    hsb.grid_remove()

    def follow(first, last):
        hsb.set(first, last)
        need = float(first) > 0.0 or float(last) < 1.0
        try:
            shown = hsb.winfo_manager() == "grid"
            if need and not shown:
                hsb.grid()
            elif not need and shown:
                hsb.grid_remove()
        except tk.TclError:
            pass
    tree.configure(xscrollcommand=follow)

    def fit(e):
        """Check 3 S1: ttk shrinks stretch columns only on a resize from a wider layout, so a window opened narrow kept
        them at full width (and a needless sideways bar); take any excess off the stretch columns, down to their
        floor. Nothing changes while the columns fit."""
        try:
            widths = {c: int(tree.column(c, "width")) for c in shown}
            border = max(0, tree.winfo_reqwidth() - sum(widths.values()))
            excess = sum(widths.values()) - (e.width - border)
            if excess <= 0:
                return
            give = {c: widths[c] - int(tree.column(c, "minwidth")) for c in shown
                    if tree.column(c, "stretch") and widths[c] > int(tree.column(c, "minwidth"))}
            room = sum(give.values())
            if not room:
                return
            for c, g in give.items():
                tree.column(c, width=widths[c] - min(g, round(excess * g / room)))
        except (tk.TclError, ValueError):
            pass
    tree.bind("<Configure>", fit, add="+")
    return hsb


class Tip:
    """A hover note on a widget; text is words or a function giving them ("" = none)."""

    def __init__(self, widget, text):
        self.widget, self.text, self.win, self.job = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def words(self) -> str:
        try:
            return (self.text() if callable(self.text) else self.text) or ""
        except Exception:
            return ""

    def _enter(self, _e=None):
        self._leave()
        self.job = self.widget.after(450, self._show)

    def _show(self):
        self.job = None
        w = self.words()
        if not w:
            return
        try:
            x = self.widget.winfo_rootx() + px(self.widget, 10)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + px(self.widget, 4)
            self.win = tk.Toplevel(self.widget)
            self.win.wm_overrideredirect(True)
            self.win.wm_geometry(f"+{x}+{y}")
            ttk.Label(self.win, text=w, style="Card.TLabel", padding=px(self.widget, 6), relief="solid",
                      borderwidth=1, wraplength=px(self.widget, 360), justify=tk.LEFT).pack()
        except tk.TclError:
            self.win = None

    def _leave(self, _e=None):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


class Gates:
    """Buttons greyed until they can work (House rule: grey out, never a live button that scolds). why() gives ""
    when the button can work, else the reason, shown on hover while greyed."""

    def __init__(self):
        self.items: list = []

    def add(self, widget, why, tip=None):
        self.items.append((widget, why))
        Tip(widget, lambda: why() or (tip() if callable(tip) else (tip or "")))
        return widget

    def refresh(self):
        gone = []
        for item in self.items:
            w, why = item
            try:
                if not w.winfo_exists():              # its window was closed (Ingest history, a dialog)
                    gone.append(item)
                    continue
                reason = why()
                w.state(["disabled"] if reason else ["!disabled"])
            except tk.TclError:
                pass
            except Exception:
                traceback.print_exc()
        for item in gone:
            self.items.remove(item)


def ask(parent, title: str, text: str, buttons: list[tuple[str, str]], safe: str, green: str | None = None) -> str:
    """A question in its own small window; buttons (key, words); Escape and closing the window answer safe, Enter
    answers the focused button (the safe one at first)."""
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=style.CARD)
    win.transient(parent)
    win.resizable(False, False)
    answer = {"key": safe}
    body = ttk.Frame(win, style="Card.TFrame", padding=(px(win, 20), px(win, 16)))
    body.pack(fill=tk.BOTH, expand=True)
    ttk.Label(body, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, px(win, 8)))
    ttk.Label(body, text=text, style="Card.TLabel", wraplength=px(win, 520), justify=tk.LEFT).pack(anchor="w")
    row = ttk.Frame(body, style="Card.TFrame")
    row.pack(anchor="e", pady=(px(win, 16), 0))

    def done(key):
        answer["key"] = key
        win.destroy()
    first = None
    for key, words in buttons:
        b = ttk.Button(row, text=words, style="Green.TButton" if key == green else "TButton",
                       command=lambda k=key: done(k))
        b.pack(side=tk.LEFT, padx=(px(win, 8), 0))
        b.bind("<Return>", lambda _e, k=key: done(k))
        if key == safe:
            first = b
    win.protocol("WM_DELETE_WINDOW", lambda: done(safe))
    win.bind("<Escape>", lambda _e: done(safe))
    win.update_idletasks()
    try:
        x = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_height()) // 3
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
    except tk.TclError:
        pass
    if first is not None:
        first.focus_set()
    parent._asking = True
    if getattr(parent, "testing", False) and getattr(parent, "answers", None) is not None:
        key = parent.answers.pop(0) if parent.answers else safe
        parent.asked.append((title, text))
        win.after(10, lambda: done(key))
    try:
        win.grab_set()
    except tk.TclError:
        pass
    try:
        parent.wait_window(win)
    finally:
        parent._asking = False
    return answer["key"]


def show_list(parent, title: str, intro: str, lines: list):
    """1.1.0 (Fable review DATA-13): a whole list in its own window (every failed file, every night not written), so
    the user is never sent to the log for the rest of it. Read only; it can be selected and copied."""
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=style.CARD)
    win.transient(parent)
    body = ttk.Frame(win, style="Card.TFrame", padding=(px(win, 16), px(win, 12)))
    body.pack(fill=tk.BOTH, expand=True)
    ttk.Label(body, text=intro, style="Card.TLabel", wraplength=px(win, 640), justify=tk.LEFT).pack(
        anchor="w", pady=(0, px(win, 8)))
    box = ttk.Frame(body, style="Card.TFrame")
    box.pack(fill=tk.BOTH, expand=True)
    txt = tk.Text(box, wrap="none", height=min(24, max(6, len(lines))), width=100, font=style.font(10),
                  relief="flat", background="#ffffff")
    sb = ttk.Scrollbar(box, orient="vertical", command=txt.yview)
    txt.configure(yscrollcommand=sb.set)
    sb.pack(side=tk.RIGHT, fill=tk.Y)
    txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    txt.insert("1.0", "\n".join(lines))
    txt.configure(state="disabled")
    ttk.Button(body, text="Close", command=win.destroy).pack(anchor="e", pady=(px(win, 10), 0))
    win.bind("<Escape>", lambda _e: win.destroy())
    if getattr(parent, "testing", False):              # tests look here (never kept outside a test)
        parent.list_windows = getattr(parent, "list_windows", []) + [(title, lines)]
    return win


def date_problem(day: str, today=None) -> str:
    if day.strip():
        d = catalogue.parse_day(day)
        if d is None:
            return f"'{day.strip()}' is not a date: type it like 2Dec26 or 2026-12-02, or leave it empty."
        if d > (today or date.today()):
            return "That date is still to come: type the day it was sent."
    return ""


def ledger_problem(name: str, day: str, need_name: bool, today=None, status: str = ledger.SENT) -> str:
    """Why the ledger dialog's OK is greyed ('' when it can go). The date counts only for a row marked sent."""
    if need_name and not name.strip():
        return "Give the row a name (what was sent, e.g. Times of maximum)."
    return date_problem(day, today) if status == ledger.SENT else ""


def ledger_dialog(app, title: str, intro: str, to: str = "", day: str = "", ref: str = "", name: str | None = None,
                  status: str | None = None, many: bool = False, usual: str = ""):
    """Mark sent… / Add a row…: Sent to, the date (empty = not known) and a reference; for a new row also its name
    and status. many: several rows at once, where an empty box keeps what each row already says. Returns
    {"to", "day" (date or None), "ref"[, "name", "status"]} or None (Cancel / Escape).
    Tests answer with a dict in app.answers (its keys override the defaults; day as text) or None."""
    need_name = name is not None

    def result(vals: dict) -> dict:
        st = vals.get("status") or ledger.PENDING
        out = {"to": ledger.one_line(vals["to"]), "ref": ledger.one_line(vals["ref"]),
               "day": catalogue.parse_day(vals["day"]) if vals["day"].strip() and (
                   not need_name or st == ledger.SENT) else None}
        if need_name:
            out["name"] = ledger.one_line(vals["name"])
            out["status"] = st
        return out
    if getattr(app, "testing", False) and getattr(app, "answers", None) is not None:
        ans = app.answers.pop(0) if app.answers else None
        app.asked.append((title, intro))
        if ans is None:
            return None
        vals = {"to": to, "day": day, "ref": ref, "name": name or "", "status": status or ledger.SENT, **ans}
        if ledger_problem(vals["name"], vals["day"], need_name, status=vals["status"] if need_name else ledger.SENT):
            return None                           # the OK button would have been greyed
        return result(vals)
    w = tk.Toplevel(app)
    w.title(title)
    w.transient(app)
    w.resizable(False, False)
    w.configure(background=style.CARD)
    body = ttk.Frame(w, style="Card.TFrame", padding=(px(w, 20), px(w, 16)))
    body.pack(fill=tk.BOTH, expand=True)
    ttk.Label(body, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, px(w, 6)))
    ttk.Label(body, text=intro, style="Card.TLabel", wraplength=px(w, 520), justify=tk.LEFT).pack(anchor="w")
    grid = ttk.Frame(body, style="Card.TFrame")
    grid.pack(anchor="w", fill=tk.X, pady=(px(w, 12), 0))
    vars_ = {"name": tk.StringVar(value=name or ""), "to": tk.StringVar(value=to), "day": tk.StringVar(value=day),
             "ref": tk.StringVar(value=ref), "status": tk.StringVar(value=status or ledger.SENT)}
    pad = (px(w, 8), 0)

    def hint(r, text):
        ttk.Label(grid, text=text, style="Hint.TLabel").grid(row=r, column=1, sticky="w", padx=pad)
    r = 0
    first = None
    if need_name:
        ttk.Label(grid, text="What was sent", style="Bold.TLabel").grid(row=r, column=0, sticky="w", pady=px(w, 3))
        first = ttk.Entry(grid, textvariable=vars_["name"], width=40)
        first.grid(row=r, column=1, sticky="w", padx=pad)
        r += 1
    ttk.Label(grid, text="Sent to", style="Bold.TLabel").grid(row=r, column=0, sticky="w", pady=px(w, 3))
    cb = ttk.Combobox(grid, textvariable=vars_["to"], values=ledger.PLACES, width=38)
    cb.grid(row=r, column=1, sticky="w", padx=pad)
    first = first or cb
    r += 1
    if many or usual:
        hint(r, "Empty: each row keeps its own place." if many else f"Empty: its usual place, {usual}.")
        r += 1
    if need_name:
        ttk.Label(grid, text="Status", style="Bold.TLabel").grid(row=r, column=0, sticky="w", pady=px(w, 3))
        sr = ttk.Frame(grid, style="Card.TFrame")
        sr.grid(row=r, column=1, sticky="w", padx=pad)
        for val in ledger.STATUSES:
            ttk.Radiobutton(sr, text=STATUS_WORDS[val].replace("✔ ", ""), value=val, variable=vars_["status"],
                            style="Card.TRadiobutton").pack(side=tk.LEFT, padx=(0, px(w, 12)))
        r += 1
    ttk.Label(grid, text="Date", style="Bold.TLabel").grid(row=r, column=0, sticky="w", pady=px(w, 3))
    dr = ttk.Frame(grid, style="Card.TFrame")
    dr.grid(row=r, column=1, sticky="w", padx=pad)
    day_entry = ttk.Entry(dr, textvariable=vars_["day"], width=12)
    day_entry.pack(side=tk.LEFT)
    ttk.Label(dr, text="  e.g. 2Dec26; " + ("empty: each row keeps its own date" if many else "empty when not known")
              + (" (only for Sent)" if need_name else ""), style="Hint.TLabel").pack(side=tk.LEFT)
    r += 1
    ttk.Label(grid, text="Reference / note", style="Bold.TLabel").grid(row=r, column=0, sticky="w", pady=px(w, 3))
    ttk.Entry(grid, textvariable=vars_["ref"], width=40).grid(row=r, column=1, sticky="w", padx=pad)
    hint(r + 1, "Empty: each row keeps its own reference." if many else
         "e.g. a WebObs submission, an ExoFOP tag, a DOI or who it was emailed to")
    why = tk.StringVar()
    why_label = ttk.Label(body, textvariable=why, style="Warn.TLabel", wraplength=px(w, 520))
    answer = {"vals": None}

    def st() -> str:
        return vars_["status"].get() if need_name else ledger.SENT

    def problem() -> str:
        return ledger_problem(vars_["name"].get(), vars_["day"].get(), need_name, status=st())

    def ok(_e=None):
        if problem():
            return "break"
        answer["vals"] = {k: v.get() for k, v in vars_.items()}
        w.destroy()
        return "break"

    def cancel(_e=None):
        w.destroy()
        return "break"
    btns = ttk.Frame(body, style="Card.TFrame")
    btns.pack(anchor="e", pady=(px(w, 12), 0))
    cancel_b = ttk.Button(btns, text="Cancel", command=cancel)
    cancel_b.pack(side=tk.LEFT)
    cancel_b.bind("<Return>", cancel)                 # Enter on Cancel cancels (never the green button)
    okb = style.green_button(btns, "Add the row" if need_name else "Mark sent", ok)
    okb.pack(side=tk.LEFT, padx=(px(w, 8), 0))
    Tip(okb, problem)

    def watch(*_):
        dp = date_problem(vars_["day"].get()) if st() == ledger.SENT else ""
        why.set(f"⚠ {dp}" if dp else "")             # a missing name shows on the greyed button's hover only
        try:                                          # shown only when it has something to say (no empty sliver)
            if dp:
                why_label.pack(anchor="w", pady=(px(w, 8), 0), before=btns)
            else:
                why_label.pack_forget()
        except tk.TclError:
            pass
        try:
            okb.state(["disabled"] if problem() else ["!disabled"])
            day_entry.state(["!disabled"] if st() == ledger.SENT else ["disabled"])
        except tk.TclError:
            pass
    for v in vars_.values():
        v.trace_add("write", watch)
    watch()
    w.bind("<Escape>", cancel)
    w.bind("<Return>", ok)
    w.update_idletasks()
    try:
        x = app.winfo_rootx() + (app.winfo_width() - w.winfo_width()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - w.winfo_height()) // 3
        w.geometry(f"+{max(0, x)}+{max(0, y)}")
    except tk.TclError:
        pass
    first.focus_set()
    app._asking = True
    try:
        w.grab_set()
    except tk.TclError:
        pass
    try:
        app.wait_window(w)
    finally:
        app._asking = False
    return result(answer["vals"]) if answer["vals"] is not None else None


class Jobs:
    """Work in a thread, its result back on the main thread; every job shows on the busy bar with its words."""

    def __init__(self, app):
        self.app = app
        self.q: queue.Queue = queue.Queue()
        self.active = 0
        self.label = ""
        self.page = None
        self.cancel = threading.Event()
        # 1.2.0 (SHOBS-DATA #5): deleting the originals runs beside everything else (1.2.0–1.4.0 read each file again
        # first, which took minutes; 1.4.1 #8 reads nothing): it holds back only what could touch a source (Ingest) or
        # the library choice
        self.bg_active = 0
        self.bg_cancel = threading.Event()
        self._poll()

    @property
    def busy(self) -> bool:
        return self.active > 0

    @property
    def deleting(self) -> bool:
        """The originals are being deleted (a background job)."""
        return self.bg_active > 0

    def run(self, work, done, label: str, clear_status: bool = False, background: bool = False):
        """work(step, cancel) runs in a thread; done(result, exc) runs here. clear_status: a job the user started
        (scan, copy, delete, Run checks, Check again, Add folder) clears a plain leftover line; a background read
        never does, or it would wipe the answer a job just gave (shots 1.0.0: 'Checked 3 nights' vanished).
        background (1.2.0, #5): the job does not make the app busy (other pages and jobs go on); it has its own
        cancel (bg_cancel) and shows on the busy bar beside any other job (the bar shows every job's words)."""
        if background:
            self.bg_active += 1
            self.bg_cancel = threading.Event()
            cancel = self.bg_cancel
        else:
            self.active += 1
            self.label = label
            self.page = getattr(self.app, "page_index", None)   # the page that started it (it can be gone back to)
            self.cancel = threading.Event()
            cancel = self.cancel
        tok = self.app.busy_bar.begin(label + "…")
        # the bar's words take over from a plain leftover line (3 Dec shots: 'X goes to …' sat beside 'Copying …')
        try:
            if clear_status and style.kind_of(self.app.status_var.get()) == "ok":
                self.app.set_status("")
        except (AttributeError, tk.TclError):
            pass

        def step(text):
            self.q.put(("words", tok, str(text).rstrip(".…") + "…"))

        def target():
            try:
                self.q.put(("done", (done, tok, background), (work(step, cancel), None)))
            except Exception as exc:
                settings.log(f"{label} failed: {exc!r}\n{traceback.format_exc()}")
                self.q.put(("done", (done, tok, background), (None, exc)))
        threading.Thread(target=target, daemon=True).start()
        self.app.refresh_gates()

    def _poll(self):
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == "words":
                    self.app.busy_bar.words(a, b)
                    continue
                if kind == "call":                     # a worker's small update for the window, run here
                    try:
                        a()
                    except Exception:
                        self.app.report_callback_exception(*sys.exc_info())
                    continue
                done, tok, bg = a
                if bg:
                    self.bg_active -= 1
                else:
                    self.active -= 1
                self.app.busy_bar.end(tok)
                try:
                    done(*b)
                except Exception:
                    self.app.report_callback_exception(*sys.exc_info())
                self.app.refresh_gates()
        except queue.Empty:
            pass
        try:
            self.app.after(60, self._poll)
        except tk.TclError:
            pass

    def later(self, fn):
        """From a worker thread: run fn() on the main thread at the next poll."""
        self.q.put(("call", fn, None))

    def wait(self, timeout: float = 60.0) -> bool:
        """Tests: pump the event loop until no job is running."""
        import time
        t0 = time.time()
        while (self.active or self.bg_active) and time.time() - t0 < timeout:
            self.app.update()
            time.sleep(0.02)
        self.app.update()
        return not (self.active or self.bg_active)


# ---- Settings (and the first run) -----------------------------------------------------------------------------------
class SettingsPage:
    def __init__(self, app: "App", parent):
        self.app = app
        self._hint_job = None
        self._opened = 0.0
        self._lines_for = None
        f = self.frame = ttk.Frame(parent, style="Card.TFrame")
        self.intro = tk.StringVar()
        ttk.Label(f, textvariable=self.intro, style="Card.TLabel", wraplength=px(f, 760), justify=tk.LEFT).pack(
            anchor="w", pady=(0, px(f, 12)))
        row = ttk.Frame(f, style="Card.TFrame")
        row.pack(anchor="w", fill=tk.X)
        ttk.Label(row, text="Library folder", style="Bold.TLabel", width=16).pack(side=tk.LEFT)
        self.library = tk.StringVar(value=app.prefs.get("library") or "")
        e = ttk.Entry(row, textvariable=self.library, width=60)
        e.pack(side=tk.LEFT, padx=(0, px(f, 8)))
        e.bind("<KeyRelease>", lambda _e: self.update_hint())
        ttk.Button(row, text="Browse…", command=self.browse).pack(side=tk.LEFT)
        self.hint = tk.StringVar()
        ttk.Label(f, textvariable=self.hint, style="Hint.TLabel", wraplength=px(f, 760), justify=tk.LEFT).pack(
            anchor="w", padx=(px(f, 132), 0), pady=(px(f, 4), px(f, 12)))
        box = ttk.LabelFrame(f, text="Night folder names", style="Group.TLabelframe", padding=px(f, 12))
        box.pack(anchor="w", fill=tk.X, pady=(0, px(f, 12)))
        self.night_style = tk.StringVar(value=app.prefs.get("night_style", "start"))
        for key, words in (("start", "29Nov26  (the date the night starts: the observing convention)"),
                           ("both", "29-30Nov26  (both dates)"), ("iso", "2026-11-29")):
            ttk.Radiobutton(box, text=words, value=key, variable=self.night_style,
                            style="Card.TRadiobutton").pack(anchor="w", pady=px(f, 1))
        ttk.Label(box, text="A night runs noon to noon in local time, so frames from 04:00 on 30 Nov file under 29 Nov. "
                            "A night folder already there is used whatever its style.",
                  style="Hint.TLabel", wraplength=px(f, 720), justify=tk.LEFT).pack(anchor="w", pady=(px(f, 6), 0))
        # 1.1.0 (Fable review DATA-10): the site's clock, for sites whose civil date is not the solar one
        zrow = ttk.Frame(box, style="Card.TFrame")
        zrow.pack(anchor="w", pady=(px(f, 8), 0))
        ttk.Label(zrow, text="Local time at the telescope: UTC", style="Card.TLabel").pack(side=tk.LEFT)
        off = app.prefs.get("site_utc_offset")
        self.utc_offset = tk.StringVar(value="" if off is None else f"{off:+g}")
        ze = ttk.Entry(zrow, textvariable=self.utc_offset, width=6, justify=tk.RIGHT)
        ze.pack(side=tk.LEFT, padx=px(f, 6))
        self.utc_offset.trace_add("write", lambda *_a: self.app.refresh_gates())
        ttk.Label(zrow, text="hours (standard time)", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Label(box, text="Leave it empty and the local time comes from the longitude in the frames (SITELONG), "
                            "right almost everywhere. Fill it in where the date at the telescope is a day off that, "
                            "near the date line (Samoa +13, Kiritimati +14, Chatham Islands +12.75), or when the "
                            "capture program writes no longitude. Frames from another site (3 hours or more away) keep their own.",
                  style="Hint.TLabel", wraplength=px(f, 720), justify=tk.LEFT).pack(anchor="w", pady=(px(f, 4), 0))
        # Flats: not on the first-run page (one thing at a time there, and the page stays short)
        self.fbox = ttk.LabelFrame(f, text="Flats", style="Group.TLabelframe", padding=px(f, 12))
        frow = ttk.Frame(self.fbox, style="Card.TFrame")
        frow.pack(anchor="w", fill=tk.X)
        ttk.Label(frow, text="Flats go with lights within", style="Card.TLabel").pack(side=tk.LEFT)
        self.flat_focus = tk.StringVar(value=str(app.prefs.get("flat_focus_steps", settings.FLAT_FOCUS_DEFAULT)))
        fe = ttk.Entry(frow, textvariable=self.flat_focus, width=8, justify=tk.RIGHT)
        fe.pack(side=tk.LEFT, padx=px(f, 6))
        self.flat_focus.trace_add("write", lambda *_a: self.app.refresh_gates())   # typing, pasting, any change
        ttk.Label(frow, text="focuser steps of their focus.", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Label(self.fbox, text="Dust on a camera window or filter that moves with the camera looks the same at any "
                                  "focus; this matters only for dust on optics that stay put, such as a fixed reducer. "
                                  "Chapter 7 of the manual says how to choose it.",
                  style="Hint.TLabel", wraplength=px(f, 620), justify=tk.LEFT).pack(anchor="w", fill=tk.X,
                                                                                   pady=(px(f, 6), 0))
        # M5: the quality check's limits (John, 3 Dec 2026: every QC limit lives here)
        self.qbox = ttk.LabelFrame(f, text="Quality check (used the next time you press Run checks or Check again)",
                                   style="Group.TLabelframe", padding=px(f, 12))
        self.qvars: dict = {}
        rows = (("qc_cloud_mag", "A frame is cloud-hit when its stars lose", "mag",
                 "Against the night's clearest frames. 0.5 mag is about 37% of the light gone."),
                ("qc_marginal_pct", "Night is Marginal when cloud-hit frames pass", "%",
                 "Below this, with nothing else wrong: Worth reducing."),
                ("qc_bother_pct", "Night is Not worth reducing when cloud-hit frames pass", "%", ""),
                ("qc_min_usable", "… or when usable frames are fewer than", "frames",
                 "Usable: not cloud-hit, has stars, target on the frame, under the linear limit."),
                ("qc_gap_min", "Note a gap between frames longer than", "min",
                 "A gap where the field turns is named as the meridian flip."),
                ("qc_grow_pct", "Note frames whose stars grow by more than", "%",
                 "Star size against the night's typical: focus drift, dew or seeing."),
                ("qc_elong", "Note stars stretched more than", "× round",
                 "Tracking or wind. Skipped when the stars are defocused donuts."),
                ("qc_drift_px", "Night is Marginal when the field drifts more than", "px",
                 "Stars near the edge may leave the frame. A meridian flip or a recenter is not drift."))
        grid = ttk.Frame(self.qbox, style="Card.TFrame")
        grid.pack(anchor="w", fill=tk.X)
        for r, (key, words, unit, hint) in enumerate(rows):
            ttk.Label(grid, text=words, style="Card.TLabel").grid(row=r, column=0, sticky="w", pady=px(f, 2))
            v = tk.StringVar(value=self._qc_text(key, app.prefs))
            v.trace_add("write", lambda *_a: self.app.refresh_gates())
            self.qvars[key] = v
            ttk.Entry(grid, textvariable=v, width=7, justify=tk.RIGHT).grid(row=r, column=1, padx=px(f, 6))
            ttk.Label(grid, text=unit, style="Card.TLabel").grid(row=r, column=2, sticky="w")
            ttk.Label(grid, text=hint, style="Hint.TLabel").grid(row=r, column=3, sticky="w", padx=(px(f, 12), 0))
        lrow = ttk.Frame(self.qbox, style="Card.TFrame")
        lrow.pack(anchor="w", fill=tk.X, pady=(px(f, 8), 0))
        ttk.Label(lrow, text="Linear limit for the target's peak:", style="Card.TLabel").pack(side=tk.LEFT)
        self.qc_linear = tk.StringVar(value=qc.limits(app.prefs)["qc_linear"])
        self.qc_linear.trace_add("write", lambda *_a: self.app.refresh_gates())
        ttk.Radiobutton(lrow, text="from the SHOBS-FLUX camera profile", value="flux", variable=self.qc_linear,
                        style="Card.TRadiobutton").pack(side=tk.LEFT, padx=(px(f, 8), 0))
        ttk.Radiobutton(lrow, text="typed:", value="typed", variable=self.qc_linear,
                        style="Card.TRadiobutton").pack(side=tk.LEFT, padx=(px(f, 12), 0))
        self.qc_linear_adu = tk.StringVar(value=str(qc.limits(app.prefs)["qc_linear_adu"] or ""))
        self.qc_linear_adu.trace_add("write", lambda *_a: self.app.refresh_gates())
        self.adu_entry = ttk.Entry(lrow, textvariable=self.qc_linear_adu, width=9, justify=tk.RIGHT)
        self.adu_entry.pack(side=tk.LEFT, padx=px(f, 4))
        ttk.Label(lrow, text="ADU", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Label(self.qbox, text="With no FLUX profile for the frames' camera, the typed number is used (and with "
                                  "none typed, the target's brightness is listed but not judged).",
                  style="Hint.TLabel", wraplength=px(f, 720), justify=tk.LEFT).pack(anchor="w", pady=(px(f, 4), 0))
        self.qc_defaults_button = ttk.Button(self.qbox, text="Restore QC defaults", command=self.qc_defaults)
        self.qc_defaults_button.pack(anchor="w", pady=(px(f, 8), 0))
        app.gates.add(self.qc_defaults_button, lambda: "" if any(
            self.qvars[k].get().strip() != self._qc_text(k, {}) for k in qc.LIMITS) or self.qc_linear.get() != "flux"
            or self.qc_linear_adu.get().strip() else "These are the defaults.")
        self.save_button = style.green_button(f, "Save", self.save)
        self.save_button.pack(anchor="w", pady=(0, px(f, 12)))
        self.where = tk.StringVar()
        ttk.Label(f, textvariable=self.where, style="Card.TLabel", wraplength=px(f, 760), justify=tk.LEFT).pack(
            anchor="w")
        self._fbox_shown = False
        app.gates.add(self.save_button, self.save_why)
        self.update_hint()

    @staticmethod
    def _qc_text(key: str, prefs: dict) -> str:
        v = qc.limit(prefs, key)
        return f"{v:g}" if isinstance(v, float) else str(v)

    def qc_values(self):
        """The QC boxes as checked values, or (None, the reason) for the first box that can't be used."""
        out = {}
        for key, (_d, lo, hi, whole, name) in qc.LIMITS.items():
            t = self.qvars[key].get().strip().replace(",", "")
            if not re.fullmatch(r"[0-9]+(\.[0-9]*)?|\.[0-9]+", t):
                return None, "Each quality-check box needs a number."
            try:
                v = float(t)
            except (ValueError, OverflowError):
                return None, "Each quality-check box needs a number."
            if not math.isfinite(v):
                return None, "Each quality-check box needs a number."
            if whole and v != int(v):
                return None, "The % boxes, frames and minutes need whole numbers."
            if not (lo <= v <= hi):
                return None, f"The {name} box must be {lo:g} to {hi:g}."
            out[key] = int(v) if whole else round(v, 3)
        if out["qc_bother_pct"] <= out["qc_marginal_pct"]:
            return None, "The Not worth reducing share must be bigger than the Marginal share."
        out["qc_linear"] = self.qc_linear.get()
        adu = self.qc_linear_adu.get().strip()
        out["qc_linear_adu"] = qc.linear_typed(adu) if adu else None
        if adu and out["qc_linear_adu"] is None:
            return None, "The typed linear limit must be a whole number of ADU, 100 or more."
        if out["qc_linear"] == "typed" and out["qc_linear_adu"] is None:
            return None, "Type the linear limit (ADU), or choose the SHOBS-FLUX camera profile."
        return out, ""

    def qc_defaults(self):
        for k in qc.LIMITS:
            self.qvars[k].set(self._qc_text(k, {}))
        self.qc_linear.set("flux")
        self.qc_linear_adu.set("")

    def qc_changed(self) -> bool:
        vals, _why = self.qc_values()
        if vals is None:
            return True
        now = qc.limits(self.app.prefs)
        return any(vals[k] != now[k] for k in vals)

    @property
    def first_run(self) -> bool:
        return not self.app.prefs.get("library")

    def refresh(self):
        import time
        self._opened = time.time()                 # only answers from after the page opened
        if self.first_run and self._fbox_shown:
            self.fbox.pack_forget()
            self.qbox.pack_forget()
            self._fbox_shown = False
        elif not self.first_run and not self._fbox_shown:
            self.fbox.pack(anchor="w", fill=tk.X, pady=(0, px(self.frame, 12)), before=self.save_button)
            self.qbox.pack(anchor="w", fill=tk.X, pady=(0, px(self.frame, 12)), before=self.save_button)
            self._fbox_shown = True
        if self.first_run:
            self.intro.set("Welcome. Pick the folder SHOBS-DATA copies every night's frames into: your library. It can "
                           "be any drive or folder; SHOBS-DATA never assumes one.")
            self.save_button.configure(text="Use this library")
        else:
            self.intro.set("")
            self.save_button.configure(text="Save")
        self.update_hint()

    def browse(self):
        p = filedialog.askdirectory(parent=self.app, title="Choose your library folder",
                                    initialdir=self.library.get() or os.path.expanduser("~"))
        if p:
            lib = os.path.normpath(p)
            self.library.set(lib)
            self.app.probe.now(lib, *[os.path.join(lib, w) for w in ingest.WORK_DIRS])
            self.update_hint()

    def save_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if self.app.jobs.deleting:
            return DELETING_WHY
        p = self.library.get().strip()
        if not p:
            return "Pick the library folder first."
        there = self.app.probe.is_dir(p)
        if there is None:
            return "Looking for that folder…"
        if not there:
            return "That folder does not exist. Pick one that does (or make it first)."
        n = self.flat_focus_value()
        if n is None:
            return "The flat focus window must be a whole number of steps, 1 or more."
        if self.utc_offset.get().strip() and settings.utc_offset(self.utc_offset.get()) is None:
            return "The UTC offset must be a number of hours from -12 to +14 (quarter hours: +5.75), or empty."
        if not self.first_run:
            _vals, why = self.qc_values()
            if why:
                return why
        if (p == (self.app.prefs.get("library") or "") and self.night_style.get() == self.app.prefs.get("night_style")
                and n == self.app.prefs.get("flat_focus_steps") and not self.first_run and not self.qc_changed()
                and settings.utc_offset(self.utc_offset.get()) == self.app.prefs.get("site_utc_offset")):
            return "Nothing has changed."
        return ""

    def flat_focus_value(self):
        """The window typed, as a whole number 1-1,000,000 ("1,250" allowed); None for anything else."""
        t = self.flat_focus.get().strip()
        if not re.fullmatch(r"[0-9]{1,7}|[0-9]{1,3}(,[0-9]{3})+", t):
            return None
        n = int(t.replace(",", ""))
        return n if 1 <= n <= 1_000_000 else None

    def update_hint(self):
        p = self.library.get().strip()
        since = self._opened
        there = self.app.probe.is_dir(p, since) if p else False
        subs = [self.app.probe.is_dir(os.path.join(p, w), since) for w in ingest.WORK_DIRS] if there else []
        if there is None or None in subs:          # fresh answers on their way: look again shortly
            if self._lines_for != p:               # lines made for another path: never leave them under this one
                self.hint.set("")
                self.where.set("")
                self._lines_for = None
            if self._hint_job is None:
                self._hint_job = self.frame.after(250, self._hint_again)
            return
        if p and there:
            have = [w for w, ok in zip(ingest.WORK_DIRS, subs) if ok]
            if have:
                said = have[0] if len(have) == 1 else ", ".join(have[:-1]) + " and " + have[-1]
                self.hint.set(f"Found {said} here. New nights go into them; nothing already here is moved "
                              "or renamed.")
            else:
                self.hint.set("Exoplanet, Variables and Discovery folders will be made here as nights come in.")
            self.where.set(f"Darks and bias serve every kind of work, so they go to two folders at the top of the "
                           f"library: {os.path.join(p, 'Darks')} (one folder per exposure, e.g. 120 Sec) and "
                           f"{os.path.join(p, 'Bias')}. A new set replaces the old one, after you agree. Flats stay "
                           "with their night.")
        else:
            self.hint.set("")
            self.where.set("")
        self._lines_for = p
        self.app.refresh_gates()

    def _hint_again(self):
        self._hint_job = None
        self.update_hint()

    def save(self):
        self.app.probe.now(self.library.get().strip())
        if self.save_why():
            return
        first = self.first_run
        new_library = os.path.normpath(self.library.get().strip()) != (self.app.prefs.get("library") or "")
        if new_library and not self.app.catalogue_page.keep_or_lose_note():
            return
        changed = (new_library
                   or self.night_style.get() != self.app.prefs.get("night_style")
                   or self.flat_focus_value() != self.app.prefs.get("flat_focus_steps")
                   or settings.utc_offset(self.utc_offset.get()) != self.app.prefs.get("site_utc_offset"))
        self.app.prefs["library"] = os.path.normpath(self.library.get().strip())
        if settings.utc_offset(self.utc_offset.get()) != self.app.prefs.get("site_utc_offset"):
            self.app.catalogue_page.stale = True          # its nights are dated again by the new site clock
        self.app.prefs["site_utc_offset"] = settings.utc_offset(self.utc_offset.get())
        ingest.SITE["utc_offset"] = self.app.prefs["site_utc_offset"]
        ingest.SITE["night_style"] = self.night_style.get()      # R1-2: the style just chosen, not the old one
        off = self.app.prefs["site_utc_offset"]
        self.utc_offset.set("" if off is None else f"{off:+g}")
        self.app.prefs["night_style"] = self.night_style.get()
        self.app.prefs["flat_focus_steps"] = self.flat_focus_value()
        qc_now = not first and self.qc_changed()
        if not first:
            self.app.prefs.update(self.qc_values()[0])
            for k in qc.LIMITS:                             # the boxes show what is used
                self.qvars[k].set(self._qc_text(k, self.app.prefs))
        if settings.save(self.app.prefs):
            self.app.set_status(f"Library: {self.app.prefs['library']}")
        else:
            self.app.set_status(f"✖ The settings could not be saved in {settings.settings_path()}.")
        settings.log(f"library {self.app.prefs['library']}, night style {self.app.prefs['night_style']}, "
                     f"flat focus window {self.app.prefs['flat_focus_steps']} steps, site clock "
                     f"{'by longitude' if self.app.prefs['site_utc_offset'] is None else 'UTC%+g' % self.app.prefs['site_utc_offset']}"
                     + (f"; quality-check limits {qc.limits(self.app.prefs)}" if qc_now else ""))
        if changed:
            self.app.ingest_page.reset("Settings changed: scan the source again.")
        if new_library:
            self.app.catalogue_page.library_changed()
        self.app.show_library()
        self.app.refresh_steps()
        if first:
            self.app.show_page(0, keep_status=True)
        self.app.refresh_gates()


# ---- Ingest ---------------------------------------------------------------------------------------------------------
TICK_ON, TICK_OFF = "☑", "☐"
COLS = ("copy", "night", "target", "work", "lights", "flats", "darks", "bias", "checks", "dest", "state")
HEADS = {"copy": "Copy", "night": "Night", "target": "Target", "work": "Work", "lights": "Lights", "flats": "Flats",
         "darks": "Darks", "bias": "Bias", "checks": "Checks", "dest": "Goes to", "state": "State"}


class NameFixDialog:
    """M2: the lights filed by where they point, one tick per group: ticked = filed by pointing (the default),
    unticked = filed by their OBJECT name. 1.4.0 (#7): the window is Fixes…, and lights the camera saved as flats are
    its second part, one tick per run: ticked = filed as lights. OK rescans when anything changed (on_ok(keep), or
    on_ok(keep, types) when the scan found lights saved as flats); Cancel / Escape changes nothing."""

    def __init__(self, app: "App", plan, on_ok):
        self.app, self.plan, self.on_ok = app, plan, on_ok
        w = self.win = tk.Toplevel(app)
        w.title("Fixes")
        w.transient(app)
        w.configure(background=style.CARD)
        body = ttk.Frame(w, style="Card.TFrame", padding=px(app, 16))
        body.pack(fill=tk.BOTH, expand=True)
        cut_ = any(fx.kind == "cut" for fx in plan.fixes)
        carry_ = any(fx.kind != "cut" for fx in plan.fixes)
        intro = []
        if carry_:
            intro.append("Some lights kept the name of the lights before them although the telescope had moved more "
                         "than 1° onto another known target: the ASIAIR Autorun kept the last target's name.")
        if cut_:                                      # 1.2.0 (nit 4)
            intro.append("Some lights carry a name the camera cut short (the ASIAIR keeps 20 characters of a name): "
                         "they go to the target of the whole name, where its pointing is known to agree.")
        if plan.fixes:
            intro.append("Each group is filed as the last column says; untick one to file it by its name as shot "
                         "instead.")
        if any(fx.library for fx in plan.fixes):      # Fable D120R4-2
            intro.append("A grayed row is already in the library as its last column says (an earlier ingest, a "
                         "merged night, or a CHECKSUM card), so it is filed the same way again and its tick cannot "
                         "be changed.")
        if intro:
            ttk.Label(body, text=" ".join(intro),
                      style="Card.TLabel", wraplength=px(app, 820), justify=tk.LEFT).pack(anchor="w", fill=tk.X)
        many = len(plan.fixes) + len(plan.type_fixes) > 6
        holder = ttk.Frame(body, style="Card.TFrame")
        holder.pack(fill=tk.BOTH, expand=True, pady=(px(app, 12), px(app, 8)))
        canvas = tk.Canvas(holder, background=style.CARD, highlightthickness=0, borderwidth=0)
        grid = ttk.Frame(canvas, style="Card.TFrame")
        win_id = canvas.create_window(0, 0, window=grid, anchor="nw")
        if many:                                          # a long list scrolls instead of running off the screen
            sb = ttk.Scrollbar(holder, orient=tk.VERTICAL, command=canvas.yview)
            canvas.configure(yscrollcommand=sb.set)
            sb.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        def sized(_e=None):
            grid.update_idletasks()
            w_, h_ = grid.winfo_reqwidth(), grid.winfo_reqheight()
            canvas.configure(scrollregion=(0, 0, w_, h_), width=w_,
                             height=min(h_, px(app, 360)) if many else h_)
            canvas.itemconfigure(win_id, width=w_)
        grid.bind("<Configure>", sized)
        if many:
            def wheel(e):
                step_ = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
                canvas.yview_scroll(step_ * 3, "units")
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.win.bind(ev, wheel, add="+")
        heads = ("Fix", "Frames", "Named", "Points at", "How far", "Filed as")
        if plan.fixes:
            for c, t in enumerate(heads):
                ttk.Label(grid, text=t, style="Bold.TLabel").grid(row=0, column=c, sticky="w", padx=px(app, 6),
                                                                  pady=(0, px(app, 4)))
        self.vars = []
        self.type_vars = []
        for r, fx in enumerate(plan.fixes, start=1):
            v = tk.BooleanVar(value=fx.on)
            self.vars.append((v, fx))
            cb = ttk.Checkbutton(grid, variable=v, style="Card.TCheckbutton")
            cb.grid(row=r, column=0, padx=px(app, 6), sticky="nw")
            if fx.library:                            # Fable D120R4-2: the library decides; grayed, not ticked
                cb.state(["disabled"])
            when = ""
            if fx.first and fx.last:
                lo, hi = local_hm(fx.first, fx.night_lon), local_hm(fx.last, fx.night_lon)
                when = f", {lo}–{hi}" if lo != hi else f", {lo}"
            cells = (f"{ingest.nof(len(fx.paths), 'light')}{when}",
                     fx.shot_as,
                     ra_dec_words(fx.ra, fx.dec) if fx.ra is not None and fx.dec is not None else "not in the header",
                     (f"{fx.to_deg:.2f}° from {fx.filed_as}" if fx.to_deg is not None else
                      "no pointing to compare")                  # Fable D120R2-6, D120R3-7: either side
                     + ("\n(the name cut short)" if fx.kind == "cut" else
                        f"\n{fx.off_deg:.1f}° from your library's {fx.shot_as}" if fx.kind == "first" else
                        f"\n{fx.off_deg:.1f}° from the {fx.shot_as} lights before"),
                     (f"{fx.filed_as}\n(already in the library under the whole name)" if fx.lib_fixed and fx.kind == "cut" else
                      f"{fx.filed_as}\n(already in the library with this target)" if fx.lib_fixed else
                      f"{fx.filed_as}\n(already in the library, OBJECT as shot)" if fx.library else
                      f"{fx.filed_as}\n(OBJECT {fx.new_obj}, as in the library)"          # Fable D120R7-5
                      if fx.new_obj and fx.new_obj != fx.filed_as and fx.kind != "cut" and
                      ingest.is_cut_of(fx.new_obj, fx.filed_as) else
                      fx.filed_as + ("\n(OBJECT left as shot)" if not fx.new_obj else
                                    "" if not fx.kept_obj else
                                    "\n(OBJECT left as shot)" if fx.kept_obj >= len(fx.paths) else
                                    f"\n(OBJECT left as shot for {fx.kept_obj})")))
            for c, t in enumerate(cells, start=1):         # Fable D120R5-4: a library row reads grayed
                ttk.Label(grid, text=t, style="Hint.TLabel" if fx.library else "Card.TLabel",
                          justify=tk.LEFT).grid(row=r, column=c, sticky="nw",
                                                                                    padx=px(app, 6),
                                                                                    pady=px(app, 3))
        if plan.type_fixes:                               # 1.4.0 (#7): lights the camera saved as flats
            r0 = len(plan.fixes) + 1
            if plan.fixes:
                ttk.Separator(grid, orient=tk.HORIZONTAL).grid(row=r0, column=0, columnspan=6, sticky="ew",
                                                               pady=px(app, 8))
                r0 += 1
            ttk.Label(grid, text="Lights saved as flats", style="Bold.TLabel").grid(
                row=r0, column=0, columnspan=6, sticky="w", padx=px(app, 6))
            ttk.Label(grid, text="These frames are labeled Flat, but they look like lights: the ASIAIR was left in "
                                 "Flat mode. A ticked group is filed as lights of the target in the last column; "
                                 "untick one to keep it as flats. A group is ticked at first only when every sign "
                                 "says lights (✔ says lights, ✖ says flat, – can't tell).",
                      style="Card.TLabel", wraplength=px(app, 800), justify=tk.LEFT).grid(
                row=r0 + 1, column=0, columnspan=6, sticky="w", padx=px(app, 6), pady=(px(app, 2), px(app, 6)))
            for c, t in enumerate(("Fix", "Frames", "Signs", "", "Points at", "Filed as")):
                if t:
                    ttk.Label(grid, text=t, style="Bold.TLabel").grid(row=r0 + 2, column=c, sticky="w",
                                                                      padx=px(app, 6), pady=(0, px(app, 4)))
            for r, tx in enumerate(plan.type_fixes, start=r0 + 3):
                v = tk.BooleanVar(value=tx.on)
                self.type_vars.append((v, tx))
                ttk.Checkbutton(grid, variable=v, style="Card.TCheckbutton").grid(row=r, column=0, padx=px(app, 6),
                                                                                  sticky="nw")
                when = ""
                if tx.first and tx.last:
                    lo, hi = local_hm(tx.first, tx.night_lon), local_hm(tx.last, tx.night_lon)
                    when = f"\n{lo}–{hi}" if lo != hi else f"\n{lo}"
                mark = {True: "✔", False: "✖", None: "–"}
                signs = "\n".join(f"{mark[val]} {words}" for _k, val, words in tx.signs)
                exp = f", {ingest._exp_words(tx.exptime)}" if tx.exptime is not None else ""
                filed = tx.filed_as + ("" if tx.known else "\n(no known target there)") + (
                    "" if tx.agree else f"\n(⚠ {tx.doubt()})")
                cells = ((1, f"{ingest.nof(tx.n, 'flat')}{exp}{when}", 1),
                         (2, signs, 2),
                         (4, ra_dec_words(tx.ra, tx.dec) if tx.ra is not None else "not in the header", 1),
                         (5, filed, 1))
                for c, t, span in cells:
                    ttk.Label(grid, text=t, style="Card.TLabel", justify=tk.LEFT).grid(
                        row=r, column=c, columnspan=span, sticky="nw", padx=px(app, 6), pady=px(app, 3))
        hint = []
        if plan.fixes:
            hint.append("A fixed frame's library copy gets the new OBJECT, with the old name kept as ORIGOBJ in the "
                        "header.")
        if plan.type_fixes:
            hint.append("A flat filed as a light gets IMAGETYP Light in its library copy, with the type as shot kept "
                        "as ORIGTYPE, and OBJECT when it had none; a Flat_… file name becomes Light_….")
        hint.append("The frame on the source is never changed. Every fix goes in the ingest log.")
        ttk.Label(body, text=" ".join(hint),
                  style="Hint.TLabel", wraplength=px(app, 820), justify=tk.LEFT).pack(anchor="w", fill=tk.X)
        btns = ttk.Frame(body, style="Card.TFrame")
        btns.pack(fill=tk.X, pady=(px(app, 12), 0))
        style.green_button(btns, "OK", self.ok).pack(side=tk.RIGHT)
        ttk.Button(btns, text="Cancel", command=w.destroy).pack(side=tk.RIGHT, padx=(0, px(app, 8)))
        w.bind("<Escape>", lambda _e: w.destroy())
        w.bind("<Return>", lambda _e: self.ok())
        try:
            w.grab_set()
        except tk.TclError:
            pass

    def ok(self):
        keep = {p for v, fx in self.vars if not v.get() and not fx.library for p in fx.paths}
        self.win.destroy()
        if self.plan.type_fixes:
            self.on_ok(keep, {tx.paths[0]: bool(v.get()) for v, tx in self.type_vars})
        else:
            self.on_ok(keep)


def ra_dec_words(ra: float, dec: float) -> str:
    h = ra / 15.0
    hh, mm = int(h), int(round((h - int(h)) * 60))
    if mm == 60:
        hh, mm = (hh + 1) % 24, 0
    sign = "−" if dec < 0 else "+"
    d = abs(dec)
    dd, dm = int(d), int(round((d - int(d)) * 60))
    if dm == 60:
        dd, dm = dd + 1, 0
    return f"RA {hh:02d}h {mm:02d}m, Dec {sign}{dd}° {dm:02d}′"


def local_hm(when, lon=None) -> str:
    """hh:mm on the computer's clock, as the ASIAIR's file names and the Quality check page show times (John, 3 Dec
    2026: clock time everywhere). The night a frame belongs to still splits at local noon by the site's longitude;
    lon is kept for the callers and not used for the time shown."""
    try:
        return when.astimezone().strftime("%H:%M")
    except (ValueError, OverflowError, OSError, AttributeError):
        return ""


class NotesBox(ttk.Frame):
    """1.2.0 (Fable D120R3-1): the Ingest page's notes, as a label would show them, but never taller than the room it
    is given: past that it scrolls. set_style('Warn.TLabel' | 'Card.TLabel') colors it as those label styles."""

    def __init__(self, parent, var: tk.StringVar):
        super().__init__(parent, style="Card.TFrame")
        self.var = var
        self.text = tk.Text(self, wrap="word", height=1, relief="flat", borderwidth=0, highlightthickness=0,
                            font="TkDefaultFont", background=style.CARD, foreground=style.TEXT, cursor="arrow",
                            padx=0, pady=0, takefocus=0)
        self.sb = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.text.yview)
        self.text.configure(yscrollcommand=self.sb.set)
        self.text.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.text.configure(state="disabled")
        self.most = 0                                    # the height (pixels) it may take; 0: as tall as it needs
        var.trace_add("write", lambda *_a: self.show())
        self.text.bind("<Configure>", lambda _e: self.after_idle(self.size), add="+")
        self.show()

    def set_style(self, name: str):
        warn = name == "Warn.TLabel"
        self.text.configure(background=style.WARN_BG if warn else style.CARD,
                            foreground=style.WARN_FG if warn else style.TEXT)

    def cget_text(self) -> str:
        return self.var.get()

    def show(self):
        try:
            self.text.configure(state="normal")
            self.text.delete("1.0", tk.END)
            self.text.insert("1.0", self.var.get())
            self.text.configure(state="disabled")
            self.size()
        except tk.TclError:
            pass

    def fit(self, most_px: int):
        self.most = max(0, int(most_px))
        self.size()

    def size(self):
        try:
            if not self.var.get():
                self.text.configure(height=1)
                self.sb.pack_forget()
                return
            line = max(1, tkfont.nametofont("TkDefaultFont").metrics("linespace"))
            try:
                need = int(self.text.count("1.0", "end-1c", "displaylines")[0]) + 1
            except (tk.TclError, TypeError, IndexError):
                need = self.var.get().count("\n") + 1
            fit = need if not self.most else max(2, min(need, self.most // line))
            if int(self.text.cget("height")) != fit:
                self.text.configure(height=fit)
            if fit < need:
                if not self.sb.winfo_manager():
                    self.sb.pack(side=tk.RIGHT, fill=tk.Y, before=self.text)
            elif self.sb.winfo_manager():
                self.sb.pack_forget()
        except tk.TclError:
            pass


class IngestPage:
    def __init__(self, app: "App", parent):
        self.app = app
        self.plan: ingest.Plan | None = None
        self.result: ingest.Result | None = None
        self.running = False
        f = self.frame = ttk.Frame(parent, style="Card.TFrame")
        row = ttk.Frame(f, style="Card.TFrame")
        row.pack(fill=tk.X)
        ttk.Label(row, text="Source", style="Bold.TLabel", width=8).pack(side=tk.LEFT)
        self.source = tk.StringVar(value=app.prefs.get("last_source") or "")
        self.source_entry = ttk.Entry(row, textvariable=self.source)
        self.source_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, px(f, 8)))
        self.source_entry.bind("<Return>", lambda _e: self.scan())
        self.browse_button = ttk.Button(row, text="Browse…", command=self.browse)
        self.browse_button.pack(side=tk.LEFT)
        app.gates.add(self.browse_button, lambda: "Wait for the running job to finish." if app.jobs.busy else
                      DELETING_WHY if app.jobs.deleting else "")
        self.zip_button = ttk.Button(row, text="Zip…", command=self.browse_zip)
        self.zip_button.pack(side=tk.LEFT, padx=(px(f, 6), 0))
        app.gates.add(self.zip_button, lambda: "Wait for the running job to finish." if app.jobs.busy else
                      DELETING_WHY if app.jobs.deleting else "",
                      "A zip of frames, such as a MicroObservatory (Exoplanet Watch) delivery")
        self.scan_button = ttk.Button(row, text="Scan", command=self.scan)
        self.scan_button.pack(side=tk.LEFT, padx=(px(f, 6), 0))
        app.gates.add(self.scan_button, self.scan_why, "Read the frames' headers again")
        self.scanned = tk.StringVar()
        ttk.Label(f, textvariable=self.scanned, style="Hint.TLabel").pack(anchor="w", padx=(px(f, 74), 0),
                                                                           pady=(px(f, 2), px(f, 8)))
        tf = ttk.Frame(f, style="Card.TFrame")
        tf.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(tf, columns=COLS, show="headings", selectmode="extended", height=8)
        widths = {"copy": 48, "night": 84, "target": 210, "work": 96, "lights": 56, "flats": 56, "darks": 56, "bias": 56,
                  "checks": 190, "dest": 220, "state": 180}
        for c in COLS:
            self.tree.heading(c, text=HEADS[c])
            num = c in ("lights", "flats", "darks", "bias")
            self.tree.column(c, width=px(f, widths[c]), anchor="center" if num or c == "copy" else "w",
                             stretch=c in ("dest", "target"))
        sb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        self.hsb = keep_columns(self.tree, tf, sb)
        style.fit_headings(self.tree)
        self._gave, self._extra_night = {}, 0           # the room the Night column took from the wide ones (fit_night)
        self._checks_min = int(self.tree.column("checks", "minwidth"))
        style.HeadingTips(self.tree, {
            "work": "Exoplanet, Variables or Discovery: the folder a new target goes under. Click a target's Work "
                    "to change it.",
            "dest": "The folder these frames go to, inside your library (shown at the lower left). Darks and bias go "
                    "to the library's Darks and Bias folders.",
            "copy": "Ticked rows are copied. Untick a row to leave its frames on the source (they show again next "
                    "scan). Click a box, or select rows (Ctrl or Shift for several) and press Space.",
            "night": "The local date the night starts (noon to noon): for flats, darks and bias the night they were "
                     "shot.",
            "checks": "What SHOBS-DATA checked for this row: lights filed by where they point, flats by focus, darks "
                      "against the library. The full sentence for anything not ✔ is in the notes below the table."})
        self.tree.bind("<ButtonRelease-1>", self.on_click, add="+")
        self.tree.bind("<space>", self.on_space)
        self.rows: dict = {}                             # iid → (group, FlatSet or None)
        self.tree.bind("<ButtonPress-1>", self._press, add="+")
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Configure>"):
            self.tree.bind(ev, lambda _e: self.close_work_box(), add="+")
        self.work_box = None
        self.notes = tk.StringVar()
        # 1.2.0 (Fable R2/R3): the buttons under the table always keep their room, the table keeps at least
        # TABLE_FLOOR_ROWS rows, and the notes take what is left, with their own scrollbar when they need more
        low = self.lower = ttk.Frame(f, style="Card.TFrame")
        low.pack(side=tk.BOTTOM, fill=tk.X, before=tf)
        self.tf = tf
        self.notes_label = NotesBox(low, self.notes)
        self.notes_label.pack(anchor="w", fill=tk.X, pady=(px(f, 10), px(f, 6)))
        self.extras = ttk.Frame(low, style="Card.TFrame")                    # Failed files…, Kept originals…, Merge…
        self.extras.pack(anchor="w", fill=tk.X)
        f.bind("<Configure>", lambda _e: self.fit_notes(), add="+")
        self.notes.trace_add("write", lambda *_a: self.frame.after_idle(self.fit_notes))
        self.failed_button = ttk.Button(self.extras, text="Failed files…", command=self.show_failed)   # DATA-13
        self.kept_button = ttk.Button(self.extras, text="Kept originals…", command=self.show_kept)    # D120-2
        self.delete_kept: list = []
        self.delete_lines: list = []                     # the last delete's outcome, kept in the notes
        btns = ttk.Frame(low, style="Card.TFrame")
        btns.pack(anchor="w", pady=(px(f, 6), 0))
        self.go_button = style.green_button(btns, "Copy and verify", self.go)
        self.go_button.pack(side=tk.LEFT)
        app.gates.add(self.go_button, self.go_why)
        self.cancel_button = ttk.Button(btns, text="Cancel", command=self.cancel)
        self.cancel_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        app.gates.add(self.cancel_button, self.cancel_why)
        self.fixes_button = ttk.Button(btns, text="Fixes…", command=self.show_fixes)
        self.fixes_button.pack(side=tk.LEFT, padx=(px(f, 24), 0))
        app.gates.add(self.fixes_button, self.fixes_why, "Lights filed under another name than the one they were "
                      "shot with (named for one target but pointing at another, or a name the camera cut short), "
                      "and lights the camera saved as flats")
        self.merge_button = ttk.Button(self.extras, text="Merge cut-name folders…", command=self.merge_cut)
        app.gates.add(self.merge_button, self.merge_why, "Move the nights in a folder named with a name the camera cut "
                      "short into the folder of the whole name")
        self.work_choice: dict = {}                      # (target label, night) → Work the user chose (kept over a rescan)
        self.keep_names: set = set()                     # lights the user wants filed by their name
        self.type_choice: dict = {}                      # 1.4.0 (#7): lights saved as flats, by run: filed as lights?
        self.reticked: set = set()                       # 1.4.2: LCO runs already filed, ticked by hand all the same
        self.unticked: set = set()                       # what the user unticked (kept over a rescan): light, dark
                                                         # and bias paths; flat sets by (target, night, set key)
        self.stopped = False                             # a copy ended in an error: scan again before copying
        self.open_button = ttk.Button(btns, text="Open the library", command=lambda: open_folder(
            app.prefs.get("library") or ""))
        self.open_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        def open_why():
            lib = app.prefs.get("library") or ""
            if not lib:
                return "Choose your library first (Settings)."
            there = app.probe.is_dir(lib)
            return "" if there else "Looking for the library…" if there is None else \
                "The library folder is not there (Settings)."
        app.gates.add(self.open_button, open_why)
        self.history_button = ttk.Button(btns, text="Ingest history…", command=app.show_history)
        self.history_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        app.gates.add(self.history_button, lambda: "" if os.path.exists(settings.ingest_log_path()) else
                      "No ingests yet: every Copy and verify is listed here.", "Every ingest: when, from where, how "
                      "many files, and anything that did not verify")

    TABLE_FLOOR_ROWS = 4

    def fit_notes(self):
        """The notes box's height: all of them when they fit, else what leaves the table its floor (Fable D120R3-1)."""
        try:
            f, nb = self.frame, self.notes_label
            if f.winfo_height() <= 1:
                return
            row = int(ttk.Style(f).lookup("Treeview", "rowheight") or 0) or px(f, 24)
            floor = px(f, 30) + self.TABLE_FLOOR_ROWS * row + self.hsb_height()
            top = self.tf.winfo_y()                      # everything above the table
            rest = self.lower.winfo_reqheight() - nb.winfo_reqheight()
            nb.fit(f.winfo_height() - top - floor - rest - px(f, 22))
        except tk.TclError:
            pass

    def hsb_height(self) -> int:
        try:
            return self.hsb.winfo_reqheight() if self.hsb is not None else 0
        except (AttributeError, tk.TclError):
            return 0

    def refresh(self):
        self.fill()

    def reset(self, why: str = ""):
        """Forget the scanned plan (the library or the night names changed)."""
        if self.app.jobs.busy:
            return
        self.plan, self.result, self.stopped = None, None, False
        self.scanned.set(why)
        self.notes.set("")
        self.failed_button.pack_forget()
        self.kept_button.pack_forget()
        self.delete_lines = []
        self.merge_button.pack_forget()
        self.go_button.configure(text="Copy and verify")
        self.show_merge_button()
        self.fill()

    # -- scanning
    def scan_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if self.app.jobs.deleting:
            return DELETING_WHY
        if not self.app.prefs.get("library"):
            return "Choose your library first (Settings)."
        lib_there = self.app.probe.is_dir(self.app.prefs["library"])   # 1.1.0 (DATA-1): never scan without it
        if lib_there is None:
            return "Looking at the library…"
        if not lib_there:
            return ingest.LIBRARY_AWAY.format(library=self.app.prefs["library"])
        src = self.source.get().strip()
        if not src:
            return "Pick the source first (Browse…)."
        kind = None
        if src.lower().endswith(".zip"):              # a MicroObservatory delivery, read straight from its zip
            kind = self.app.probe.value(("zip", src), lambda: "file" if os.path.isfile(src)
                                        else "dir" if os.path.isdir(src) else "")
            if kind is None:
                return "Looking for that zip…"
            if not kind:
                return "That zip is not there."
        if kind != "file":                            # a folder (one whose name happens to end in .zip too)
            there = self.app.probe.is_dir(src)
            if there is None:
                return "Looking for that folder…"
            if not there:
                return "That source folder is not there (is the drive or camera plugged in?)."
        why = self.app.probe.problem(src, self.app.prefs["library"])
        return "Looking for that folder…" if why is None else why

    def browse(self):
        start = self.source.get().strip() or os.path.expanduser("~")
        p = filedialog.askdirectory(parent=self.app, title="Choose the source: the ASIAIR's SSD, the camera's own storage or a capture folder",
                                    initialdir=start if os.path.isdir(start) else os.path.expanduser("~"))
        if p:
            self.source.set(os.path.normpath(p))
            self.app.probe.now(self.source.get())
            self.scan()

    def browse_zip(self):
        start = self.source.get().strip()
        start = os.path.dirname(start) if start.lower().endswith(".zip") else start
        p = filedialog.askopenfilename(parent=self.app, title="Choose a zip of frames (a MicroObservatory delivery)",
                                       filetypes=[("Zip files", "*.zip"), ("All files", "*.*")],
                                       initialdir=start if start and os.path.isdir(start) else os.path.expanduser("~"))
        if p:
            self.source.set(os.path.normpath(p))
            self.scan()

    def scan(self, keep_choices: bool = False):
        if not keep_choices:
            self.work_choice, self.keep_names, self.unticked, self.type_choice = {}, set(), set(), {}
            self.reticked = set()
        src0 = self.source.get().strip()
        self.app.probe.now(src0)                             # a press: look now (the gates' answers may be old)
        self.app.probe._answer(("problem", src0, self.app.prefs.get("library") or ""),
                               lambda: ingest.source_problem(src0, self.app.prefs.get("library") or ""))
        if self.scan_why():
            return
        src = os.path.normpath(self.source.get().strip())
        self.source.set(src)
        self.app.prefs["last_source"] = src
        settings.save(self.app.prefs)
        self.plan, self.result, self.stopped = None, None, False
        self.scanned.set("")
        self.notes.set("")
        self.failed_button.pack_forget()
        self.kept_button.pack_forget()
        self.delete_lines = []
        self.merge_button.pack_forget()
        self.fill()
        lib, style_ = self.app.prefs["library"], self.app.prefs.get("night_style", "start")
        focus_tol = settings.flat_focus_steps(self.app.prefs.get("flat_focus_steps"))
        ask_vsx = getattr(self.app, "ask_vsx", None)
        keep = set(self.keep_names)
        types = dict(self.type_choice)
        self.app.jobs.run(lambda step, cancel: ingest.scan(src, lib, style_, step, ask_vsx=ask_vsx, cancel=cancel,
                                                           keep_names=keep, flat_focus=focus_tol,
                                                           type_choice=types),
                          self.scanned_done, f"Scanning {src}", clear_status=True)

    def scanned_done(self, plan, exc):
        if exc is not None:
            self.app.set_status(f"✖ The scan stopped: {exc}. Details are in {settings.log_path()}.")
            return
        self.plan = plan
        for g in plan.groups:                            # the user's Work choices survive a rescan (Fixes…)
            w = self.work_choice.get((g.label, g.night))
            if w and g.kind == "target" and w != g.work:
                plan.set_work(g, w)
            # and so do the ticks: a row is unticked when any of its own frames was (lights moved between rows by
            # a name fix never slip into a ticked row); a flat set by its target, night and focus
            if any(("p", f.path) in self.unticked for f in self.own_frames(g, g.frames)):
                g.on = False
            own = {("p", f.path) for f in self.own_frames(g, g.frames)}
            if g.filed and own & self.reticked and not own & self.unticked:  # Fable D142-10: ticked by hand before this rescan
                g.on = True
            elif g.filed:                                # 1.4.2 (#15): in the library already: starts unticked
                self.unticked |= {("p", f.path) for f in self.own_frames(g, g.frames)} | {self.row_key(g, st) for st in
                                                                      ingest.flat_sets(g.flats)}
            if g.kind == "target":
                g.flats_off = {st.key for st in ingest.flat_sets(g.flats) if self.row_key(g, st) in self.unticked}
        if self.unticked:
            ingest._dark_checks(plan, plan.off_ids(), look=False)
        src = volume_label(plan.source)
        if plan.groups:
            self.show_count_line()
            warns = sum(1 for g in plan.groups if g.on for c in g.all_checks() if c[1].startswith("⚠")) + \
                sum(1 for g in plan.groups if g.on and g.note.startswith("⚠")) + \
                sum(1 for n_ in plan.notes if n_.startswith("⚠") and n_ != plan.undated_note) + bool(self.undated_line())
            fixed = sum(len(x.paths) for x in plan.fixes if x.on) + sum(x.n for x in plan.type_fixes if x.on)
            extra = (f" ⚠ {warns} to look at (notes below)." if warns else "") + \
                (f" Fixes: {ingest.nof(fixed, 'frame')}." if fixed else "")
            self.app.set_status(f"Ready: {ingest.found_words(plan.groups)} found.{extra} Check "
                                "the table, then press Copy and verify.")
        elif "Scan called off." in plan.notes:
            self.scanned.set("Scan called off.")
            self.app.set_status("Scan called off.")
        else:
            self.scanned.set(f"{src}: no frames to copy.")
            if plan.cut_short:
                ingest.log_scan_only(plan)
                self.app.refresh_history()
            bad = next((n for n in plan.notes if n.startswith("✖")), "")
            self.app.set_status(bad or f"No FITS frames to copy in {src}.")
        self.fill()
        self.show_notes()
        self.show_merge_button()
        self.copy_count()

    def copy_count(self):
        n = len(self.plan.ticked_unique()) if self.plan and self.result is None else 0
        copies = len(self.plan.ticked()) if n else 0
        words = ingest.nof(n, "file") + (f", {copies} copies" if copies != n else "")   # 1.4.1: as the busy bar counts
        self.go_button.configure(text=f"Copy and verify ({words})" if n else "Copy and verify")

    # -- the Copy tick-boxes (John, 1 Dec 2026)
    @staticmethod
    def own_frames(g, frames) -> list:
        """The frames that say which row was unticked: an LCO run's lights only, since the same bias and darks may go with
        another run too (Fable D142-1)."""
        return ([f for f in frames if f.kind == "light"] if g.lco else None) or list(frames)

    @staticmethod
    def row_key(g, st) -> tuple:
        return ("set", g.label, g.night) + tuple(st.key)

    def is_on(self, g, st=None) -> bool:
        return not g.blocked and (g.on if st is None else st.key not in g.flats_off)

    def set_tick(self, iid: str, on: bool) -> None:
        g, st = self.rows[iid]
        if g.blocked:                                    # 1.4.2: its Checks and the notes say what to do first
            if on:
                self.app.set_status(f"⚠ {self.row_name(g)} can't be ticked: its night holds LCO's reduced frames. Move "
                                    "them first (the note under the table says how).")
            return
        if st is None:                                   # every box stands alone (John, 1 Dec 2026): a target's box
            g.on = on                                    # is its lights only, a flat set's box that set only
        elif on:
            g.flats_off.discard(st.key)
        else:
            g.flats_off.add(st.key)
        if st is None:
            keys = {("p", f.path) for f in self.own_frames(g, g.view()[0])}
            self.unticked = (self.unticked | keys) if not on else (self.unticked - keys)
            if g.filed:
                self.reticked = (self.reticked | keys) if on else (self.reticked - keys)
        else:
            k = self.row_key(g, st)
            self.unticked = (self.unticked - {k}) if on else (self.unticked | {k})

    def toggle(self, iids: list) -> None:
        if not self.plan or self.app.jobs.busy or self.result is not None or not iids:
            return
        first = self.rows.get(iids[0])
        if first is None:
            return
        on = not self.is_on(*first)
        for iid in iids:
            if iid in self.rows:
                self.set_tick(iid, on)
        if any(self.rows[i][0].kind in ("darks", "bias") for i in iids if i in self.rows):
            ingest._dark_checks(self.plan, self.plan.off_ids(), look=False)   # unticked darks/bias leave the dark check
        sel = self.tree.selection()
        self.fill()
        try:
            self.tree.selection_set([i for i in sel if self.tree.exists(i)])
        except tk.TclError:
            pass
        self.show_notes()
        self.copy_count()
        self.app.refresh_gates()

    def on_space(self, _e=None):
        self.toggle(list(self.tree.selection()))
        return "break"

    # -- the table
    def fill(self):
        self.close_work_box()
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        if not self.plan:
            return
        lib = self.plan.library

        def rel(p):
            return os.path.relpath(p, lib) if lib and p.startswith(lib) else p
        for i, g in enumerate(self.plan.groups):
            night = ingest.night_name(g.night, self.plan.style) if g.night else ""
            if g.night_from_file and night:
                night += " (file date)"
            work = (g.work if g.kind == "target" else "All work" if g.kind in ("darks", "bias") else
                    "Unsorted" if g.kind in ("precal", "flats") else "")
            target = g.target_name if g.kind == "target" and g.existing else g.label
            if g.kind == "target" and g.existing and g.existing.name != g.label:
                target = f"{g.label} → {g.existing.name}"
            if g.lco:                                    # 1.4.2 (#15): which telescope
                target += f" · {ingest.lco_ingest.scope_words(g.lco)}"
            frames, flats = g.view()                     # as scanned (the ticks trim the plan only for the copy)
            every = frames + flats

            def n(kind):
                return sum(1 for f in every if f.kind == kind or (kind == "flat" and f.kind == "darkflat")) or "—"
            sets = ingest.flat_sets(flats) if g.kind == "target" else []
            ticked_flats = sum(len(st.frames) for st in sets if self.is_on(g, st))
            checks = "; ".join(dict.fromkeys(c[0] for c in g.all_checks()))
            if g.kind == "target" and not g.on and not g.blocked:
                checks = "—"                             # the checks are about its lights, which stay on the source
            vals = {"copy": TICK_ON if g.on else TICK_OFF, "night": night, "target": target, "work": work,
                    "lights": n("light"),
                    "flats": (ticked_flats or "—") if g.kind == "target" else n("flat"),
                    "darks": n("dark"), "bias": n("bias"), "dest": rel(g.folder),
                    "checks": checks, "state": self.state_words(g)}
            iid = f"g{i}"
            self.rows[iid] = (g, None)
            self.tree.insert("", tk.END, iid=iid, values=[vals[c] for c in COLS])
            lf = ingest._lights_focus(ingest.Group(kind="target", label="", frames=frames)) if sets else None
            for k, st in enumerate(sets):
                if st.focus is not None and lf is not None:
                    d = abs(st.focus - lf)
                    chk = "✔ focus matches" if d <= ingest.FLAT_SET_STEPS else f"{round(d):,} steps off"
                else:
                    chk = "focus not in the header" if not g.lco else \
                        ("a set of its own" if st.frames[0].path in g.spare else "same telescope and size")   # 1.4.2 (#15)
                shared = self.is_on(g, st) and self.shared_with(g, st)    # Fable D120R9-5
                v = {"copy": TICK_ON if self.is_on(g, st) else TICK_OFF,
                     "night": ingest.night_name(st.night, self.plan.style) if st.night else "",
                     "target": "↳ " + st.label(), "work": "", "lights": "—", "flats": len(st.frames),
                     "darks": "—", "bias": "—", "dest": os.path.join(rel(g.folder), ingest._sub(g, st.frames[0])),
                     "checks": chk + ("; shared" if shared else ""),
                     "state": self.state_words(g, st)}
                sid = f"g{i}s{k}"
                self.rows[sid] = (g, st)
                self.tree.insert("", tk.END, iid=sid, values=[v[c] for c in COLS])
        self.fit_night()

    def shared_with(self, g, st) -> bool:
        """Another target's ticked flat set holds frames of st (N3: an unticked one does not count)."""
        ids = {id(f) for f in st.frames}
        for o in self.plan.groups if self.plan else []:
            if o is g or o.kind != "target" or ingest.folder_key(o) == ingest.folder_key(g):
                continue                                 # Fable D120R7-1: a row of the same folder is not another
            for x in ingest.flat_sets(o.view()[1]):
                if self.is_on(o, x) and any(id(f) in ids for f in x.frames):
                    return True
        return False

    def copied_by_twin(self, g, st) -> bool:
        """Fable D120R8-3: another row going to the same folder has a ticked flat set holding st's frames, so they
        reach that very Flats folder anyway."""
        ids = {id(f) for f in st.frames}
        for o in self.plan.groups if self.plan else []:
            if o is g or o.kind != "target" or ingest.folder_key(o) != ingest.folder_key(g):
                continue
            for x in ingest.flat_sets(o.view()[1]):
                if self.is_on(o, x) and any(id(f) in ids for f in x.frames):
                    return True
        return False

    def state_words(self, g, st=None) -> str:
        if g.blocked:
            return g.blocked if st is None else "Left on the source"
        if not self.is_on(g, st):
            if st is not None and self.copied_by_twin(g, st):
                return "Copied with the other row"
            return "Left on the source"
        if st is not None:
            if self.running or self.result:
                return g.state if g.state not in ("Ready", "Left on the source") else "Waiting"
            return "Ready"
        if self.running or self.result:
            if g.kind in ("darks", "bias") and g.old_set and g.state == "Ready":
                return "Waiting (replaces the old set)"
            return g.state if g.state != "Ready" else "Waiting"
        if g.kind in ("darks", "bias") and g.old_set:
            # 1.1.0 (reshoot nit): a set that will be asked about (smaller, shot at other settings or, 1.4.1, with light
            # in it) says so, by the question's own rule, so the table never promises a replacement it may not make
            if not ingest.replaces_quietly(g):
                return "Asks before replacing"
            return "Replaces the old set"
        warn = g.note.startswith("⚠") or any(c[1].startswith("⚠") for c in g.all_checks())
        return "Ready (see the note below)" if warn else "Ready"

    def fit_night(self):
        """The Night column wide enough for its longest row ('16Oct26 (file date)' was cut off: John 26 Dec), and back to
        its own width when no row needs more. The room comes from Goes to, Target and then Checks, so no sideways bar
        comes up."""
        tv = self.tree
        try:
            font = tkfont.Font(font=ttk.Style(tv).lookup("Treeview", "font") or "TkDefaultFont")
            need = max((font.measure(tv.set(i, "night")) for i in tv.get_children()), default=0) + px(tv, 18)
            more = need - px(tv, 84)
            wide = ("dest", "target", "checks")
            if self._gave:                              # first give back what an earlier scan's dates took
                for c, w in self._gave.items():
                    tv.column(c, width=int(tv.column(c, "width")) + w)
                tv.column("night", width=int(tv.column("night", "width")) - sum(self._gave.values()) - self._extra_night)
                self._gave, self._extra_night = {}, 0
            tv.column("checks", minwidth=self._checks_min)
            if more <= 0:
                return
            tv.column("night", width=int(tv.column("night", "width")) + more)
            tv.column("checks", minwidth=px(tv, 165))       # the last to give, and only while a date needs the room
            for c in wide:
                w = int(tv.column(c, "width"))
                give = min(more, max(0, w - int(tv.column(c, "minwidth"))))
                tv.column(c, width=w - give)
                self._gave[c] = give
                more -= give
            self._extra_night = more                    # a window too small for them all: the sideways bar shows
        except tk.TclError:
            pass

    def undated_line(self) -> str:
        """The warning on undated frames, for the ticked ones only (John 26 Dec: the others go nowhere)."""
        p = self.plan
        n = sum(1 for f in p.ticked_unique().values() if f.night is None
                and (f.precal or f.kind in ("light", "flat", "darkflat"))) if p and p.undated_note else 0
        return ingest.undated_words(n) if n else ""

    def show_notes(self):
        p = self.plan
        lines = []
        if p:
            lines += [x for x in p.notes if x != p.undated_note]
            if self.undated_line():
                lines.append(self.undated_line())
            new_said = set()
            for g in p.groups:
                if not g.on:                             # (a blocked LCO run has its own note above)
                    continue                             # its lights (or set) stay on the source: said once below
                who = self.row_name(g)
                if g.note.startswith("Flats shared") and not any(          # Fable D120R9-5: its own ticked set
                        self.is_on(g, st) and self.shared_with(g, st) for st in ingest.flat_sets(g.view()[1])):
                    pass                                 # either side's set unticked: not shared now
                elif g.note.startswith("⚠"):
                    lines.append(f"{g.note} ({who})")
                elif g.note and g.kind == "target":
                    lines.append(f"{who}: {g.note}")
                for _short, long in g.all_checks():
                    if long.startswith("✔"):
                        continue
                    lines.append(f"{long} ({who})" if long.startswith("⚠") else f"{who}: {long}")
                if g.kind == "target" and not g.existing and g.label not in new_said:
                    new_said.add(g.label)
                    lines.append(f"{g.label} is new to the library: {g.work} ({g.work_why}). Click its Work to "
                                 "change it.")
            left = len({f.path for g in p.groups for f in g.frames + g.flats} - set(p.ticked_unique()))
            if left and self.result is None:
                lines.append(f"{ingest.nof(left, 'file')} in unticked rows {'stays' if left == 1 else 'stay'} on the "
                             "source, untouched; scan again to copy "
                             f"{'it' if left == 1 else 'them'} later.")
        lines += self.delete_lines                       # Fable D120-2: the last delete's outcome stays
        self.notes.set("\n".join(lines))
        try:
            self.notes_label.set_style("Warn.TLabel" if any(x.startswith(("⚠", "✖")) for x in lines)
                                       else "Card.TLabel")
        except tk.TclError:
            pass

    def row_name(self, g) -> str:
        """A row's name in the notes: a target with its night ('HD219134 30Nov26'), so two nights never blur."""
        if g.kind == "target" and g.night and self.plan:
            return f"{g.label} {ingest.night_name(g.night, self.plan.style)}" + (
                f", {ingest.lco_ingest.scope_words(g.lco)}" if g.lco else "")
        return g.label

    def on_click(self, e):
        if self.app.jobs.busy or self.result is not None or not self.plan:
            return
        if self.tree.identify_region(e.x, e.y) != "cell":
            return
        iid = self.tree.identify_row(e.y)
        if not iid or iid not in self.rows:
            return
        col = self.tree.identify_column(e.x)
        if col == "#1":                                   # the Copy tick-box
            if e.state & 0x0005:                          # Shift/Ctrl: that is selecting, not ticking
                return
            self.toggle([iid])
            return
        g, st = self.rows[iid]
        if col != "#4" or st is not None or g.kind != "target":
            return
        self.open_work_box(iid, g)

    def _press(self, e):
        """A press anywhere in the table but on the open drop-down closes it."""
        if self.work_box is not None and e.widget is not self.work_box:
            self.close_work_box()

    def show_count_line(self):
        """The line above the table: files to copy, and the copies when flats go to two folders (also after a Work
        change: Fable D120R8-3)."""
        plan = self.plan
        if not plan or not plan.groups:
            return
        n = plan.unique_files
        copies = (f" ({plan.files} copies: flats that suit two targets go to both)" if plan.files != n else "")
        self.scanned.set(f"{volume_label(plan.source)}: {n} FITS files to copy{copies}, "
                         f"{human_bytes(plan.total_bytes)}. Nights by local date at the start of the night "
                         "(noon to noon).")

    def open_work_box(self, iid, g):
        self.close_work_box()
        x, y, w, h = self.tree.bbox(iid, "work")
        box = ttk.Combobox(self.tree, values=list(ingest.WORK_DIRS), state="readonly", width=12)
        box.set(g.work)
        box.place(x=x, y=y, width=max(w, px(self.tree, 110)), height=h)
        self.work_box = box

        def chosen(_e=None):
            v = box.get()
            self.close_work_box()
            if v != g.work:
                self.plan.set_work(g, v)
                self.work_choice[(g.label, g.night)] = v
                self.fill()
                self.show_notes()
                self.show_count_line()
                self.app.set_status(f"{g.label} goes to {g.folder}.")
        box.bind("<<ComboboxSelected>>", chosen)
        box.bind("<Escape>", lambda _e: self.close_work_box())
        box.focus_set()
        try:
            box.event_generate("<Button-1>")
        except tk.TclError:
            pass

    def close_work_box(self):
        if self.work_box is not None:
            try:
                self.work_box.destroy()
            except tk.TclError:
                pass
            self.work_box = None

    # -- M2: name fixes; 1.4.0 (#7): and lights saved as flats (Fixes…)
    def fixes_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if self.result is not None:
            return "Done. Scan again to see the next source's fixes."
        if not self.plan or not (self.plan.fixes or self.plan.type_fixes):
            return ("No fixes in this scan: every light points where its OBJECT name says, and no flat looks like a "
                    "light.")
        return ""

    def show_fixes(self):
        if self.fixes_why():
            return
        NameFixDialog(self.app, self.plan, self.fixes_chosen)

    # -- 1.2.0 (John, 13 Dec 2026): a leftover folder of a cut name, merged into the whole name's
    def show_merge_button(self):
        if self.plan is not None and self.plan.cut_leftovers:   # its own row under the notes (Fable D120R2-3)
            self.merge_button.pack(side=tk.LEFT, padx=(0, px(self.frame, 8)), pady=(0, px(self.frame, 4)))
        else:
            self.merge_button.pack_forget()

    def merge_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if self.app.jobs.deleting:
            return DELETING_WHY
        if self.plan is None or not self.plan.cut_leftovers:
            return "No folder of a cut name beside its whole name's in this scan."
        if self.result is not None:
            return "Done. Scan again first: the library changed with the copy."
        return ""

    def merge_cut(self):
        if self.merge_why():
            return
        pairs = list(self.plan.cut_leftovers)
        lines = "\n".join(f"• {c}\n   into {w}" for c, w in pairs)
        key = ask(self.app, "Merge the cut-name folders?",
                  f"{lines}\n\nEvery night folder (and any other file) moves into the whole name's folder. A file "
                  "that is already there under the same name stays where it is and is listed afterwards; nothing is "
                  "overwritten. A night's ingest_log.txt, kept in both, is added to the end of the other. Files are "
                  "moved, never copied, so both folders must be on the same drive. The frames' OBJECT stays as shot "
                  "(the cut name). The cut-name folder goes once it is empty.",
                  [("cancel", "Cancel"), ("merge", "Merge")], safe="cancel", green="merge")
        if key != "merge":
            return

        def work(step, cancel):
            return [(c, w) + ingest.merge_folder(c, w, step, cancel) for c, w in pairs]
        self.app.jobs.run(work, self.merged, "Merging the folders", clear_status=True)

    def merged(self, got, exc):
        self.app.catalogue_page.stale = True
        if exc is not None:
            self.app.set_status(f"✖ Merging stopped: {exc}. Details are in {settings.log_path()}.")
            self.reset("The library changed: scan again.")
            return
        moved = sum(m for _c, _w, m, _l in got)
        left = [x for _c, _w, _m, lft in got for x in lft]
        self.reset("The library changed (folders merged): scan again.")
        if left:                                     # Fable D120R2-2: worded from each file's own reason
            why = {ingest.MERGE_CLASH: "a file of that name was already there",
                   ingest.MERGE_STOPPED: "stopped before it was reached",
                   ingest.MERGE_OTHER_DRIVE: "the folders are on different drives",
                   ingest.MERGE_BLOCKED: "a file stands where its night folder would go"}
            counts: dict = {}
            for _p, w in left:
                k = why.get(w, "it could not be moved")
                counts[k] = counts.get(k, 0) + 1
            reasons = "; ".join(f"{n}: {k}" for k, n in counts.items())
            head = "Merging stopped" if ingest.MERGE_STOPPED in {w for _p, w in left} else "Merged"
            self.app.set_status(f"⚠ {head}: {ingest.nof(moved, 'file')} moved; {ingest.nof(len(left), 'file')} "
                                f"stayed in the cut-name folder ({reasons}). Scan again.")
            show_list(self.app, "Not moved", f"{ingest.nof(len(left), 'file')} stayed where "
                      f"{'it was' if len(left) == 1 else 'they were'}; each reason says why.",
                      [f"{p}  —  {why}" for p, why in left])
        else:
            self.app.set_status(f"✔ Merged: {ingest.nof(moved, 'file')} moved into the whole name's folder. "
                                "Scan again.")

    def fixes_chosen(self, keep: set, types: dict | None = None):
        """keep: source paths to file by their name; types (1.4.0, #7): each run of lights saved as flats, by its first
        frame's source path, True to file it as lights. A change rescans the same source (flats and darks follow the
        new rows). If the source cannot be read again now, nothing changes, and the status says so."""
        plan = self.plan
        if plan is None:
            return
        now = {p for fx in plan.fixes if not fx.on and not fx.library for p in fx.paths}
        types = dict(types or {})
        types_now = {tx.paths[0]: tx.on for tx in plan.type_fixes}
        if keep == now and all(types_now.get(k) == v for k, v in types.items()):
            return
        self.source.set(plan.source)
        self.app.probe.now(plan.source)
        self.app.probe._answer(("problem", plan.source, self.app.prefs.get("library") or ""),
                               lambda: ingest.source_problem(plan.source, self.app.prefs.get("library") or ""))
        why = self.scan_why()
        if why:
            self.app.set_status(f"✖ The source could not be read again, so the fixes are as they were: {why}")
            return
        self.keep_names = set(keep)
        self.type_choice.update(types)
        self.scan(keep_choices=True)

    # -- copying
    def go_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if self.app.jobs.deleting:
            return DELETING_WHY
        if self.result is not None:
            return "Done. Scan again to copy more."
        if self.stopped:
            return "Copying stopped: scan again before copying more."
        if not self.plan:
            return "Pick the source first (Browse…); SHOBS-DATA reads it and shows where everything goes."
        if not self.plan.files:
            if "Scan called off." in self.plan.notes:
                return "The scan was called off: press Scan to read the source again."
            return "There is nothing to copy from this source."
        if not self.plan.ticked():
            return "Every row is unticked: tick the rows to copy."
        there = self.app.probe.is_dir(self.plan.library)
        if there is None:
            return "Looking at the library…"
        free = self.app.probe.room(self.plan.library)
        if there and free is None:
            return "Looking at the library…"
        if not there or free < 0:
            return f"The library {self.plan.library} cannot be reached."
        need = sum(f.size for _g, f in self.plan.ticked())
        if need > free:
            return (f"Not enough room in the library: it needs {human_bytes(need)} and "
                    f"{human_bytes(free)} is free.")
        return ""

    def go(self):
        if self.plan:
            self.app.probe.now(self.plan.library)
        if self.go_why():
            return
        plan = self.plan
        replace = set()
        reps = plan.replacements()
        quiet = [g for g in reps if ingest.replaces_quietly(g)]          # John (1 Dec 2026): as many frames or more
        asked = [g for g in reps if not ingest.replaces_quietly(g)]
        if asked:
            lines = []
            for g in asked:
                why = []
                if len(g.frames) < ingest.old_frames(g):
                    why.append("The new set is smaller than the old one.")
                if g.leak:                               # 1.4.1: never over a good set without asking
                    why.append(f"Light got into the new set: {g.leak}"
                               + (". The old one has it too: shoot them again." if g.old_leak else ". Keep the old one."))
                if g.setup_change:                       # 1.1.0 (DATA-2): another gain, offset, binning or temperature
                    why.append(f"They were shot at different settings ({g.setup_change}): the old set serves "
                               "lights the new one does not.")
                lines.append(f"• {g.label}: {ingest.nof(len(g.frames), 'new frame')} would replace "
                             f"{ingest.describe_old_set(g.old_set, ingest.group_site(g, self.plan))} in {g.folder}. "
                             + " ".join(why))
            text = ("\n".join(lines) + "\n\nA smaller set, one shot at other settings, or darks with light in them are "
                    "asked about first, so they never replace a good set, or one you still use, unasked. "
                    "Replace: the new set is copied and verified first; only then does the old set "
                    "go to the Recycle Bin, or to a _Replaced folder beside it where there is no Recycle Bin (SHOBS-P's "
                    "masters made from it go too, so it builds new ones). "
                    "Keep the old sets: the new ones are not copied, so sets never mix.")
            if quiet:
                text += ("\n\nAlso replaced, without asking (at least as many frames, same settings): "
                         + "; ".join(g.label for g in quiet) + ".")
            title = ("Replace with darks that have light in them?" if all(g.leak for g in asked) else
                     "Replace these sets?" if any(g.leak for g in asked) else
                     "Replace with a smaller set?" if all(not g.setup_change for g in asked) else
                     "Replace a set shot at other settings?" if all(len(g.frames) >= ingest.old_frames(g) for g in asked)
                     else "Replace these sets?")
            key = ask(self.app, title, text,
                      [("replace", "Replace"), ("keep", "Keep the old sets"), ("cancel", "Cancel")], safe="cancel",
                      green="keep" if any(g.leak and not g.old_leak for g in asked) else "replace")
            if key == "cancel":
                self.app.set_status("Nothing copied.")
                return
            if key == "replace":
                replace = {g.label for g in asked}
        replace |= {g.label for g in quiet}
        plan.apply_ticks()
        self.running = True
        self.close_work_box()
        self.fill()
        self._tick()
        self.app.jobs.run(lambda step, cancel: ingest.run(plan, step, cancel, replace=replace), self.done,
                          "Copying and verifying", clear_status=True)

    def _tick(self):
        if not self.running:
            return
        for iid, (g, st) in list(self.rows.items()):
            try:
                self.tree.set(iid, "state", self.state_words(g, st))
            except tk.TclError:
                pass
        self.app.after(400, self._tick)

    def own_job(self) -> bool:
        """A job of this page's own is running (a scan or a copy), not another page's (a library read, a check)."""
        j = self.app.jobs
        return j.busy and j.label.startswith(("Scanning", "Copying", "Merging"))

    def cancel(self):
        # 1.2.0 (Fable D120-1): the background delete is stopped on its own, whatever else runs: a library read
        # started from the Catalog is not Ingest's to call off, and calling it off instead let every original go
        j = self.app.jobs
        if j.deleting:
            j.bg_cancel.set()
            self.app.set_status("Stopping the delete after the current file (the rest of the originals stay)…")
        elif self.own_job():
            j.cancel.set()
            self.app.set_status("Calling off the scan…" if j.label.startswith("Scanning") else
                                "Stopping after the current file…")

    def cancel_why(self) -> str:
        if self.app.jobs.deleting:
            return ""
        if self.own_job():
            return ""
        return "Nothing of this page's is running." if self.app.jobs.busy else "Nothing is running."

    def done(self, res, exc):
        self.running = False
        if exc is not None:
            self.stopped = True                          # the plan was trimmed by the ticks: only a new scan may copy
            if self.plan is not None and self.plan.unzipped:
                ingest.clear_unzipped()                  # a new scan unpacks the zip again
            self.app.set_status(f"✖ Copying stopped: {exc}. Details are in {settings.log_path()}. Scan again "
                                "before copying more.")
            self.app.refresh_gates()
            return
        if res.stale:                                    # 1.1.0 (DATA-1): the library changed since the scan
            self.stopped = True
            self.fill()
            self.app.set_status("✖ " + res.stale)
            self.app.refresh_gates()
            return
        self.result = res
        self.app.catalogue_page.stale = True             # new nights: the catalogue reads the library again
        self.fill()
        p = self.plan
        ok = res.files_ok
        okset = set(res.proven)
        size = human_bytes(sum(f.size for f in {f.path: f for g in p.groups for f in g.frames + g.flats}.values()
                               if f.path in okset))
        if res.cancelled:
            self.app.set_status(f"Called off: {ingest.nof(ok, 'file')} copied and verified before the stop; "
                                "nothing half-copied was left.")
        elif res.failed or res.replace_problems:
            k = res.files_failed
            stopped = any(a == "Copying" for a, _b in res.replace_problems)
            if k:
                self.app.set_status(f"✖ {ingest.nof(k, 'file')} did not verify; {ok} did ({size}). "
                                    "The failed ones are listed below.")
            elif stopped:
                self.app.set_status(f"✖ Copying stopped: {ingest.nof(ok, 'file')} verified ({size}). See below.")
            else:
                self.app.set_status(f"✖ {ingest.nof(ok, 'file')} verified ({size}), but a set was not moved in: "
                                    "see below.")
        elif p.cut_short:
            extra = f" ({ingest.nof(res.already, 'copy', 'copies')} already there)" if res.already else ""
            self.app.set_status(f"⚠ Done: {ingest.nof(ok, 'file')} copied and verified{extra} ({size}, "
                                f"{human_time(res.seconds)}); {ingest.nof(len(p.cut_short), 'file')} cut short on the "
                                "source could not be copied (see below).")
        else:
            extra = f" ({ingest.nof(res.already, 'copy', 'copies')} already there)" if res.already else ""
            self.app.set_status(f"✔ Done: {'the 1 file' if ok == 1 else f'all {ok} files'} copied and verified"
                                f"{extra} ({size}, {human_time(res.seconds)}).")
        lines = [n for n in p.notes if "cut short on the source" in n]
        for g in p.groups:                               # the dark check, redone if a set was kept out or failed
            for _short, long in g.dark_checks:
                if long.startswith("⚠") and g.on:
                    lines.append(f"{long} ({self.row_name(g)})")
        for a, b, where in res.replaced:
            if where == ingest.RECYCLE_BIN:
                lines.append(f"{a}: replaced {b}. The old set is in the Recycle Bin (unless Windows asked to delete it "
                             "for good and you said Yes).")
            elif ingest.RECYCLE_BIN in where:
                aside = where.split(" and ", 1)[1]
                lines.append(f"{a}: replaced {b}. Part of the old set is in {aside}; the rest is in the Recycle Bin "
                             "(unless Windows asked to delete it for good and you said Yes).")
            else:
                lines.append(f"{a}: replaced {b}" + (f" (now in {where})." if where else "."))
        for a, b in res.replace_problems:
            lines.append(f"✖ {a}: {b}")
        for path, why in res.failed[:12]:
            lines.append(f"✖ {os.path.basename(path)}: {why}")
        if len(res.failed) > 12:
            lines.append(f"✖ … and {len(res.failed) - 12} more: Failed files… lists every one.")
        if res.failed:                                   # 1.1.0 (DATA-13): the whole list, never only the log
            self.failed_button.pack(side=tk.LEFT, padx=(0, px(self.frame, 8)), pady=(0, px(self.frame, 4)))
        else:
            self.failed_button.pack_forget()
        if res.files_ok:
            lines.append("An ingest log is in each night folder (ingest_log.txt).")
        self.notes.set("\n".join(lines))
        try:
            self.notes_label.set_style("Warn.TLabel" if any(x.startswith("✖") for x in lines)
                                       else "Card.TLabel")
        except tk.TclError:
            pass
        self.app.refresh_history()
        if self.plan.unzipped:                        # a zip: its frames were read from SHOBS-DATA's own unpacked copy;
            ingest.clear_unzipped()                   # the zip itself is the original and is never offered for deleting
            if res.files_ok:
                self.app.set_status(self.app.status_var.get() + "  The zip is kept as it is.")
            return
        if res.verified_sources and not res.cancelled:
            self.offer_delete(res)

    def offer_delete(self, res):
        n = len(res.verified_sources)
        src = volume_label(self.plan.source)
        size = sum(f.size for f in {f.path: f for g in self.plan.groups for f in g.frames + g.flats}.values()
                   if f.path in set(res.verified_sources))
        text = (f"{'This file was' if n == 1 else f'These {n} files were'} copied to the library and verified, so "
                f"{'its original' if n == 1 else 'their originals'} in {src} {'is' if n == 1 else 'are'} no longer "
                f"needed. Deleting {'it' if n == 1 else 'them'} frees {human_bytes(size)}.")
        stay = self.plan.unique_files - n - res.held
        if stay == 1:
            text += "\n\nThe other file (one that did not verify, or in a set you kept out) stays where it is."
        elif stay > 1:
            text += (f"\n\nThe other {stay} (any that did not verify, or a set you kept out) stay where they are.")
        if res.held:
            text += (f"\n\n{ingest.nof(res.held, 'file')} copied here {'is' if res.held == 1 else 'are'} also wanted by "
                     "a row you unticked, so " + ("it stays" if res.held == 1 else "they stay") + " on the source too.")
        if self.plan.unsent:
            text += (f"\n\nThe {ingest.nof(self.plan.unsent, 'file')} in unticked rows "
                     f"{'was' if self.plan.unsent == 1 else 'were'} not copied and {'stays' if self.plan.unsent == 1 else 'stay'} "
                     "where " + ("it is." if self.plan.unsent == 1 else "they are."))
        cut = len(self.plan.cut_short)
        if cut:
            text += (f"\n\n{ingest.nof(cut, 'file')} cut short on the source {'was' if cut == 1 else 'were'} never "
                     f"copied and {'stays' if cut == 1 else 'stay'} there too: {'it is' if cut == 1 else 'they are'} "
                     "listed in Ingest history (on the Ingest page).")
        text += "\n\nDeleting can't be undone."
        key = ask(self.app, f"Delete the originals from {src}?", text,
                  [("keep", "Keep them"), ("delete", "Delete the original" if n == 1 else f"Delete the {n} originals")],
                  safe="keep")
        if key != "delete":
            self.app.set_status(self.app.status_var.get() + "  Originals kept.")
            return
        paths, dests, sizes = list(res.verified_sources), dict(res.dests), dict(res.sizes)
        logged = tuple(res.logged) if res.logged else ("", "")
        # 1.2.0 (SHOBS-DATA #5): in the background, so the other pages (Catalog, Quality check, …) can be used
        # meanwhile; Ingest waits (it could touch the same source). 1.4.1 (#8): nothing is read again first, the copy
        # step's check is the only one
        self.app.jobs.run(lambda step, cancel: ingest.delete_originals(paths, dests, step, cancel, sizes=sizes),
                          lambda got, exc: self.deleted(got, exc, logged),
                          "Deleting the originals", clear_status=True, background=True)
        self.app.set_status("Deleting the originals in the background. The other pages can be used meanwhile.")

    def show_failed(self):
        res = self.result
        if not res or not res.failed:
            return
        show_list(self.app, "Failed files", f"{ingest.nof(len(res.failed), 'file')} did not verify in the last copy; "
                  "each original is still on the source. Fix what the reason says and scan again.",
                  [f"{path}  —  {why}" for path, why in res.failed])

    def deleted(self, got, exc, logged=("", "")):
        if exc is not None:
            n, kept = getattr(exc, "deleted", 0), list(getattr(exc, "kept", []) or [])
            ingest.note_deleted(n, *logged, kept=kept, stopped=True)        # Fable D120-16: what was done is kept
            line = (f"✖ Deleting stopped by an error after {ingest.nof(n, 'original')} deleted: {exc}. The rest "
                    f"are still on the source. Details are in {settings.log_path()}.")
            self.app.set_status(line)
            self.show_delete_outcome(line, kept)
            self.app.refresh_history()
            return
        n, kept = got
        ingest.note_deleted(n, *logged, kept=kept, stopped=any(w == ingest.STOPPED for _p, w in kept))
        line = delete_words(n, kept)
        self.app.set_status(line)
        # 1.2.0 (Fable D120-2): the delete now ends while you may be on another page, and the status line goes with
        # the next click: the outcome also stays in this page's notes (and the kept files in a list), and in Ingest
        # history and data.log
        self.show_delete_outcome(line, kept)
        self.app.refresh_history()

    def show_delete_outcome(self, line: str, kept: list):
        self.delete_kept = list(kept)
        ended = datetime.now().strftime("%H:%M")
        old = set(self.delete_lines)
        self.delete_lines = [f"{DELETE_NOTE} (ended {ended}): {line}"]
        if kept:
            who = "The original kept is" if len(kept) == 1 else f"The {len(kept)} originals kept are"
            self.delete_lines.append(f"{who} listed in Kept originals… with the reason for each.")
            self.kept_button.pack(side=tk.LEFT, padx=(0, px(self.frame, 8)), pady=(0, px(self.frame, 4)))
        else:
            self.kept_button.pack_forget()
        lines = [x for x in self.notes.get().split("\n") if x and x not in old] + self.delete_lines
        self.notes.set("\n".join(lines))
        try:
            warn = style.kind_of(line) != "ok" or any(x.startswith(("✖", "⚠")) for x in lines)
            self.notes_label.set_style("Warn.TLabel" if warn else "Card.TLabel")
        except tk.TclError:
            pass

    def show_kept(self):
        kept = getattr(self, "delete_kept", None)
        if not kept:
            return
        show_list(self.app, "Kept originals", f"{ingest.nof(len(kept), 'original')} from the last delete "
                  f"{'is' if len(kept) == 1 else 'are'} not deleted; each reason says why.",
                  [f"{p}  —  {why}" for p, why in kept])


GUARD = "its copy in the library is not where it was proven"
# 1.4.1 (#8): the reasons 1.1.0–1.4.0 gave for an original kept because it or its copy read differently at deleting.
# No delete gives them now; kept only so those old Ingest history entries still show their ✖.
OLD_REREAD = ("its copy in the library read back differently from the disk just now: kept (check the library drive)",
              "it read differently the second time (a flaky card reader or cable?): kept, as its copy may hold the "
              "bad read")
DELETING_WHY = "Wait: the originals are still being deleted (the busy bar shows how far)."
DELETE_NOTE = "Deleting the originals"


def delete_words(n: int, kept: list) -> str:
    """The status after deleting originals (John, 1 Dec 2026): plain words and right plurals; the guard keeping
    originals whose library copy was moved or changed since the copy is the app doing its job (no ✖); only a real
    failure to delete gets a ⚠ (the original is still there either way, so never a ✖). 1.2.0 (Fable D120-2): the
    line's worst mark leads it, so it is never taken for a plain line and wiped by the next click. 1.4.1 (#8): no
    re-read at deleting, so no ✖ here any more."""
    stopped = [k for k in kept if k[1] == ingest.STOPPED]
    guard = [k for k in kept if k[1] == GUARD]
    gone = [k for k in kept if k[1] == ingest.GONE]                               # Fable D120-14
    other = [k for k in kept if k not in stopped and k not in guard and k not in gone]
    done = (f"Deleted {ingest.nof(n, 'original')} from the source." if n else "No originals deleted.")
    if stopped:
        done = f"Stopped: {ingest.nof(n, 'original')} deleted, {len(stopped)} kept."
    words = []
    if guard:
        g = len(guard)
        words.append(f"{ingest.nof(g, 'original')} kept on the source: {'its' if g == 1 else 'their'} library "
                     f"cop{'y was' if g == 1 else 'ies were'} moved or changed after the copy was proven, so "
                     f"SHOBS-DATA would not delete {'it' if g == 1 else 'them'}.")
    if gone:
        k = len(gone)
        words.append(f"{ingest.nof(k, 'original')} {'was' if k == 1 else 'were'} no longer on the source (unplugged?), "
                     f"so {'it was' if k == 1 else 'they were'} not deleted here.")
    if other:
        k = len(other)
        words.append(f"{ingest.nof(k, 'original')} could not be deleted ({other[0][1]}); "
                     f"{'it is' if k == 1 else 'they are'} still on the source.")
    lead = ("⚠ " if (other or gone) else
            "✔ " if n and not (guard or stopped) else "")
    return lead + " ".join([done] + words)


def norm(s: str) -> str:
    return ingest.norm_name(s)


def style_follow(label, container, pad: int = 40):
    def on(e):
        try:
            label.configure(wraplength=max(300, int(e.width) - px(container, pad)))
        except tk.TclError:
            pass
    container.bind("<Configure>", on, add="+")


# ---- Catalogue (M3) ---------------------------------------------------------------------------------------------------
class Link(ttk.Label):
    """A path you can click: shows where it is (a folder opened, a file's folder opened with the file selected), never
    opens the file itself (John, 2 Dec 2026)."""

    def __init__(self, parent, app, path: str, text: str | None = None, **kw):
        super().__init__(parent, text=text if text is not None else path, style="Link.TLabel", cursor="hand2", **kw)
        self.app, self.path = app, path
        self.bind("<Button-1>", lambda _e: show_where(app, self.path))
        Tip(self, lambda: "Show where it is: " + self.path)


def show_where(app, path: str) -> None:
    if app.testing:
        app.shown.append(path)
        return
    if catalogue.reveal(path):
        app.set_status(f"Showing {path} in the file manager.")
    else:
        app.set_status(f"⚠ {path} is not there any more: read the library again.")


CAT_COLS = ("first", "work", "lights", "flats", "source", "results", "sent", "series", "size")
CAT_HEADS = {"first": "Target", "work": "Work", "lights": "Lights", "flats": "Flats", "source": "From",
             "results": "Night results (Output)", "sent": "Sent", "series": "In a series", "size": "Size"}
LEDGER_COLS = ("result", "file", "to", "status", "date", "ref")
LEDGER_HEADS = {"result": "Result", "file": "File", "to": "Sent to", "status": "Status", "date": "Date",
                "ref": "Reference / note"}
STATUS_WORDS = {ledger.PENDING: "Pending", ledger.SENT: "✔ Sent", ledger.NOT_PLANNED: "Not planned"}


class CataloguePage:
    """Every night in the library (catalogue.py), grouped by night or by target, with a page for one night."""

    def __init__(self, app: "App", parent):
        self.app = app
        self.cat: catalogue.Catalogue | None = None
        self.stale = True
        # 1.4.1 (#10): a library read is running (set as it starts, cleared when it ends, however it ends), and why
        # the last one failed ("" when it did not), so the Quality check page can tell loading and failed from empty
        self.reading = False
        self.read_problem = ""
        self.shown: list = []
        self.rows: dict = {}                       # iid → Night
        self.night: catalogue.Night | None = None  # the night on the one-night page
        self.written_in_read: set = set()          # night folders whose ledger was written while a read ran
        f = self.frame = ttk.Frame(parent, style="Card.TFrame")
        st = ttk.Style(f)
        st.configure("Link.TLabel", background=style.CARD, foreground=style.OK, font=style.font(10, "underline"))
        self.list_frame = ttk.Frame(f, style="Card.TFrame")
        self.night_frame = ttk.Frame(f, style="Card.TFrame")
        for w in (self.list_frame, self.night_frame):
            w.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._build_list(self.list_frame)
        self._build_night(self.night_frame)
        self.list_frame.tkraise()

    # -- the list
    def _build_list(self, f):
        app = self.app
        row = ttk.Frame(f, style="Card.TFrame")
        row.pack(fill=tk.X)
        ttk.Label(row, text="Find a star", style="Bold.TLabel").pack(side=tk.LEFT)
        self.find = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.find, width=22)
        e.pack(side=tk.LEFT, padx=(px(f, 6), px(f, 14)))
        ttk.Label(row, text="Work", style="Bold.TLabel").pack(side=tk.LEFT)
        self.work = tk.StringVar(value="All")
        ttk.Combobox(row, textvariable=self.work, state="readonly", width=11,
                     values=("All", "Exoplanet", "Variables", "Discovery", "Unsorted")).pack(
            side=tk.LEFT, padx=(px(f, 6), px(f, 14)))
        ttk.Label(row, text="Nights from", style="Bold.TLabel").pack(side=tk.LEFT)
        self.start = tk.StringVar()
        ttk.Entry(row, textvariable=self.start, width=10).pack(side=tk.LEFT, padx=(px(f, 6), px(f, 4)))
        ttk.Label(row, text="to", style="Card.TLabel").pack(side=tk.LEFT)
        self.end = tk.StringVar()
        ttk.Entry(row, textvariable=self.end, width=10).pack(side=tk.LEFT, padx=(px(f, 4), px(f, 14)))
        row2 = ttk.Frame(f, style="Card.TFrame")
        row2.pack(fill=tk.X, pady=(px(f, 6), 0))
        ttk.Label(row2, text="Results", style="Bold.TLabel").pack(side=tk.LEFT)
        self.results = tk.StringVar(value="Any")
        ttk.Combobox(row2, textvariable=self.results, state="readonly", width=21,
                     values=catalogue.RESULTS_CHOICES).pack(side=tk.LEFT, padx=(px(f, 6), px(f, 24)))
        ttk.Label(row2, text="Group by", style="Bold.TLabel").pack(side=tk.LEFT)
        self.group = tk.StringVar(value="night")
        for val, words in (("night", "Night"), ("target", "Target")):
            ttk.Radiobutton(row2, text=words, value=val, variable=self.group, style="Card.TRadiobutton").pack(
                side=tk.LEFT, padx=(px(f, 6), 0))
        self.read_button = style.green_button(row2, "Read the library again", self.read)
        self.read_button.pack(side=tk.LEFT, padx=(px(f, 24), 0))
        app.gates.add(self.read_button, self.read_why)
        self.export_button = ttk.Button(row2, text="Export CSV…", command=self.export)
        self.export_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        app.gates.add(self.export_button, lambda: "" if self.shown else "Nothing to export: no nights shown.")
        self.hint = tk.StringVar()
        self.hint_label = ttk.Label(f, textvariable=self.hint, style="Hint.TLabel", justify=tk.LEFT)
        self.hint_label.pack(anchor="w", fill=tk.X, pady=(px(f, 4), px(f, 6)))
        style_follow(self.hint_label, f)
        tf = ttk.Frame(f, style="Card.TFrame")
        tf.pack(fill=tk.BOTH, expand=True)
        self.tree = ttk.Treeview(tf, columns=CAT_COLS, show="tree headings", selectmode="browse", height=12)
        self.tree.heading("#0", text="")
        self.tree.column("#0", width=px(f, 24), stretch=False)
        widths = {"first": 150, "work": 72, "lights": 128, "flats": 44, "source": 150, "results": 160,
                  "sent": 110, "series": 180, "size": 56}
        for c in CAT_COLS:
            self.tree.heading(c, text=CAT_HEADS[c])
            self.tree.column(c, width=px(f, widths[c]), anchor="center" if c in ("flats", "size") else "w",
                             stretch=c in ("results", "sent", "series", "first"))
        sb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        self.hsb = keep_columns(self.tree, tf, sb)
        self.tree.tag_configure("group", background="#eef3f6", font=style.font(10, "bold"))
        self.tree.tag_configure("warn", foreground=style.WARN_FG)
        style.HeadingTips(self.tree, {
            "results": "What is in the night's Output folder.",
            "sent": "Where each result went, from the night's ledger (on its page): ✔ sent, or pending (made, not "
                    "sent yet). Results marked Not planned are left out.",
            "series": "The SHOBS-P series file (.cvseries) that holds this night: the one holding most nights first, "
                      "and how many other series files also hold it. All of them are on the night's page.",
            "source": "Own (ingested) = brought in by SHOBS-DATA; else the camera, or MicroObservatory.",
            "lights": "Lights and their exposure (+ more lights filed inside the night, e.g. a Defocus Test folder)."},
            cells=True)
        self.tree.bind("<Double-1>", self.on_list_double)
        self.tree.bind("<Return>", lambda _e: self.open_night())
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.on_select())
        self.group_lines: dict = {}
        self.unread_var = tk.StringVar()
        urow = ttk.Frame(f, style="Card.TFrame")
        urow.pack(fill=tk.X, pady=(px(f, 6), 0))
        self.unread_label = ttk.Label(urow, textvariable=self.unread_var, style="Hint.TLabel")
        self.unread_label.pack(side=tk.LEFT)
        self.unread_link = ttk.Label(urow, text="Show them", style="Link.TLabel", cursor="hand2")
        self.unread_link.bind("<Button-1>", lambda _e: self.toggle_unread())
        self.unread_box = ttk.Frame(f, style="Card.TFrame")
        self.unread_open = False
        btns = ttk.Frame(f, style="Card.TFrame")
        btns.pack(anchor="w", pady=(px(f, 6), 0), side=tk.BOTTOM)
        self.open_button = ttk.Button(btns, text="Open night", command=self.open_night)
        self.open_button.pack(side=tk.LEFT)
        app.gates.add(self.open_button, self.night_why)
        self.folder_button = ttk.Button(btns, text="Show its folder", command=self.show_folder)
        self.folder_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        app.gates.add(self.folder_button, self.folder_why)
        self.mark_list_button = ttk.Button(btns, text="Mark pending as sent…", command=self.mark_list_sent)
        self.mark_list_button.pack(side=tk.LEFT, padx=(px(f, 24), 0))
        app.gates.add(self.mark_list_button, self.mark_list_why, "Every pending result of the selected night (or of "
                      "every night under a selected heading) marked sent in one go, e.g. results sent before the "
                      "ledger existed")
        self.export_row = ttk.Frame(btns, style="Card.TFrame")
        self.export_row.pack(side=tk.LEFT, padx=(px(f, 24), 0))
        # packed from the bottom up, so on a small window the list (it scrolls) gives way, never the buttons
        for w in (tf, urow, btns):
            w.pack_forget()
        btns.pack(side=tk.BOTTOM, anchor="w", pady=(px(f, 6), 0))
        urow.pack(side=tk.BOTTOM, fill=tk.X, pady=(px(f, 6), 0))
        tf.pack(fill=tk.BOTH, expand=True)
        self._fill_job = None
        for v in (self.find, self.work, self.start, self.end, self.results, self.group):
            v.trace_add("write", lambda *_: self.fill_soon())

    def library_changed(self):
        """Another library chosen: forget the old one's nights (and any open night) and read the new one next."""
        self.cat = None
        self.night = None
        self.shown = []
        self.stale = True
        self.list_frame.tkraise()

    def _refilled(self):
        self._refilling = False

    def on_select(self):
        sel = self.tree.selection()
        if getattr(self, "_refilling", False):     # fill() putting the selection back: its events come before the
            self.app.refresh_gates()               # idle call that ends this, so the status bar keeps what was done
            return
        if sel and sel[0] not in self.rows:            # a heading row: its whole line on the status bar
            v = self.tree.item(sel[0], "values")
            line = self.group_lines.get(v[0] if v else "", "")
            if line:
                self.app.set_status(line)
        elif sel:
            n = self.rows[sel[0]]
            self.app.set_status(f"{n.target}, {n.night_label}: {catalogue.results_words(n)} · sent: "
                                f"{catalogue.sent_words(n)} · in a series: "
                                f"{', '.join(s.name for s in n.series) or 'no'}")
        self.app.refresh_gates()

    def read_why(self) -> str:
        if not self.app.prefs.get("library"):
            return "Choose your library first (Settings)."
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        return ""

    def night_why(self) -> str:
        return "" if self.selected() else "Select a night in the list (a row under a heading)."

    def heading_folder(self) -> str:
        sel = self.tree.selection()
        if not sel or sel[0] in self.rows or self.group.get() != "target":
            return ""
        v = self.tree.item(sel[0], "values")
        return self.group_roots.get(v[0] if v else "", "")

    def folder_why(self) -> str:
        if self.selected() or self.heading_folder():
            return ""
        return "Select a night in the list (or, grouped by target, a star's heading)."

    def show_folder(self):
        n = self.selected()
        p = n.folder if n is not None else self.heading_folder()
        if p:
            show_where(self.app, p)

    def selected(self):
        sel = self.tree.selection()
        return self.rows.get(sel[0]) if sel else None

    # -- the ledger from the list: every pending result of a night, or of every night under a heading
    def list_targets(self) -> list:
        sel = self.tree.selection()
        if not sel:
            return []
        n = self.rows.get(sel[0])
        return [n] if n is not None else list(getattr(self, "group_nights", {}).get(sel[0], []))

    def mark_list_why(self) -> str:
        ns = self.list_targets()
        if not ns:
            return "Select a night (or a heading, for all its nights)."
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if any(catalogue.is_pending(n) for n in ns):
            return ""
        bad = [n for n in ns if n.ledger_problem]
        if bad:
            return (f"Nothing pending that can be marked: the ledger file of {bad[0].target} {bad[0].night_label}"
                    + (f" (and {len(bad) - 1} more)" if len(bad) > 1 else "") + " can't be read (see its page).")
        return "Nothing pending here: every result is marked sent or not planned (or there are none)."

    def mark_list_sent(self):
        self.flush()
        if self.mark_list_why():
            return
        sel = self.list_targets()
        ns = [n for n in sel if catalogue.is_pending(n)]
        skipped = sum(1 for n in sel if n.ledger_problem)
        k = sum(1 for n in ns for r in catalogue.ledger_rows(n) if r.status == ledger.PENDING)
        what = (f"{ns[0].target}, {ns[0].night_label}" if len(ns) == 1 else
                f"{ingest.nof(len(ns), 'night')} under this heading")
        skip_words = (f" {ingest.nof(skipped, 'night')} with a ledger file that can't be read "
                      f"{'is' if skipped == 1 else 'are'} left alone.") if skipped else ""
        shown = {n.folder: {r.key for r in catalogue.ledger_rows(n) if r.status == ledger.PENDING} for n in ns}
        got = ledger_dialog(self.app, "Mark pending as sent", f"Marks the {ingest.nof(k, 'pending result')} of {what} "
                            "as sent. Leave a box empty to keep what each row says: its own place (AAVSO, ExoFOP, "
                            "ExoClock…), and no date when you don't know it." + skip_words, many=True)
        if got is None:
            return
        done, bad = 0, []
        for n in ns:
            try:
                fresh = ledger.rows(n.folder, catalogue.result_kinds(n), ledger.read(n.folder), n.work)
                keys = [r.key for r in fresh if r.status == ledger.PENDING and r.key in shown[n.folder]]
                ledger.change(n.folder, catalogue.result_kinds(n), n.work, keys, ledger.SENT,
                              to=got["to"] or None, day=got["day"] if got["day"] else "keep",
                              ref=got["ref"] or None, written_by=settings.WRITTEN_BY)
                n.ledger = ledger.read(n.folder)
                done += len(keys)
                self.note_written(n.folder)
            except ledger.Unreadable as exc:
                n.ledger_problem = str(exc)
                bad.append(f"{n.target} {n.night_label}: its ledger file can't be read, so nothing was written ({exc})")
            except (OSError, ValueError) as exc:
                bad.append(f"{n.target} {n.night_label}: {exc}")
        settings.log(f"ledger: marked {done} sent on {len(ns) - len(bad)} night(s)" +
                     ("; not written: " + "; ".join(bad) if bad else ""))
        self.fill()
        if bad:
            self.app.set_status(f"✖ Marked {ingest.nof(done, 'result')} sent; not written for "
                                f"{bad[0]}" + (f" (and {len(bad) - 1} more: they are listed in the window that "
                                               "opened)" if len(bad) > 1 else "") + ".")
            if len(bad) > 1:                             # 1.1.0 (DATA-13): every one shown, not only in the log
                show_list(self.app, "Not marked sent", f"{ingest.nof(len(bad), 'night')} could not be marked sent; "
                          "nothing was written to them:", bad)
        else:
            self.app.set_status(f"Marked {ingest.nof(done, 'result')} sent ({what})."
                                + (f" {ingest.nof(skipped, 'night')} left alone: "
                                   f"{'its ledger file' if skipped == 1 else 'their ledger files'} can't be read."
                                   if skipped else ""))

    def refresh(self):
        lib = self.app.prefs.get("library") or ""
        if self.cat is not None and catalogue.norm_path(self.cat.library) != catalogue.norm_path(lib):
            self.library_changed()
        self.list_frame.tkraise() if self.night is None else self.night_frame.tkraise()
        if self.stale and not self.read_why():
            self.read()
        else:
            self.fill()

    def read(self):
        lib = self.app.prefs.get("library") or ""
        if self.read_why():
            return
        self.stale = False
        if not self.app.status_var.get().endswith("Reading the library again…"):
            self.app.set_status("")   # the busy bar says 'Reading the library: folder 16 of 130…', so the line does
            # not say it a second time beside it (1.4.1); check 6 N3: a rename's confirmation line stays
        self.reading, self.read_problem = True, ""
        try:
            self.app.jobs.run(lambda step, cancel: catalogue.read(lib, step, cancel), self.read_done,
                              "Reading the library")
        except BaseException:
            self.reading = False
            raise
        if getattr(self.app, "page_index", None) == QUALITY_PAGE and not self.app.quality_page.tree.selection():
            self.app.quality_page.show_detail()   # #10: 'Reading the library…' from the moment it starts

    def on_page(self) -> bool:
        return getattr(self.app, "page_index", None) == PAGES.index("Catalog")

    def read_done(self, cat, exc):
        self.reading = False                       # #10: first, so every page drawn from here on sees it ended
        line = self.app.status_var.get()
        if line.endswith(" Reading the library again…"):
            self.app.set_status(line[:-len(" Reading the library again…")])   # check 6 N3: keep the rename line
        try:
            self._read_done(cat, exc)
        finally:
            if getattr(self.app, "page_index", None) == PAGES.index("Sky map"):
                self.app.sky_page.fill()          # 1.3.0: the Sky map draws what was just read
            # check 5 S1: the Quality check list follows every outcome (a failed or called-off read too), so it
            # never shows a night that Refresh already let go
            if getattr(self.app, "page_index", None) == QUALITY_PAGE:
                q = self.app.quality_page
                if exc is not None or cat is None or self.cat is not cat:
                    q.fill(load=False)
                if exc is not None:                # check 6 S1: the folders added by hand are still read (no row
                    q.load_results([dict(folder=p, library=False) for p in q.outside()])   # 'Reading…' for ever)

    def _read_done(self, cat, exc):
        if exc is not None:
            self.stale = True
            # #10: the Quality check page says the read failed, not 'empty' (Fable 141-N3: never a blank reason)
            self.read_problem = str(exc) or type(exc).__name__
            if isinstance(exc, catalogue.NotThere):
                self.app.set_status(f"✖ {self.read_problem}.")
            else:
                self.app.set_status(f"✖ Could not read the library: {self.read_problem}. Details are in "
                                    f"{settings.log_path()}.")
            self.fill(after_read=True)
            return
        if cat is None:                            # called off (closing): read again next time
            self.stale = True
            return
        lib = self.app.prefs.get("library") or ""
        if catalogue.norm_path(cat.library) != catalogue.norm_path(lib):
            self.stale = True                      # the library changed while it was being read
            if self.on_page() or getattr(self.app, "page_index", None) in (QUALITY_PAGE, PAGES.index("Sky map")):
                self.read()                        # check 6 N2: the Quality list (1.3.0: the Sky map) needs it too
            return
        self.cat = cat
        written, self.written_in_read = self.written_in_read, set()
        for x in cat.nights:                       # ledgers written while it read: the file, not the read, wins
            if catalogue.norm_path(x.folder) in written:
                try:
                    x.ledger, x.ledger_problem = ledger.read(x.folder), ""
                except ledger.Unreadable as exc:
                    x.ledger, x.ledger_problem = [], str(exc)
        if self.night is not None:                 # the open night, as just read
            again = next((n for n in cat.nights if catalogue.norm_path(n.folder) ==
                          catalogue.norm_path(self.night.folder)), None)
            if again is None:                      # its folder is gone: nothing to save a note into
                self.night = None
                self.list_frame.tkraise()
            else:
                try:                               # a ledger click while the read ran: the file, not the read, wins
                    again.ledger, again.ledger_problem = ledger.read(again.folder), ""
                except ledger.Unreadable as exc:
                    again.ledger, again.ledger_problem = [], str(exc)
                self.show_night(again)
        self.fill(after_read=True)
        if getattr(self.app, "page_index", None) == QUALITY_PAGE:
            self.app.quality_page.fill()

    def filters(self):
        return dict(find=self.find.get(), work=self.work.get(), start=catalogue.parse_day(self.start.get()),
                    end=catalogue.parse_day(self.end.get()), results=self.results.get())

    def fill_soon(self):
        """Typing in Find a star: the list is refilled once typing pauses (0.2 s), not at every key."""
        if self._fill_job is not None:
            try:
                self.app.after_cancel(self._fill_job)
            except tk.TclError:
                pass
        if self.app.testing:
            self._fill_job = None
            self.fill()
            return
        self._fill_job = self.app.after(200, self._fill_now)

    def _fill_now(self):
        self._fill_job = None
        self.fill()

    def fill(self, after_read: bool = False):
        """after_read (1.4.1, Fable 141-M1): a ✖ or ⚠ line on the status strip (a delete's outcome that landed while the
        read ran, say) is kept, not replaced by the Catalog's count, so it stays on the strip as chapter 6 says."""
        t = self.tree
        keep = self.selected()
        sel = t.selection()
        keep_head = t.item(sel[0], "values")[0] if sel and keep is None and t.item(sel[0], "values") else None
        t.delete(*t.get_children())
        self.rows = {}
        by_target = self.group.get() == "target"
        t.heading("first", text="Night" if by_target else "Target")
        bad = catalogue.day_problem(self.start.get()) or catalogue.day_problem(self.end.get())
        if self.cat is None:
            self.shown = []
            self.hint.set("Reading the library…" if self.app.jobs.busy else "Read the library to see its nights.")
            self.unread_var.set("")
            self.unread_link.pack_forget()
            self.app.refresh_gates()
            return
        self.shown = catalogue.select(self.cat, **self.filters())
        tip = ("Finds a star by its name (spaces and capitals don't matter: HD219134 = HD 219134) or by any part "
               "of a folder name. A night's note is searched too. Double-click a night to open it.")
        self.hint.set(f"⚠ {bad}" if bad else tip)
        self.hint_label.configure(style="Warn.TLabel" if bad else "Hint.TLabel")
        filtered = any((self.find.get().strip(), self.work.get() != "All", self.start.get().strip(),
                        self.end.get().strip(), self.results.get() != "Any"))
        groups = catalogue.by_target(self.shown) if by_target else \
            [(d, None, ns) for d, ns in catalogue.by_night(self.shown)]
        sel_iid = None
        self.group_lines = {}
        self.group_roots = {}
        self.group_nights = {}                      # heading iid → its nights
        for gi, (key, name, ns) in enumerate(groups):
            lights = sum(n.all_lights for n in ns)
            size = catalogue.size_words(sum(n.size for n in ns))
            red = sum(1 for n in ns if n.reduced)
            if by_target:
                dated = sorted(n.night for n in ns if n.night)
                latest = max((n.latest for n in ns if n.night), default=None)
                when = (f"first {ingest.night_name(dated[0])} · " if len(dated) > 1 else "") + \
                    (f"last {ingest.night_name(latest)}, {catalogue.ago_words(latest)}" if latest else "")
                ss = sorted(catalogue.target_series(ns), key=lambda s: (-s.n_nights, -s.mtime))
                ser = (f"{ss[0].name} ({sum(1 for n in ns if ss[0] in n.series)} of {len(ns)})" +
                       (f" +{len(ss) - 1} more" if len(ss) > 1 else "")) if ss else "—"
                pend = sum(1 for n in ns if catalogue.is_pending(n))
                cells = (name, " / ".join(sorted({n.work for n in ns})), ingest.nof(len(ns), "night"), "",
                         f"{red} reduced", when, f"{pend} pending" if pend else "", ser, size)
                sline = catalogue.series_line(ns, self.cat)
                self.group_lines[name] = catalogue.target_head(name, ns, self.cat) + (" — " + sline if sline else "")
                self.group_roots[name] = catalogue.target_root(self.cat.library, ns[0])
            else:
                head = catalogue.night_head(key, ns)
                pend = sum(1 for n in ns if catalogue.is_pending(n))
                cells = (head.split(" · ")[0].replace("Night of ", "").split(" (")[0], "", f"{lights} lights", "",
                         ingest.nof(len({n.key for n in ns}), "target"), f"{red} of {len(ns)} reduced",
                         f"{pend} pending" if pend else "", "", size)
                self.group_lines[cells[0]] = head
            gid = t.insert("", tk.END, text="", open=filtered or gi < 3 or len(groups) <= 6, values=cells,
                           tags=("group",))
            self.group_nights[gid] = ns
            if keep_head is not None and cells[0] == keep_head:      # a selected heading stays selected
                sel_iid = gid
            for n in ns:
                first = n.night_label if by_target else n.target
                res = catalogue.results_words(n)
                sent = catalogue.sent_words(n)
                iid = t.insert(gid, tk.END, text="", values=(
                    first, n.work, catalogue.lights_words(n), n.n_flats, n.source_words(), res, sent,
                    catalogue.series_words(n), catalogue.size_words(n.size)),
                    tags=("warn",) if res.startswith("⚠") or sent.startswith("⚠") else ())
                self.rows[iid] = n
                if keep is not None and n.folder == keep.folder:
                    sel_iid = iid
        self._refilling = True                     # select events from the delete and the re-select below
        try:
            self.app.after_idle(self._refilled)
        except tk.TclError:
            self._refilling = False
        if sel_iid:
            t.selection_set(sel_iid)
            t.see(sel_iid)
        nun = len(self.cat.unread)
        self.unread_var.set(f"{ingest.nof(nun, 'folder')} in the library {'is' if nun == 1 else 'are'} not read as "
                            f"nights." if nun else "")
        if nun:
            self.unread_link.pack(side=tk.LEFT, padx=(px(self.frame, 8), 0))
        else:
            self.unread_link.pack_forget()
        self._fill_unread()
        keep_line = after_read and style.kind_of(self.app.status_var.get()) != "ok"
        if self.on_page() and self.night is None and not keep_line:
            self.app.set_status(catalogue.summary(self.cat, self.shown) +
                                f" Library read {human_time(max(0.0, time.time() - self.cat.read_at))} ago.")
        self.app.refresh_gates()

    def toggle_unread(self):
        self.unread_open = not self.unread_open
        self._fill_unread()

    def _fill_unread(self):
        box = self.unread_box
        for w in box.winfo_children():
            w.destroy()
        if not (self.unread_open and self.cat and self.cat.unread):
            box.pack_forget()
            self.unread_link.configure(text="Show them")
            return
        self.unread_link.configure(text="Hide them")
        box.pack(side=tk.BOTTOM, fill=tk.X, before=self.unread_label.master)     # just under the 'not read' line
        for rel, why in self.cat.unread:
            r = ttk.Frame(box, style="Card.TFrame")
            r.pack(anchor="w")
            Link(r, self.app, os.path.join(self.cat.library, rel), rel).pack(side=tk.LEFT)
            ttk.Label(r, text=f"  {why}", style="Hint.TLabel").pack(side=tk.LEFT)

    def flush(self):
        """A list refill still waiting on the typing pause: do it now (Export and Open act on what is shown)."""
        if self._fill_job is not None:
            try:
                self.app.after_cancel(self._fill_job)
            except tk.TclError:
                pass
            self._fill_now()

    def export(self):
        self.flush()
        if not self.shown:
            return
        if self.app.testing:
            path = self.app.answers.pop(0) if self.app.answers else ""
        else:
            path = filedialog.asksaveasfilename(parent=self.app, title="Export the catalog", defaultextension=".csv",
                                                initialfile="SHOBS-DATA catalog.csv",
                                                filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            catalogue.export_csv(path, self.shown)
        except OSError as exc:
            self.app.set_status(f"✖ Could not write {path}: {exc}")
            return
        self.app.set_status(f"Exported {ingest.nof(len(self.shown), 'target-night')} to {path}.")
        for w in self.export_row.winfo_children():
            w.destroy()
        ttk.Label(self.export_row, text="Exported:", style="Hint.TLabel").pack(side=tk.LEFT)
        Link(self.export_row, self.app, path, os.path.basename(path)).pack(side=tk.LEFT, padx=(px(self.frame, 4), 0))

    # -- one night
    def _build_night(self, f):
        top = ttk.Frame(f, style="Card.TFrame")
        top.pack(fill=tk.X)
        ttk.Button(top, text="← Catalog", command=self.back).pack(side=tk.LEFT)
        self.night_title = tk.StringVar()
        ttk.Label(top, textvariable=self.night_title, style="Section.TLabel").pack(side=tk.LEFT, padx=(px(f, 14), 0))
        self.where_row = ttk.Frame(f, style="Card.TFrame")
        self.where_row.pack(fill=tk.X, pady=(px(f, 4), px(f, 6)))
        body = ttk.Frame(f, style="Card.TFrame")
        body.pack(fill=tk.BOTH, expand=True)
        self.text = tk.Text(body, wrap="word", font=style.font(10), bg=style.CARD, relief="flat", borderwidth=0,
                            height=14, cursor="arrow", padx=px(f, 2))
        sb = ttk.Scrollbar(body, orient=tk.VERTICAL, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        self.text.tag_configure("h", font=style.font(11, "bold"), foreground=style.SIDE, spacing1=px(f, 8),
                                spacing3=px(f, 2))
        self.text.configure(tabs=(px(f, 118),))
        self.text.tag_configure("k", font=style.font(10, "bold"), lmargin1=px(f, 6), lmargin2=px(f, 118))
        self.text.tag_configure("v", lmargin1=px(f, 6), lmargin2=px(f, 118))
        self.text.tag_configure("hint", foreground=style.HINT)
        self.text.tag_configure("warn", foreground=style.WARN_FG, background=style.WARN_BG)
        self.text.tag_configure("link", foreground=style.OK, underline=True)
        self.text.tag_bind("link", "<Enter>", lambda _e: self.text.configure(cursor="hand2"))
        self.text.tag_bind("link", "<Leave>", lambda _e: self.text.configure(cursor="arrow"))
        self.links: dict = {}                        # tag → path
        self._build_ledger(f)
        nrow = ttk.Frame(f, style="Card.TFrame")
        nrow.pack(fill=tk.X, pady=(px(f, 8), 0))
        ttk.Label(nrow, text="Night note", style="Section.TLabel").pack(anchor="w")
        ttk.Label(nrow, text="Kept with the night (night_note.txt in its folder) and searched by Find a star.",
                  style="Hint.TLabel").pack(anchor="w")
        self.note = tk.Text(nrow, height=2, wrap="word", font=style.font(10), relief="solid", borderwidth=1)
        self.note.pack(fill=tk.X, pady=(px(f, 4), 0))
        btns = ttk.Frame(f, style="Card.TFrame")
        btns.pack(anchor="w", pady=(px(f, 8), 0))
        self.save_note_button = style.green_button(btns, "Save note", self.save_note)
        self.save_note_button.pack(side=tk.LEFT)
        self.app.gates.add(self.save_note_button, self.note_why)
        self.rename_button = ttk.Button(btns, text="Rename Ouput to Output…", command=self.rename)
        self.rename_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        self.app.gates.add(self.rename_button, self.rename_why)
        # 1.0.0 (John's call in the shot session): no 'Reduce in SHOBS-P' placeholder; SHOBS-P opening a night from
        # here is on the later list
        # packed from the bottom up, so on a small window the frames text (it scrolls) gives way, never the ledger,
        # the note or the buttons
        for w in (body, self.ledger_box, nrow, btns):
            w.pack_forget()
        btns.pack(side=tk.BOTTOM, anchor="w", pady=(px(f, 8), 0))
        nrow.pack(side=tk.BOTTOM, fill=tk.X, pady=(px(f, 8), 0))
        self.ledger_box.pack(side=tk.BOTTOM, fill=tk.X, pady=(px(f, 8), 0))
        body.pack(fill=tk.BOTH, expand=True)

    def _build_ledger(self, f):
        """M4: where the night's results went. A row per result usually sent (found in Output) and the rows added by
        hand; kept in night_ledger.json in the night folder."""
        box = self.ledger_box = ttk.Frame(f, style="Card.TFrame")
        box.pack(fill=tk.X, pady=(px(f, 8), 0))
        ttk.Label(box, text="Ledger: where the results went", style="Section.TLabel").pack(anchor="w")
        self.ledger_hint = tk.StringVar()
        self.ledger_hint_label = ttk.Label(box, textvariable=self.ledger_hint, style="Hint.TLabel", justify=tk.LEFT)
        self.ledger_hint_label.pack(anchor="w", fill=tk.X)
        style_follow(self.ledger_hint_label, box)
        tf = ttk.Frame(box, style="Card.TFrame")
        tf.pack(fill=tk.X, pady=(px(f, 4), 0))
        lt = self.ledger_tree = ttk.Treeview(tf, columns=LEDGER_COLS, show="headings", selectmode="extended",
                                             height=4)
        widths = {"result": 130, "file": 190, "to": 180, "status": 90, "date": 76, "ref": 150}
        for c in LEDGER_COLS:
            lt.heading(c, text=LEDGER_HEADS[c])
            lt.column(c, width=px(f, widths[c]), anchor="w", stretch=c in ("file", "ref"))
        sb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=lt.yview)
        lt.configure(yscrollcommand=sb.set)
        lt.pack(side=tk.LEFT, fill=tk.X, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        self.ledger_hsb = keep_columns(lt, tf, sb)
        lt.tag_configure("pending", font=style.font(10, "bold"))
        lt.tag_configure("quiet", foreground=style.HINT)
        style.HeadingTips(lt, {
            "status": "Pending: made, not sent yet. ✔ Sent: where, when and a reference. Not planned: kept out of "
                      "Pending (e.g. a second report you won't send).",
            "file": "The result in the night's Output folder (gone = no longer there; the row is kept)."}, cells=True)
        lt.bind("<<TreeviewSelect>>", lambda _e: self.app.refresh_gates())
        lt.bind("<Double-1>", self.on_ledger_double)
        self.ledger_rows: dict = {}                    # iid → ledger.Row
        btns = ttk.Frame(box, style="Card.TFrame")
        btns.pack(anchor="w", pady=(px(f, 6), 0))
        gates = self.app.gates
        b = ttk.Button(btns, text="Mark sent…", command=self.mark_sent)
        b.pack(side=tk.LEFT)
        gates.add(b, self.mark_why, "Where it went, the date (if known) and a reference; also changes a sent row")
        b = ttk.Button(btns, text="Not planned", command=lambda: self.set_status_of(ledger.NOT_PLANNED))
        b.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        gates.add(b, lambda: self.status_why(ledger.NOT_PLANNED), "Keeps the selected rows out of Pending")
        b = ttk.Button(btns, text="Pending again", command=lambda: self.set_status_of(ledger.PENDING))
        b.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        gates.add(b, lambda: self.status_why(ledger.PENDING), "Back to not sent yet (its date and reference are "
                  "cleared)")
        b = ttk.Button(btns, text="Add a row…", command=self.add_row)
        b.pack(side=tk.LEFT, padx=(px(f, 24), 0))
        gates.add(b, self.add_why, "Something sent that is not a file in Output, e.g. times of maximum emailed to "
                  "a campaign team")
        b = ttk.Button(btns, text="Remove row", command=self.remove_rows)
        b.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        gates.add(b, self.remove_why)

    def on_list_double(self, e):
        """Double-click on a night opens it; on a heading's divider (resizing a column) it does nothing."""
        if self.tree.identify_region(e.x, e.y) in ("cell", "tree"):
            self.open_night()

    def on_ledger_double(self, e):
        if self.ledger_tree.identify_region(e.x, e.y) == "cell" and not self.mark_why():
            self.mark_sent()

    def ledger_sel(self) -> list:
        return [self.ledger_rows[i] for i in self.ledger_tree.selection() if i in self.ledger_rows]

    def ledger_block(self) -> str:
        n = self.night
        if n is None:
            return "Open a night first."
        if n.ledger_problem:
            return (f"The night's ledger file can't be read, so it is left as it is: {n.ledger_problem}. Fix or "
                    "rename it, then read the library again.")
        return ""

    def mark_why(self) -> str:
        return self.ledger_block() or ("" if self.ledger_sel() else "Select one or more rows in the ledger.")

    def status_why(self, status: str) -> str:
        why = self.ledger_block()
        if why:
            return why
        sel = self.ledger_sel()
        if not sel:
            return "Select one or more rows in the ledger."
        if all(r.status == status for r in sel):
            return f"{'It is' if len(sel) == 1 else 'They are'} {STATUS_WORDS[status].replace('✔ ', '').lower()} " \
                   "already."
        return ""

    def add_why(self) -> str:
        return self.ledger_block()

    def remove_why(self) -> str:
        why = self.ledger_block()
        if why:
            return why
        sel = self.ledger_sel()
        if not sel:
            return "Select a row you added (or one whose file is gone)."
        if not all(r.by_hand or not r.there for r in sel):
            return ("A result still in Output can't be removed (it would only come back): mark it Not planned "
                    "instead.")
        return ""

    def note_written(self, folder: str) -> None:
        """A night's ledger written while the library is being read: that read may have passed the night already, so
        when it lands the night's ledger is read again from its file."""
        if self.app.jobs.busy:
            self.written_in_read.add(catalogue.norm_path(folder))

    def _ledger_write(self, fn, done_words: str) -> None:
        n = self.night
        try:
            fn(n)
            self.note_written(n.folder)
            n.ledger = ledger.read(n.folder)
        except ledger.Unreadable as exc:           # damaged since the library was read: say so, grey the buttons
            n.ledger, n.ledger_problem = [], str(exc)
            self.fill_ledger()
            self.app.set_status(f"⚠ The night's ledger file can't be read, so nothing was written: {exc}.")
            return
        except (OSError, ValueError) as exc:
            self.app.set_status(f"✖ Could not write the ledger in {n.folder}: {exc}")
            return
        settings.log(f"ledger: {n.folder}: {done_words}")
        keep = {r.key for r in self.ledger_sel()}
        self.fill_ledger(keep)
        self.app.set_status(f"{n.target}, {n.night_label}: {done_words}. " + self.ledger_status(n))

    def mark_sent(self):
        """One row: the boxes show what it says now (a pending row: today), and what you leave is what it says.
        Several rows: an empty box keeps what each row already says."""
        if self.mark_why():
            return
        n, sel = self.night, self.ledger_sel()
        one = sel[0] if len(sel) == 1 else None
        if one is not None:
            intro = f"{one.result}" + (f" ({one.shown(len(n.outputs) > 1)})" if one.file else "") + \
                f" of {n.target}, {n.night_label}."
            got = ledger_dialog(self.app, "Mark sent", intro, to=one.to,
                                day=ledger.date_words(one.date) if one.status == ledger.SENT else
                                ingest.day_name(date.today()), ref=one.ref, usual=one.usual)
        else:
            tos = {r.to for r in sel}
            fresh = all(r.status != ledger.SENT for r in sel)
            intro = f"The {len(sel)} selected rows of {n.target}, {n.night_label}."
            got = ledger_dialog(self.app, "Mark sent", intro, to=tos.pop() if len(tos) == 1 else "",
                                day=ingest.day_name(date.today()) if fresh else "", many=True)
        if got is None:
            return
        keys = [r.key for r in sel]
        if one is not None:                           # an emptied place is its usual one, named (it never drifts)
            to, day, ref = got["to"] or one.usual, got["day"], got["ref"]
        else:
            to, day, ref = got["to"] or None, got["day"] or "keep", got["ref"] or None
        self._ledger_write(lambda nn: ledger.change(nn.folder, catalogue.result_kinds(nn), nn.work, keys, ledger.SENT,
                                                    to=to, day=day, ref=ref, written_by=settings.WRITTEN_BY),
                           f"{ingest.nof(len(keys), 'row')} marked sent")

    def set_status_of(self, status: str):
        if self.status_why(status):
            return
        keys = [r.key for r in self.ledger_sel() if r.status != status]
        self._ledger_write(lambda nn: ledger.change(nn.folder, catalogue.result_kinds(nn), nn.work, keys, status,
                                                    written_by=settings.WRITTEN_BY),
                           f"{ingest.nof(len(keys), 'row')} marked {STATUS_WORDS[status].replace('✔ ', '').lower()}")

    def add_row(self):
        if self.add_why():
            return
        n = self.night
        got = ledger_dialog(self.app, "Add a row", f"Something of {n.target}, {n.night_label} that was (or will be) "
                            "sent but is not a file in its Output folder.", name="", status=ledger.SENT,
                            day=ingest.day_name(date.today()))
        if got is None:
            return
        self._ledger_write(lambda nn: ledger.add(nn.folder, catalogue.result_kinds(nn), nn.work, got["name"],
                                                 to=got["to"], status=got["status"], day=got["day"],
                                                 ref=got["ref"], written_by=settings.WRITTEN_BY),
                           f"row '{got['name']}' added")

    def remove_rows(self):
        if self.remove_why():
            return
        sel = self.ledger_sel()
        words = f"'{sel[0].result}'" if len(sel) == 1 else f"these {len(sel)} rows"
        key = ask(self.app, "Remove from the ledger?", f"Take {words} out of the night's ledger? What it says about "
                  "where the result went is lost.", [("keep", "Keep"), ("remove", "Remove")], safe="keep")
        if key != "remove":
            return
        keys = [r.key for r in sel]
        self._ledger_write(lambda nn: ledger.remove(nn.folder, catalogue.result_kinds(nn), nn.work, keys,
                                                    written_by=settings.WRITTEN_BY),
                           f"{ingest.nof(len(keys), 'row')} removed")

    @staticmethod
    def ledger_status(n) -> str:
        if n.ledger_problem:
            return "⚠ Its ledger file can't be read."
        rs = catalogue.ledger_rows(n)
        pend = [r for r in rs if r.status == ledger.PENDING]
        if not rs:
            return "Nothing to send."
        if not pend:
            return "Nothing pending."
        where = sorted({ledger.short_place(r.to) or r.result for r in pend})
        return f"{ingest.nof(len(pend), 'result')} pending ({', '.join(where)})."

    def fill_ledger(self, keep_keys: set | None = None):
        n = self.night
        lt = self.ledger_tree
        lt.delete(*lt.get_children())
        self.ledger_rows = {}
        if n is None:
            return
        if n.ledger_problem:
            self.ledger_hint.set(f"⚠ {n.ledger_problem}. It is left as it is (nothing here writes over it): fix or "
                                 "rename it, then read the library again.")
            self.ledger_hint_label.configure(style="Warn.TLabel")
            return
        rs = catalogue.ledger_rows(n)
        self.ledger_hint_label.configure(style="Hint.TLabel")
        self.ledger_hint.set("A row for each AAVSO report, ExoFOP package, ExoClock file and times-of-extremum file "
                             "in Output, plus rows you add. Kept in night_ledger.json in the night folder."
                             if rs else "Nothing in Output that is usually sent. Add a row… for anything sent "
                             "another way.")
        sel = []
        for r in rs:
            file_words = (r.shown(len(n.outputs) > 1) + ("" if r.there else "  (gone)")) if r.file else \
                "(added by hand)"
            iid = lt.insert("", tk.END, values=(r.result, file_words, r.to or "—", STATUS_WORDS[r.status],
                                                ledger.date_words(r.date) or ("—" if r.status != ledger.SENT
                                                                              else "not known"),
                                                r.ref), tags=("pending",) if r.status == ledger.PENDING else
                            ("quiet",) if r.status == ledger.NOT_PLANNED or not r.there else ())
            self.ledger_rows[iid] = r
            if keep_keys and r.key in keep_keys:
                sel.append(iid)
        lt.configure(height=max(2, min(4, len(rs))))
        if sel:
            lt.selection_set(sel)
        self.app.refresh_gates()

    def open_night(self):
        self.flush()
        n = self.selected()
        if n is not None:
            self.show_night(n)
        elif self.heading_folder():
            show_where(self.app, self.heading_folder())

    def note_pending(self) -> bool:
        n = self.night
        return n is not None and self.note.get("1.0", tk.END).strip() != (n.note or "").strip()

    def keep_or_lose_note(self) -> bool:
        """Leaving a night with a changed note: ask to save it (the safe answer). False when the save failed."""
        if not self.note_pending():
            return True
        key = ask(self.app, "Save the note?", f"The note for {self.night.target} {self.night.night_label} has changed "
                  "and is not saved yet.", [("lose", "Don't save"), ("save", "Save note")], safe="save",
                  green="save")
        if key == "save":
            return self.save_note()
        return True

    def back(self):
        if not self.keep_or_lose_note():
            return
        self.night = None
        self.list_frame.tkraise()
        self.fill()

    def note_why(self) -> str:
        n = self.night
        if n is None:
            return "Open a night first."
        if self.note.get("1.0", tk.END).strip() == (n.note or "").strip():
            return "The note is saved (type to change it)."
        return ""

    def rename_why(self) -> str:
        n = self.night
        if n is None or not n.misspelled:
            return "Nothing to rename: no results folder of this night is spelled Ouput."
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        return catalogue.rename_problem(n.misspelled[0])

    def save_note(self) -> bool:
        n = self.night
        if n is None:
            return False
        text = self.note.get("1.0", tk.END).strip()
        try:
            catalogue.write_note(n.folder, text)
        except OSError as exc:
            self.app.set_status(f"✖ Could not save the note in {n.folder}: {exc}")
            return False
        n.note = text
        self.app.set_status(f"Note saved with {n.target} {n.night_label}." if text else
                            f"Note removed from {n.target} {n.night_label}.")
        self.app.refresh_gates()
        return True

    def rename(self):
        n = self.night
        if n is None or self.rename_why():
            return
        o = n.misspelled[0]
        new = catalogue.fixed_name(o.name)
        key = ask(self.app, "Rename the results folder?",
                  f"Rename '{o.name}' to '{new}' in {n.folder}?\n\nOnly the folder's name changes; nothing in it is "
                  "touched. A SHOBS-P series or settings file that names the old folder keeps the old name.",
                  [("no", "Leave it"), ("yes", "Rename")], safe="no", green="yes")
        if key != "yes":
            return
        try:
            catalogue.rename_output(o)
        except OSError as exc:
            self.app.set_status(f"✖ Could not rename {o.name}: {exc}")
            return
        settings.log(f"catalogue: renamed {o.folder} to {new}")
        follow = ""
        if os.path.dirname(o.folder) == n.folder:          # the ledger names its files by the results folder
            try:
                moved = ledger.rename_folder(n.folder, o.name, new, settings.WRITTEN_BY)
                if moved:
                    settings.log(f"ledger: {n.folder}: {moved} row(s) follow {o.name} -> {new}")
            except (OSError, ValueError) as exc:           # Unreadable included: the file is left as it is
                follow = f" ⚠ Its ledger could not follow the new name ({exc}): its rows still name {o.name}."
                settings.log(f"ledger: {n.folder}: rows not moved to {new}: {exc}")
        # the open night follows the new folder at once, so a ledger click during the read acts on the right rows
        o.folder, o.misspelled = os.path.join(os.path.dirname(o.folder), new), "ouput" in new.lower()
        n.kinds_cache = None
        try:
            n.ledger, n.ledger_problem = ledger.read(n.folder), ""
        except ledger.Unreadable as exc:
            n.ledger, n.ledger_problem = [], str(exc)
        self.show_night(n)
        self.note_written(n.folder)
        self.app.set_status(f"Renamed {o.name} to {new}.{follow} Reading the library again…")
        self.read()

    def _link(self, path: str, words: str | None = None):
        tag = f"link{len(self.links)}"
        self.links[tag] = path
        self.text.insert(tk.END, words or path, ("link", tag, "v"))
        self.text.tag_bind(tag, "<Button-1>", lambda _e, p=path: show_where(self.app, p))

    def _kv(self, key: str, value: str = "", tags=()):
        self.text.insert(tk.END, f"{key}\t", ("k",))
        if value:
            self.text.insert(tk.END, value, ("v", *tags))

    def show_night(self, n):
        same = self.night is not None and catalogue.norm_path(self.night.folder) == catalogue.norm_path(n.folder)
        typed = self.note.get("1.0", tk.END).strip() if same and self.note_pending() else None
        if not same and self.night is not None and not self.keep_or_lose_note():
            return
        picked = {r.key for r in self.ledger_sel()} if same else None   # a read landing keeps the rows you picked
        self.night = n
        self.night_frame.tkraise()
        span = catalogue.night_head(n.night, [n]).split(" · ")[0].replace("Night of ", "night of ")
        self.night_title.set(f"{n.target} · {span}")
        for w in self.where_row.winfo_children():
            w.destroy()
        Link(self.where_row, self.app, n.folder).pack(side=tk.LEFT)
        ttk.Label(self.where_row, text=f"  · {n.work} · {catalogue.size_words(n.size)}", style="Hint.TLabel").pack(
            side=tk.LEFT)
        tx = self.text
        tx.configure(state="normal")
        tx.delete("1.0", tk.END)
        for tag in self.links:
            tx.tag_delete(tag)
        self.links = {}
        tx.insert(tk.END, "The frames\n", ("h",))
        bits = [catalogue.lights_words(n)]
        if n.filter:
            bits.append(f"filter {n.filter}")
        if n.binning:
            bits.append(f"bin {n.binning}")
        if n.first:
            bits.append("first " + local_hm(n.first, n.longitude))
        if n.last and n.last != n.first:
            bits.append("last " + local_hm(n.last, n.longitude))
        self._kv("Lights", ", ".join(bits) + "   ")
        self._link(n.lights_dir, os.path.basename(n.lights_dir))
        tx.insert(tk.END, "\n")
        if n.exposures:
            self._kv("", catalogue.exposure_words(n))
            tx.insert(tk.END, "\n")
        if n.last_night:
            self._kv("", f"⚠ These lights run from the night of {ingest.night_name(n.night)} to the night of "
                         f"{ingest.night_name(n.last_night)}: more than one night in one folder. Give each night its "
                         "own folder to see them apart.", ("warn",))
            tx.insert(tk.END, "\n")
        if n.problem:
            self._kv("", f"⚠ {n.problem}; details are in {settings.log_path()}.", ("warn",))
            tx.insert(tk.END, "\n")
        for d, cnt in n.extra:
            self._kv("", f"+ {cnt} more in ")
            self._link(d, os.path.relpath(d, n.folder))
            tx.insert(tk.END, "\n")
        if n.said:
            self._kv("", f"Their headers say IMAGETYP '{n.said}'; their names and folder say Light, so they are "
                         "listed as lights.", ("hint",))
            tx.insert(tk.END, "\n")
        cam = [n.camera or "camera not named"]
        if n.gain is not None:
            cam.append(f"gain {n.gain:g}")
        if n.offset is not None:
            cam.append(f"offset {n.offset:g}")
        if n.temp is not None:
            cam.append(f"{n.temp:g} °C")
        self._kv("Camera", " · ".join([cam[0], ", ".join(cam[1:])]) if len(cam) > 1 else cam[0])
        tx.insert(tk.END, "\n")
        if n.ra is not None:
            self._kv("Pointing", ra_dec_words(n.ra, n.dec) + (f" · focus {n.focus:g}" if n.focus is not None else ""))
            tx.insert(tk.END, "\n")
        a0, a1 = n.airmass
        if a0 is not None:
            self._kv("Airmass", f"{a0:.2f}" + (f" – {a1:.2f}" if a1 is not None and abs(a1 - a0) > 0.005 else "")
                     + " (first and last frame)")
            tx.insert(tk.END, "\n")
        if n.flat_dir:
            self._kv("Flats", f"{n.n_flats}" + (f", focus {n.flat_focus:g}" if n.flat_focus is not None else "")
                     + (" (lights at " + f"{n.focus:g})" if n.focus is not None and n.flat_focus is not None and
                        abs(n.focus - n.flat_focus) > 0.5 else "") + "   ")
            self._link(n.flat_dir, os.path.basename(n.flat_dir))
        else:
            self._kv("Flats", "none in the night folder")
        tx.insert(tk.END, "\n")
        darks = self._darks(n)
        if darks:
            self._kv("Darks", f"library set {darks[1]}   ")
            self._link(darks[0], os.path.relpath(darks[0], self.cat.library) if self.cat else darks[0])
            tx.insert(tk.END, "\n")
        self._kv("From", n.source_words() + (f" · {n.ingested}" if n.ingested else ""))
        if n.ingested:
            tx.insert(tk.END, "   ")
            self._link(os.path.join(n.folder, "ingest_log.txt"), "ingest log")
        tx.insert(tk.END, "\n")
        tx.insert(tk.END, "Night results (Output)\n", ("h",))
        kinds = catalogue.result_kinds(n)
        for o in n.misspelled:
            self._kv("", f"⚠ A results folder is named '{o.name}', not Output (Rename… below).   ", ("warn",))
            self._link(o.folder, o.name)
            tx.insert(tk.END, "\n")
        if not kinds:
            self._kv("", "Nothing yet." if not n.outputs else "The Output folder is empty.", ("hint",))
            if n.outputs:
                tx.insert(tk.END, "   ")
                self._link(n.outputs[0].folder, n.outputs[0].name)
            tx.insert(tk.END, "\n")
        for k, paths in kinds.items():
            self._kv(k[:1].upper() + k[1:])
            for i, p in enumerate(paths):
                if i:
                    tx.insert(tk.END, "\n")
                    self._kv("")
                self._link(p, os.path.basename(p))
            tx.insert(tk.END, "\n")
        if n.made_by:
            self._kv("Made by", n.made_by + " (from its settings file)")
            tx.insert(tk.END, "\n")
        self._kv("In a series", "" if n.series else "No (a single night).")
        for i, s in enumerate(n.series):
            if i:
                tx.insert(tk.END, "\n")
                self._kv("")
            self._link(s.path, s.name)
            tx.insert(tk.END, f"  ({s.n_nights} nights)", ("hint",))
        tx.insert(tk.END, "\n")
        for s in n.series:
            for p in s.reports[-1:] + s.times[:1]:
                self._kv("", f"with {s.name}: ")
                self._link(p, os.path.basename(p))
                tx.insert(tk.END, "\n")
        tx.configure(state="disabled")
        self.note.delete("1.0", tk.END)
        self.note.insert("1.0", typed if typed is not None else (n.note or ""))     # typed, unsaved text is kept
        if n.misspelled:
            o = n.misspelled[0]
            self.rename_button.configure(text=f"Rename {o.name} to {catalogue.fixed_name(o.name)}…")
        else:
            self.rename_button.configure(text="Rename Ouput to Output…")
        self.fill_ledger(picked)
        self.app.set_status((f"{n.target}, {n.night_label}: {n.all_lights} lights, {n.n_flats} flats; "
                             + ("reduced. " if n.reduced else "not reduced yet. ")
                             + (self.ledger_status(n) if n.reduced or n.ledger or n.ledger_problem else "")).strip())
        self.app.refresh_gates()

    def _darks(self, n):
        """The library's dark set for the lights' exposure, when there is one: (folder, words)."""
        if self.cat is None or n.exptime is None:
            return None
        root = os.path.join(self.cat.library, "Darks")
        for name in catalogue._listdir(root):
            exp = ingest._exp_of_folder(name)
            if exp is not None and catalogue._same_exposure(exp, n.exptime):     # 59.995 s lights: the 60 s darks
                p = os.path.join(root, name)
                cnt = sum(1 for x in catalogue._listdir(p) if catalogue.is_fits(x))
                return p, f"{name}, {ingest.nof(cnt, 'frame')}"
        return None


# ---- Ingest history (the Ingest log page until 0.4.0) ---------------------------------------------------------------
class LogPage:
    """Every ingest, newest first (data_ingest_log.jsonl), in its own window from the Ingest page's Ingest history…"""
    COLS = ("when", "source", "files", "verified", "failed", "deleted", "time")
    HEADS = {"when": "When", "source": "Source", "files": "Files", "verified": "Verified", "failed": "Failed",
             "deleted": "Originals deleted", "time": "Took"}

    def __init__(self, app: "App", parent):
        self.app = app
        f = self.frame = ttk.Frame(parent, style="Card.TFrame")
        self.tree = ttk.Treeview(f, columns=self.COLS, show="headings", selectmode="browse", height=6)
        for c in self.COLS:
            self.tree.heading(c, text=self.HEADS[c])
            self.tree.column(c, width=px(f, 240 if c == "source" else 170 if c == "when" else 86),
                             anchor="w" if c in ("when", "source") else "center", stretch=c == "source")
        style.fit_headings(self.tree)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show())
        dbox = ttk.Frame(f, style="Card.TFrame")
        dbox.pack(fill=tk.BOTH, expand=True, pady=(px(f, 8), 0))
        self.detail = tk.Text(dbox, height=10, wrap="none", font=(style.MONO_FONT, 10), bg="#f7f9fa", relief="flat",
                              borderwidth=1)
        xs = ttk.Scrollbar(dbox, orient=tk.HORIZONTAL, command=self.detail.xview)   # long folder paths
        self.detail.configure(xscrollcommand=xs.set)
        xs.pack(side=tk.BOTTOM, fill=tk.X)
        self.detail.pack(fill=tk.BOTH, expand=True)
        row = ttk.Frame(f, style="Card.TFrame")
        row.pack(side=tk.BOTTOM, anchor="w", pady=(px(f, 8), 0), before=self.tree)    # never squeezed out
        self.open_button = ttk.Button(row, text="Open this folder", command=self.open_selected)
        self.open_button.pack(side=tk.LEFT)
        app.gates.add(self.open_button, self.open_why)
        self.entries: list = []
        self.frame.pack(fill=tk.BOTH, expand=True)

    def refresh(self):
        self.entries = list(reversed(ingest.read_ingest_log()))
        self.tree.delete(*self.tree.get_children())
        for i, e in enumerate(self.entries):
            self.tree.insert("", tk.END, iid=str(i), values=(
                e.get("when", ""), e.get("source", ""), e.get("files", 0),
                e.get("verified", (e.get("copied", 0) or 0) + (e.get("already", 0) or 0)),
                ("✖ " if e.get("failed") else "") + str(e.get("failed", 0)),
                e.get("deleted_originals", 0), human_time(e.get("seconds", 0) or 0)))
        if self.entries:
            self.tree.selection_set("0")
        self.show()
        self.app.refresh_gates()

    def current(self):
        sel = self.tree.selection()
        return self.entries[int(sel[0])] if sel else None

    def show(self):
        e = self.current()
        self.detail.configure(state="normal")
        self.detail.delete("1.0", tk.END)
        if e:
            out = [f"{e.get('when')}  from {e.get('source')}  into {e.get('library')}"]
            if e.get("cancelled"):
                out.append("Called off before the end.")
            for r in e.get("replaced", []):
                out.append(f"Replaced: {r}")
            for g in e.get("groups", []):
                out.append(f"  {g.get('night', ''):12s} {g.get('label', '')[:34]:34s} {g.get('verified', 0):>4}/"
                           f"{g.get('files', 0):<4} {g.get('state', '')[:30]:30s} {g.get('folder', '')}")
            for x in e.get("name_fixes", []):
                obj = f", OBJECT now '{x.get('object')}'" if x.get("on") and x.get("object") else ""
                if x.get("kind") == "cut":                # Fable D120-12: said as what it is
                    how = ("filed under the whole name" if x.get("on") else       # Fable D120R6-4
                           "already in the whole name's folder with the name as shot" if x.get("library") else
                           "kept under the cut name (unticked)")
                    out.append(f"Name fix {x.get('night', '')}: {x.get('frames')} light(s) named '{x.get('shot_as')}' "
                               f"(the camera cut the name short) are {x.get('filed_as')}: {how}{obj}")
                    continue
                how = "filed by pointing" if x.get("on") else "kept under its name (unticked)"
                out.append(f"Name fix {x.get('night', '')}: {x.get('frames')} light(s) named '{x.get('shot_as')}' "
                           f"point at {x.get('filed_as')}: {how}{obj}")
            for x in e.get("type_fixes", []):           # 1.4.0 (#7, Fable 140-5)
                n = x.get("frames", 0)
                how = (("filed as a light" if n == 1 else "filed as lights") if x.get("on") else
                       ("kept as a flat" if n == 1 else "kept as flats") + (
                           " (unticked)" if x.get("all_signs") else f" ({x.get('doubt') or 'not every sign agrees'})"))
                out.append(f"Lights saved as flats {x.get('night', '')}: {ingest.nof(n, 'frame')} labeled Flat, "
                           f"{x.get('filed_as', '')}: {how}")
            for line in e.get("left_on_source", []):
                out.append(f"⚠ Left on the source: {line}")
            stopped = e.get("delete_stopped")
            if stopped:
                n = stopped if isinstance(stopped, int) and stopped is not True else 0
                out.append("The delete of the originals was stopped before the end"
                           + (f": {ingest.nof(n, 'original')} not reached {'is' if n == 1 else 'are'} still on the "
                              "source." if n else "."))
            for p, why in e.get("kept_originals", []):     # 1.2.0 (Fable D120-2); a mark only where it needs you
                mark = ("✖ " if why in OLD_REREAD else
                        "" if why in (GUARD, ingest.STOPPED) else "⚠ ")
                out.append(f"{mark}Original kept: {p}  ({why})")
            self.detail.insert("1.0", "\n".join(out))
        self.detail.configure(state="disabled")
        self.app.refresh_gates()

    def selected_folder(self) -> str:
        e = self.current()
        if not e:
            return ""
        for g in e.get("groups", []):
            if g.get("verified") and self.app.probe.is_dir(g.get("folder", "")):
                return g["folder"]
        return ""

    def open_why(self) -> str:
        e = self.current()
        if not e:
            return "Select an ingest above."
        if self.selected_folder():
            return ""
        known = [self.app.probe.is_dir(g.get("folder", "")) for g in e.get("groups", []) if g.get("verified")]
        if None in known:
            return "Looking for its folders…"
        return "Select an ingest above. (None of its folders is there any more.)"

    def open_selected(self):
        e = self.current()
        if e:
            self.app.probe.now(*[g.get("folder", "") for g in e.get("groups", [])])
        p = self.selected_folder()
        if p:
            open_folder(p)


# ---- Quality check (M5) ----------------------------------------------------------------------------------------------
DRIFT_BG = "#e3daf4"             # Field position strip: past the drift limit (never like the cloud-hit orange)
HFR_FWHM_WORDS = ("Star size is the half-flux radius (HFR). SHOBS-FLUX and SHOBS-P give FWHM, the full width at half "
                  "maximum: about 2 × HFR for the same stars.")


def hfr_unit(res: dict) -> str:
    """The Star size unit of a result: '″' or 'px' (1.2.0 results say it; older ones: from their Star size words)."""
    u = res.get("hfr_unit")
    if u in ("arcsec", "px"):
        return "″" if u == "arcsec" else "px"
    words = dict((c[0], c[1]) for c in res.get("checks", []) if isinstance(c, (list, tuple)) and len(c) == 2)
    w = str(words.get("Star size", ""))
    return "″" if "″" in w else "px" if " px" in w else ""


def axis_num(v: float) -> str:
    """A strip's range number: whole numbers with thousands commas from 1,000 up (65,535 ADU, never 6.554e+04);
    four significant figures below."""
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.4g}"


class QualityPage:
    """M5: the quality check. Tick nights, Run checks; each night's verdict and its plots. Frames are only read; the
    result is one small file in the night folder (outside folders: in ~/.shobs/data_quality). Limits: Settings."""

    SHOW = ("All nights", "Not checked", "Checked")

    def __init__(self, app: "App", parent):
        self.app = app
        self.items: dict = {}                 # iid → dict(folder, label, lights, target, library, result)
        self.ticked: set = set()              # folders ticked
        self._keep: set = set()               # nights checked since the last Refresh: listed whatever Show says
        self.hidden_ticked = 0                # ticked nights the Show choice hides
        self.running = False
        self.stopped = False
        self._read_cache: dict = {}           # results file path → ((mtime, size), what qc.read gave): worker only
        self._results: dict = {}              # results file path → what qc.read gave, as last read (window side)
        self._loading = False
        f = self.frame = ttk.Frame(parent, style="Card.TFrame")
        body = ttk.Frame(f, style="Card.TFrame")
        body.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(body, style="Card.TFrame")
        left.pack(side=tk.LEFT, fill=tk.Y)
        top = ttk.Frame(left, style="Card.TFrame")
        top.pack(anchor="w", fill=tk.X)
        ttk.Label(top, text="Show", style="Bold.TLabel").pack(side=tk.LEFT)
        self.show = tk.StringVar(value=self.SHOW[0])
        cb = ttk.Combobox(top, textvariable=self.show, values=self.SHOW, state="readonly", width=12)
        cb.pack(side=tk.LEFT, padx=(px(f, 6), px(f, 10)))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        # John 4 Dec (1.0.0): nights just checked stay listed (with their results) until Refresh, even when Show
        # would hide them ('Not checked' dropped a night the moment its verdict came in)
        self.refresh_button = ttk.Button(top, text="Refresh", command=self.refresh_list)
        self.refresh_button.pack(side=tk.LEFT)
        app.gates.add(self.refresh_button, lambda: "Wait for the running job to finish." if app.jobs.busy else "",
                      "List the nights again by Show (nights checked since the last Refresh stay listed until then) "
                      "and read the library afresh")
        # Add a folder… and Take off the list: on the Show row, or on a line of their own under it when the page is
        # narrow (a 1366x768 laptop), so the list never takes the Result column's room for a long row of buttons
        self._extra = extra = ttk.Frame(left, style="Card.TFrame")
        self.add_button = ttk.Button(extra, text="Add a folder…", command=self.add_folder)
        self.add_button.pack(side=tk.LEFT)
        app.gates.add(self.add_button, lambda: "Wait for the running job to finish." if app.jobs.busy else "",
                      "Check a folder that is not in your library (a tester's night, outside data). Nothing is "
                      "written into it: its results are kept in SHOBS-DATA's own folder.")
        self.remove_button = ttk.Button(extra, text="Take off the list", command=self.remove_folder)
        self.remove_button.pack(side=tk.LEFT, padx=(px(f, 6), 0))
        app.gates.add(self.remove_button, self.remove_why, "Take an added folder off this list (the folder itself is "
                                                           "not touched; you are asked about its saved result)")
        extra.pack(in_=top, side=tk.LEFT, padx=(px(f, 6), 0))
        self._extra_below = False
        # 1.1.0 (SHOBS-DATA issue #2, John 4 Dec): Group by Night / Target, as on the Catalogue; ticking a heading's
        # box ticks every night under it. The choice is remembered (Settings file, qc_group).
        grow = self.group_row = ttk.Frame(left, style="Card.TFrame")
        grow.pack(anchor="w", fill=tk.X, pady=(px(f, 6), 0))
        ttk.Label(grow, text="Group by", style="Bold.TLabel").pack(side=tk.LEFT)
        self.group = tk.StringVar(value=app.prefs.get("qc_group") if app.prefs.get("qc_group") in ("night", "target")
                                  else "night")
        for val, words in (("night", "Night"), ("target", "Target")):
            ttk.Radiobutton(grow, text=words, value=val, variable=self.group, style="Card.TRadiobutton",
                            command=self.group_changed).pack(side=tk.LEFT, padx=(px(f, 6), 0))
        self.groups: dict = {}                # heading iid → [night iids under it]
        tf = ttk.Frame(left, style="Card.TFrame")
        tf.pack(fill=tk.BOTH, expand=True, pady=(px(f, 8), 0))
        self.tree = ttk.Treeview(tf, columns=("tick", "night", "quality"), show="tree headings", selectmode="extended",
                                 height=16, style="Tick.Treeview")     # its Check heading is a control
        self.tree.column("#0", width=px(f, 22), minwidth=px(f, 22), stretch=False)   # issue #2: the open/close arrows
        for c, w, t in (("tick", 62, "Check"), ("night", 300, "Night · target"), ("quality", 150, "Quality")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=px(f, w), anchor="center" if c == "tick" else "w", stretch=c == "night")
        # John 4 Dec (1.0.0): the Check heading is a box that ticks every night shown, or unticks them all
        self.tree.heading("tick", text=f"{TICK_OFF} Check", command=self.tick_all)
        need = style.heading_width(self.tree, f"{TICK_ON} Check")
        self.tree.column("tick", width=max(need, int(self.tree.column("tick", "width"))), minwidth=need)
        sb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        tf.grid_rowconfigure(0, weight=1)
        tf.grid_columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky="nsew")      # check 2 M2: the up-down bar is never squeezed out
        sb.grid(row=0, column=1, sticky="ns")
        self._list_sb = sb
        self.tree.tag_configure("ok", foreground=style.OK)
        self.tree.tag_configure("marginal", foreground=style.WARN_FG)
        self.tree.tag_configure("bad", foreground=style.BAD)
        self.tree.tag_configure("none", foreground=style.HINT)
        self.tree.tag_configure("group", background="#eef3f6", font=style.font(10, "bold"))
        style.HeadingTips(self.tree, {
            "tick": "Ticked nights are checked when you press Run checks. Click a box, or select rows (Ctrl or Shift "
                    "for several) and press Space; Ctrl+A selects them all. Click this heading to tick every night "
                    "shown that is not checked yet; click it again to untick them.",
            "quality": "Worth reducing · Marginal · Not worth reducing. A night keeps its verdict until you press "
                       "Check again."})
        self._press_region = ""
        self.tree.bind("<ButtonPress-1>", lambda e: setattr(
            self, "_press_region", self.tree.identify_region(e.x, e.y)), add="+")
        self.tree.bind("<ButtonRelease-1>", self.on_click, add="+")
        self.tree.bind("<space>", self.on_space)
        for k in ("<Control-a>", "<Control-A>"):
            self.tree.bind(k, lambda _e: (self.tree.selection_set(list(self.items)), "break")[1])
        self.tree.bind("<<TreeviewSelect>>", lambda _e: (self.show_detail(), self.app.refresh_gates()))
        btns = ttk.Frame(left, style="Card.TFrame")
        self.run_button = style.green_button(btns, "Run checks", self.run)
        self.run_button.pack(side=tk.LEFT)
        app.gates.add(self.run_button, self.run_why)
        self.again_button = ttk.Button(btns, text="Check again", command=self.again)
        self.again_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        app.gates.add(self.again_button, self.again_why, "Check the selected nights again (after changing a limit in "
                                                         "Settings, say)")
        self.stop_button = ttk.Button(btns, text="Stop", command=self.stop)
        self.stop_button.pack(side=tk.LEFT, padx=(px(f, 8), 0))
        app.gates.add(self.stop_button, lambda: "" if self.running else "Nothing is being checked.")
        self.hint = ttk.Label(left, text="Frames are only read, never moved or changed. Each night's results go in "
                                         f"one small file in its night folder ({qc.RESULT_NAME}).",
                              style="Hint.TLabel", wraplength=px(f, 480), justify=tk.LEFT)
        # check 2 S-b: the buttons and the hint go at the bottom first, so a short window (1366x768) shrinks the list,
        # never pushes Run checks off the page
        self.hint.pack(side=tk.BOTTOM, anchor="w", pady=(px(f, 8), 0), before=tf)
        btns.pack(side=tk.BOTTOM, anchor="w", pady=(px(f, 10), 0), before=tf)
        # Fable 1.0.0 S2 (small screens): the list kept its full width and squeezed the right side's Result column to
        # a sliver on a 1366x768 screen; when the page is narrow the Night column gives up room, down to the width
        # of the Show/Add/Take-off row, so the list takes at most half the page. A big screen is unchanged.
        self._left, self._top = left, top
        self._left_natural = None                       # measured at the first layout (check 2: no update at build)
        self._top_full = None                           # the Show row's width with and without its two buttons
        self._top_short = None
        body.bind("<Configure>", self._fit_list, add="+")
        # the selected night
        right = self.right = ttk.Frame(body, style="Card.TFrame")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(px(f, 16), 0))
        self.head = tk.StringVar()
        self.head_label = ttk.Label(right, textvariable=self.head, style="Bold.TLabel")
        self.head_label.pack(anchor="w")
        self.summary = tk.StringVar()
        self.summary_label = ttk.Label(right, textvariable=self.summary, style="Card.TLabel", justify=tk.LEFT,
                                       wraplength=px(f, 600))
        self.summary_label.pack(anchor="w", fill=tk.X, pady=(px(f, 4), px(f, 6)))
        style_follow(self.summary_label, right)
        self.canvas = tk.Canvas(right, height=px(f, 300), bg=style.CARD, highlightthickness=0)
        self.canvas.pack(fill=tk.X)
        self.canvas.bind("<Configure>", lambda _e: self.draw())
        cf = ttk.Frame(right, style="Card.TFrame")
        cf.pack(fill=tk.BOTH, expand=True, pady=(px(f, 6), 0))
        self.checks = ttk.Treeview(cf, columns=("check", "result"), show="headings", height=8, selectmode="none")
        self.checks.heading("check", text="Check")
        self.checks.heading("result", text="Result")
        self.checks.column("check", width=px(f, 150), stretch=False)
        self.checks.column("result", width=px(f, 520), stretch=True)
        self.checks.pack(fill=tk.BOTH, expand=True)
        # check 2: ttk's stretch left Result wider than a pane narrowed before its first layout (1366x768), so it is set
        # to fill the table exactly; its cell tip shows any line still cut off
        self.checks.bind("<Configure>", lambda e: self._fit_result(e.width), add="+")
        # (dragging the Check/Result separator refits Result to the table when the mouse is let go)
        self.checks.bind("<ButtonRelease-1>", lambda _e: self.checks.after_idle(
            lambda: self._fit_result(self.checks.winfo_width())), add="+")
        self.cell_tip = Tip(self.checks, self._cell_words)
        self.checks.bind("<Motion>", self._cell_at, add="+")
        self._cell = ""
        self.notes = tk.StringVar()
        nl = ttk.Label(right, textvariable=self.notes, style="Card.TLabel", justify=tk.LEFT, wraplength=px(f, 600))
        nl.pack(anchor="w", fill=tk.X, pady=(px(f, 4), 0))
        style_follow(nl, right)
        self.where_row = ttk.Frame(right, style="Card.TFrame")
        self.where_row.pack(anchor="w", fill=tk.X, pady=(px(f, 4), 0))
        self.result = None
        self.current = None

    # -- the list
    def refresh(self):
        cp = self.app.catalogue_page
        lib = self.app.prefs.get("library") or ""
        if cp.cat is not None and catalogue.norm_path(cp.cat.library) != catalogue.norm_path(lib):
            cp.library_changed()
            self._keep.clear()                        # (check 5 S4: old library paths never come back)
        if (cp.cat is None or cp.stale) and not cp.read_why():
            cp.read()                         # its read_done fills this list too
        self.fill()

    def library_nights(self) -> list:
        cat = self.app.catalogue_page.cat
        if cat is None:
            return []
        return [n for n in cat.nights if n.all_lights and catalogue.is_real_night(n)]

    def outside(self) -> list:
        got = self.app.prefs.get("qc_outside")
        return [p for p in got if isinstance(p, str)] if isinstance(got, list) else []

    def fill(self, load: bool = True):
        sel = [self.items[i]["folder"] for i in self.tree.selection() if i in self.items]
        keys = getattr(self, "group_keys", {})            # R1-11: closed headings stay closed, a heading stays picked
        closed = {keys[g] for g in self.groups if g in keys and not self.tree.item(g, "open")}
        sel_heads = {keys[g] for g in self.tree.selection() if g in keys}
        self.tree.delete(*self.tree.get_children())
        self.items = {}
        rows = []
        for n in self.library_nights():
            rows.append(dict(folder=n.folder, label=f"{n.night_label} · {n.target}"
                             + (f" · {n.source_words()}" if n.lco else ""), lights=n.lights_dirs,
                             target=n.obj or n.target, library=True, when=n.night, target_name=n.target,
                             night_name=n.night_label, scope=f" · {n.source_words()}" if n.lco else ""))   # 26 Dec
        for p in self.outside():                         # its Lights folder (when it has one) is found by the worker
            rows.append(dict(folder=p, label=f"{os.path.basename(p) or p} (not in the library)", lights=[p],
                             target="", library=False, when=None, target_name="", night_name="", scope=""))
        rows.sort(key=lambda r: (r["when"] is None, -(r["when"].toordinal() if r["when"] else 0), r["label"].lower()))
        if load:
            self.load_results(rows)               # fresh answers from disk, away from the window
        show = self.show.get()
        self.ticked &= {r["folder"] for r in rows}        # ticks of nights that left the list go
        self._keep &= {r["folder"] for r in rows}         # check 6 N1: so do kept nights (e.g. a new library)
        self.hidden_ticked = 0
        shown = []
        by_target = self.group.get() == "target"

        def gkey(r):
            return ("added", "") if not r["library"] else \
                ("target", catalogue.alnum(r["target_name"]) or r["target_name"]) if by_target else ("night", r["when"])
        everyone: dict = {}                                # R1-11: a heading counts all its nights, shown or not
        for r in rows:
            everyone.setdefault(gkey(r), []).append(r)
        for r in rows:
            r["result"] = self.read_result(r["folder"], r["library"])
            checked = bool(r["result"]) and not r["result"].get("problem")
            if checked:
                self.ticked.discard(r["folder"])      # a checked night is never left ticked (Check again is for it)
            if ((show == "Not checked" and checked) or (show == "Checked" and not checked)) \
                    and r["folder"] not in self._keep:
                self.hidden_ticked += r["folder"] in self.ticked
                continue
            if r["result"] is self.PENDING:
                words, tag = "Reading…", "none"
            elif checked:
                v = r["result"]["verdict"]
                words, tag = qc.VERDICT_WORDS[v], v
            elif r["result"]:
                words, tag = "Not checked (" + r["result"]["problem"] + ")", "none"
            else:
                words, tag = "Not checked", "none"
            shown.append((r, words, tag))
        self.groups, self.group_keys, self.group_all = {}, {}, {}
        order, members = [], {}
        for r, words, tag in shown:                   # issue #2: under a heading per night, or per target
            key = gkey(r)
            if key not in members:
                order.append(key)
                members[key] = []
            members[key].append((r, words, tag))
        if by_target:                                 # targets A to Z; the added folders last
            order.sort(key=lambda k: (k[0] == "added", str(members[k][0][0]["target_name"]).lower()))
        else:                                         # newest night first (as the list was); the added folders last
            order.sort(key=lambda k: (k[0] == "added", k[1] is None, -(k[1].toordinal() if k[1] else 0)))
        for key in order:
            ms = members[key]
            gid = self.tree.insert("", tk.END, open=key not in closed, values=("", "", ""), tags=("group",))
            self.group_keys[gid] = key
            self.group_all[gid] = everyone.get(key, [])
            kids = []
            for r, words, tag in ms:
                first = (r["night_name"] if by_target else r["target_name"]) + r["scope"] if r["library"] else r["label"]
                iid = self.tree.insert(gid, tk.END, values=(TICK_ON if r["folder"] in self.ticked else TICK_OFF,
                                                            first, words), tags=(tag,))
                self.items[iid] = r
                kids.append(iid)
            self.groups[gid] = kids
            self._head_row(gid)
        keep = [i for i, r in self.items.items() if r["folder"] in sel]
        if not keep:
            keep = [g for g, k in self.group_keys.items() if k in sel_heads]
        if keep:
            self.tree.selection_set(keep)
        # (John 4 Dec: no night is picked for you; the top night's details on their own said nothing)
        self.show_detail()
        self._sync_head()
        self.app.refresh_gates()

    def group_changed(self):
        self.app.prefs["qc_group"] = self.group.get()
        settings.save(self.app.prefs)
        self.fill(load=False)

    def _head_row(self, gid: str):
        """A heading row: its box (ticked when every night under it that can be checked is ticked), its name with the
        count, and how its nights stand (issue #2)."""
        kids = [i for i in self.groups.get(gid, []) if i in self.items]
        if not kids:
            return
        rs = list(getattr(self, "group_all", {}).get(gid) or [self.items[i] for i in kids])   # R1-11: all its nights
        for r in rs:                                      # the shown rows' answers are the newest (a live update)
            fresh = next((self.items[i] for i in kids if self.items[i]["folder"] == r["folder"]), None)
            if fresh is not None:
                r["result"] = fresh["result"]
        r0 = rs[0]
        if not r0["library"]:
            name = "Added folders (not in the library)"
        elif self.group.get() == "target":
            nights = len({r["when"] for r in rs})         # 26 Dec: one night on three telescopes is one night
            name = f"{r0['target_name']} · {ingest.nof(nights, 'night')}" + (
                f", {len(rs)} runs" if len(rs) > nights else "")
        else:
            name = (f"{ingest.night_name(r0['when'])}" if r0["when"] else "Undated") + \
                f" · {ingest.nof(len({catalogue.alnum(r['target_name']) for r in rs}), 'target')}"
        runnable = [i for i in kids if self.runnable(self.items[i])]
        box = TICK_ON if runnable and all(self.items[i]["folder"] in self.ticked for i in runnable) else \
            TICK_OFF if runnable else ""
        done = sum(1 for r in rs if r.get("result") and r["result"] is not self.PENDING
                   and not r["result"].get("problem"))
        reading = any(r.get("result") is self.PENDING for r in rs)     # 1.4.1: never '0 of 16 checked' meanwhile
        try:
            self.tree.item(gid, values=(box, name, "Reading…" if reading else f"{done} of {len(rs)} checked"))
        except tk.TclError:
            pass

    def _show_group(self, gid: str):
        self.current, self.result = None, None
        self.checks.delete(*self.checks.get_children())
        for w in self.where_row.winfo_children():
            w.destroy()
        self.head_label.configure(foreground=style.TEXT)
        rs = list(getattr(self, "group_all", {}).get(gid) or
                  [self.items[i] for i in self.groups.get(gid, []) if i in self.items])   # R2-3: all its nights
        try:
            self.head.set(self.tree.set(gid, "night"))
        except tk.TclError:
            self.head.set("")
        count = {qc.OK: 0, qc.MARGINAL: 0, qc.BAD: 0}
        waiting = reading = 0
        for r in rs:
            res = r["result"]
            if res is self.PENDING:                     # 1.4.1: not read yet is not 'not checked'
                reading += 1
            elif res and not res.get("problem") and res.get("verdict") in count:
                count[res["verdict"]] += 1
            else:
                waiting += 1
        parts = [f"{n} {qc.VERDICT_WORDS[v].lower()}" for v, n in count.items() if n]
        if waiting:
            parts.append(f"{waiting} not checked")
        if reading:
            parts.append(f"{reading} still being read")
        self.summary.set(f"{ingest.nof(len(rs), 'night')}: " + ", ".join(parts) + ". Pick a night for its "
                         "results; tick the heading's box to tick every night under it.")
        self.notes.set("")
        self.draw()

    def group_of(self, iid: str):
        return next((g for g, kids in self.groups.items() if iid in kids), None)

    def toggle_group(self, gid: str):
        """Issue #2: a heading's box ticks every night under it that can be checked, or unticks them all."""
        if self.app.jobs.busy:
            return
        t = [i for i in self.groups.get(gid, []) if i in self.items and self.runnable(self.items[i])]
        if not t:
            self.app.set_status("No night under this heading is waiting to be checked.")
            return
        on = not all(self.items[i]["folder"] in self.ticked for i in t)
        for i in t:
            (self.ticked.add if on else self.ticked.discard)(self.items[i]["folder"])
            self.tree.set(i, "tick", TICK_ON if on else TICK_OFF)
        self._head_row(gid)
        self._sync_head()
        self.app.refresh_gates()

    PENDING = {"problem": "…"}

    def read_result(self, folder: str, library: bool):
        """What the last background read found (no disk access here: a sleeping drive must not freeze the window)."""
        return self._results.get(qc.result_path(folder, library), self.PENDING)

    def load_results(self, rows: list):
        """Read the nights' results files in a job (busy bar), then fill the list again."""
        if self._loading or self.app.jobs.busy:
            return
        self._loading = True
        want = [(r["folder"], r["library"]) for r in rows]

        def work(step, cancel):
            got = {}
            for k, (folder, lib) in enumerate(want):
                if cancel.is_set():
                    break
                if k % 25 == 0:
                    step(f"Reading the quality results: {k + 1} of {len(want)}")
                got[qc.result_path(folder, lib)] = self._read_file(folder, lib)
            return got

        def done(got, exc):
            self._loading = False
            if exc is None and got:
                self._results.update(got)
            self.fill(load=False)
        self.app.jobs.run(work, done, "Reading the quality results")

    def _read_file(self, folder: str, library: bool):
        """qc.read, remembered by the file's time and size (worker side)."""
        p = qc.result_path(folder, library)
        try:
            st = os.stat(p)
            key = (st.st_mtime_ns, st.st_size)
        except OSError:
            self._read_cache.pop(p, None)
            return None
        got = self._read_cache.get(p)
        if got and got[0] == key:
            return got[1]
        res = qc.read(folder, library)
        self._read_cache[p] = (key, res)
        return res

    def on_click(self, e):
        if self.app.jobs.busy or self.tree.identify_region(e.x, e.y) != "cell" or self._press_region != "cell":
            return                                  # (a press on the heading let go over a row is not a row click)
        iid = self.tree.identify_row(e.y)
        if self.tree.identify_column(e.x) == "#1" and not (e.state & 0x0005):
            if iid in self.items:
                self.toggle([iid])
            elif iid in self.groups:
                self.toggle_group(iid)

    def on_space(self, _e=None):
        self.toggle(list(self.tree.selection()))
        return "break"

    def toggle(self, iids: list):
        if len(iids) == 1 and iids[0] in self.groups:
            self.toggle_group(iids[0])
            return
        heads = {i for i in iids if i in self.groups}
        iids = list(dict.fromkeys(k for i in iids for k in (
            [c for c in self.groups[i] if c in self.items and self.runnable(self.items[c])] if i in heads else [i])))
        iids = [i for i in iids if i in self.items]       # R1-11: a heading stands for its nights not checked yet
        if not iids or self.app.jobs.busy:
            return
        # 1.1.0 (reshoot nit): a checked night's box never ticks (the manual's rule; a tick on it only led Run checks
        # into 'checked already'); a ticked night that has since been checked can still be unticked
        can = [i for i in iids if self.runnable(self.items[i]) or self.items[i]["folder"] in self.ticked]
        if not can:                                   # Fable RS-2: the reason from every row, not the first
            rows = [self.items[i] for i in iids]
            one = len(rows) == 1
            if any(r["result"] is self.PENDING for r in rows):
                why = "Still reading the nights' results: wait a moment."
            elif all(self.kept(r) for r in rows):
                why = ("Its results file was written by a newer SHOBS-DATA (or another program), so it is left as "
                       "it is." if one else "Their results files were written by a newer SHOBS-DATA (or another "
                       "program), so they are left as they are.")
            elif not any(self.kept(r) for r in rows):
                why = ("Checked already: select it and press Check again to check it again." if one else
                       "Those nights are checked already: select them and press Check again.")
            else:
                why = ("Those nights are checked already (select them and press Check again), or their results "
                       "files were written by a newer SHOBS-DATA, so they are left as they are.")
            self.app.set_status(why)
            return
        iids = can
        on = self.items[iids[0]]["folder"] not in self.ticked
        for i in iids:
            (self.ticked.add if on else self.ticked.discard)(self.items[i]["folder"])
            self.tree.set(i, "tick", TICK_ON if on else TICK_OFF)
        for g in {self.group_of(i) for i in iids} - {None}:
            self._head_row(g)
        self._sync_head()
        self.app.refresh_gates()

    def refresh_list(self):
        """Refresh: the nights checked since the last Refresh drop back under the Show filter; the library is read
        afresh."""
        if self.app.jobs.busy:
            return
        self._keep.clear()
        cp = self.app.catalogue_page
        if (self.app.prefs.get("library") or "") and not cp.read_why():
            cp.read()                         # its read_done fills this list too (new nights, new results)
        else:
            self.fill(load=True)

    def runnable(self, r: dict) -> bool:
        """A night Run checks can take: not checked yet, its results read, not a file left as it is."""
        return (r["result"] is not self.PENDING and not self.kept(r)
                and not (r["result"] and not r["result"].get("problem")))

    def tick_targets(self) -> list:
        return [i for i, r in self.items.items() if self.runnable(r)]

    def all_shown_ticked(self) -> bool:
        t = self.tick_targets()
        return bool(t) and all(self.items[i]["folder"] in self.ticked for i in t)

    def tick_all(self):
        """The Check heading: every night shown (the Show filter's choice) that is not checked yet gets ticked, or,
        when all are, unticked. Nights the filter hides are left as they are (check 4 S4: checked nights are never
        ticked, which only led Run checks into 'checked already')."""
        if self.app.jobs.busy:
            self.app.set_status("Wait for the running job to finish.")
            return
        t = self.tick_targets()
        if not t:
            if any(r["result"] is self.PENDING for r in self.items.values()):
                self.app.set_status("Still reading the nights' results: wait a moment.")
            else:
                self.app.set_status("No night shown is waiting to be checked." if self.items else
                                    "No nights to tick.")
            return
        on = not self.all_shown_ticked()
        for i in t:
            (self.ticked.add if on else self.ticked.discard)(self.items[i]["folder"])
            self.tree.set(i, "tick", TICK_ON if on else TICK_OFF)
        for g in self.groups:
            self._head_row(g)
        self._sync_head()
        self.app.refresh_gates()

    def _sync_head(self):
        try:
            self.tree.heading("tick", text=f"{TICK_ON if self.all_shown_ticked() else TICK_OFF} Check")
        except tk.TclError:
            pass

    def add_folder(self):
        p = filedialog.askdirectory(parent=self.app, title="Choose a night's folder to check")
        if not p:
            return
        p = os.path.normpath(p)
        lib = self.app.prefs.get("library") or ""
        if lib and catalogue.path_inside(p, lib):     # 1.1.0 (DATA-3): was never true on Windows
            self.app.set_status("That folder is in your library: it is in the list already (read the library again "
                                "if it is new).")
            return
        def work(step, cancel):
            step(f"Looking for light frames in {p}")
            sub = os.path.join(p, "Lights")
            return qc.has_lights(sub if os.path.isdir(sub) else p)

        def done(found, exc):
            if exc is not None or not found:
                self.app.set_status(f"No light frames in {p} or its Lights folder.")
                return
            self._added(p)
        self.app.jobs.run(work, done, "Looking for light frames", clear_status=True)

    def _added(self, p: str):
        out = self.outside()
        if p not in out:
            self.app.prefs["qc_outside"] = out + [p]
            settings.save(self.app.prefs)
        self.ticked.add(p)
        self.show.set(self.SHOW[0])
        self.fill()

    def remove_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        sel = [self.items[i] for i in self.tree.selection() if i in self.items]
        if not sel or any(r["library"] for r in sel):
            return "Select a folder you added (one marked not in the library)."
        return ""

    def remove_folder(self):
        if self.remove_why():
            return
        gone = {self.items[i]["folder"] for i in self.tree.selection() if i in self.items}
        saved = [p for p in gone if os.path.exists(qc.outside_store(p))]
        drop = False
        if saved:
            one = len(gone) == 1
            what = os.path.basename(next(iter(gone))) if one else ingest.nof(len(gone), "folder")
            has = ("Its saved check result" if one else
                   f"The saved check result{'s' if len(saved) > 1 else ''} ({len(saved)} of the {len(gone)})")
            key = ask(self.app, "Take it off the list?" if one else "Take them off the list?",
                      f"Take {what} off the list? {'The folder itself is' if one else 'The folders themselves are'} "
                      f"not touched. {has} (kept in SHOBS-DATA's own folder) can be deleted too, or kept so that "
                      "adding the folder again brings the verdict back.",
                      [("keep", "Take off, keep the result"), ("delete", "Take off and delete the result"),
                       ("cancel", "Cancel")], safe="cancel", green="keep")
            if key == "cancel":
                return
            drop = key == "delete"
        self.app.prefs["qc_outside"] = [p for p in self.outside() if p not in gone]
        settings.save(self.app.prefs)
        for p in saved if drop else []:
            try:
                os.remove(qc.outside_store(p))
            except OSError:
                pass
        self.ticked -= gone
        self._keep -= gone
        self.fill()

    # -- running
    @staticmethod
    def kept(r) -> bool:
        """A results file a newer SHOBS-DATA (or another program) wrote: never written over."""
        return bool(r["result"]) and r["result"].get("problem") in qc.KEEP_PROBLEMS

    def there(self, r):
        """True / False, or None while the drive is still being asked (the Probe asks away from the window, so a
        sleeping drive never freezes it)."""
        got = [self.app.probe.is_dir(d) for d in r["lights"]]
        if any(g is False for g in got):
            return False
        return None if any(g is None for g in got) else True

    def to_run(self, missing: bool = False) -> list:
        """The ticked nights not checked yet whose Lights folder is there (missing=True: those whose folder is not)."""
        rows = [r for r in self.items.values() if r["folder"] in self.ticked and self.runnable(r)]
        return [r for r in rows if (self.there(r) is False) == missing]

    def run_why(self) -> str:
        n = len(self.to_run())
        self.run_button.configure(text=f"Run checks ({ingest.nof(n, 'night')})" if n else "Run checks")
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        if not self.ticked:
            return "Tick the nights to check first."
        if not n:
            shown = [r for r in self.items.values() if r["folder"] in self.ticked]
            if self.to_run(missing=True):
                return "Its Lights folder is not there any more (is the drive connected?)."
            if not shown and self.hidden_ticked:
                return "The ticked nights are hidden: set Show to All nights."
            if shown and any(r["result"] is self.PENDING for r in shown):
                return "Still reading the nights' results: wait a moment."
            if shown and all(self.kept(r) for r in shown):
                return ("Its results file was written by a newer SHOBS-DATA (or another program), so it is left as "
                        "it is.")
            return "The ticked nights are checked already: select them and press Check again."
        return ""

    def again_why(self) -> str:
        if self.app.jobs.busy:
            return "Wait for the running job to finish."
        sel = [self.items[i] for i in self.tree.selection() if i in self.items]
        if not sel:
            return "Select the nights to check again."
        if not any(r["result"] for r in sel):
            return "Not checked yet: tick them and press Run checks."
        if all(self.kept(r) for r in sel):
            return "Its results file was written by a newer SHOBS-DATA (or another program), so it is left as it is."
        can = [self.there(r) for r in sel if r["result"] and not self.kept(r)]
        if not any(c is True for c in can):
            return "Looking for that folder…" if any(c is None for c in can) else \
                "Its Lights folder is not there any more (is the drive connected?)."
        return ""

    def run(self):
        if self.run_why():
            return
        self._missing_left = [r["label"] for r in self.to_run(missing=True)]
        self._start(self.to_run())

    def again(self):
        if self.again_why():
            return
        self._start([self.items[i] for i in self.tree.selection() if i in self.items and self.items[i]["result"]
                     and not self.kept(self.items[i]) and self.there(self.items[i]) is True])

    def stop(self):
        if self.running:
            self.app.jobs.cancel.set()

    def _start(self, rows: list):
        prefs = dict(self.app.prefs)
        self.running = True
        self.stopped = False
        total = len(rows)

        def work(step, cancel):
            done = []
            for k, r in enumerate(rows):
                if cancel.is_set():
                    break
                step(f"Checking {r['label']}: listing its frames")
                folders = r["lights"]
                if not r["library"] and os.path.isdir(os.path.join(r["folder"], "Lights")):
                    folders = [os.path.join(r["folder"], "Lights")]
                try:
                    paths = qc.light_files(folders, by_header=not r["library"], cancel=cancel)
                except qc.Stopped:
                    break
                target = r["target"]
                if not target and paths:
                    try:
                        target = str(fitsinfo.read_header(paths[0]).get("OBJECT") or "")
                    except Exception:
                        target = ""
                head = f"Checking {r['label']}" + (f" ({k + 1} of {len(rows)})" if len(rows) > 1 else "")
                if not all(os.path.isdir(d) for d in r["lights"]):          # the worker may wait on a drive
                    done.append((r, None, "its Lights folder is not there (nothing was saved)"))
                    continue
                try:
                    res = qc.check(paths, target, prefs, step=lambda t: step(f"{head}: {t}"), cancel=cancel,
                                   also=r.get("target_name") or "")
                except qc.Stopped:
                    break
                except qc.NotChecked as exc:
                    done.append((r, None, f"{exc} (nothing was saved)"))
                    continue
                step(f"{head}: saving the results")
                try:
                    qc.write(r["folder"], res, r["library"])
                    done.append((r, res, ""))
                    self.app.jobs.later(lambda r=r, res=res: self._night_checked(r, res))
                except OSError as exc:
                    done.append((r, res, f"the results could not be saved: {exc}"))
            return done, total, cancel.is_set()
        self.app.jobs.run(work, self.done, "Checking", clear_status=True)

    def _fit_result(self, width: int):
        """The checks table's Result column fills the table exactly (its own border measured, at any scaling)."""
        try:
            cols = ("check", "result")
            border = max(0, self.checks.winfo_reqwidth() - sum(int(self.checks.column(c, "width")) for c in cols))
            want = max(px(self.frame, 120), width - int(self.checks.column("check", "width")) - border)
            if int(self.checks.column("result", "width")) != want:
                self.checks.column("result", width=want)
        except (tk.TclError, AttributeError):
            pass

    def _fit_list(self, e):
        """The list pane's width: its natural width on a big page, at most half a narrow one (never narrower than the
        Show/Add/Take-off row). The Night column is set to fill it exactly (check 2 M1: ttk's stretch alone left the
        columns wider than a pane narrowed before its first layout)."""
        try:
            if self._left_natural is None:              # exactly the width it always had, measured once
                if self._top.winfo_reqwidth() <= 1 or self._left.winfo_reqwidth() < self._top.winfo_reqwidth():
                    return                              # (not laid out yet: wait for the next Configure)
                self._left_natural = self._left.winfo_reqwidth()
                self._tree_border = self.tree.winfo_reqwidth() - sum(
                    int(self.tree.column(c, "width")) for c in ("tick", "night", "quality"))
                self._left.configure(width=self._left_natural)
                self._left.pack_propagate(False)
            if self._top_full is None:
                self._top_full = self._top.winfo_reqwidth()                  # Show row with the two buttons on it
                self._top_short = max(1, self._top_full - self._extra.winfo_reqwidth() - px(self.frame, 6))
            half = int(e.width * 0.5)
            below = half < self._top_full
            if below != self._extra_below:
                self._extra_below = below
                self._extra.pack_forget()
                if below:
                    self._extra.pack(in_=self._left, after=self._top, anchor="w", pady=(px(self.frame, 6), 0))
                else:
                    self._extra.pack(in_=self._top, side=tk.LEFT, padx=(px(self.frame, 6), 0))
            w = min(self._left_natural, max(self._top_short if below else self._top_full, half))
            # the Night column fills the pane exactly, wide or narrow (check 5 S6: the Show row with Refresh is wider
            # than the list, and ttk's own stretch fought a fixed width on every resize)
            others = sum(int(self.tree.column(c, "width")) for c in ("tick", "quality"))
            night = max(px(self.frame, 60), w - others - self._list_sb.winfo_reqwidth() - self._tree_border)
            if int(self.tree.column("night", "width")) != night:
                self.tree.column("night", width=night)
            if int(self._left.cget("width")) != w:
                self._left.configure(width=w)
                self.hint.configure(wraplength=min(px(self.frame, 480), w))   # 480 on a big page, as before
        except (tk.TclError, AttributeError):
            pass

    def _night_checked(self, r: dict, res: dict):
        """Shots 1.0.0: a night's verdict shows in the list as soon as it is saved, not only when the whole run ends."""
        self._results[qc.result_path(r["folder"], r["library"])] = res
        self._keep.add(r["folder"])                   # listed until Refresh, even if the run then fails
        for i, row in self.items.items():
            if row["folder"] == r["folder"]:
                row["result"] = res
                try:
                    vals = list(self.tree.item(i, "values"))
                    vals[2] = qc.VERDICT_WORDS[res["verdict"]]
                    self.tree.item(i, values=vals, tags=(res["verdict"],))
                    g = self.group_of(i)
                    if g:
                        self._head_row(g)
                    if i in self.tree.selection() or g in self.tree.selection():   # the right side shows it too
                        self.show_detail()
                except (tk.TclError, IndexError, KeyError):
                    pass
                break

    def done(self, got, exc):
        self.running = False
        if exc is not None:
            self.app.set_status(f"✖ The check stopped: {exc}. Details are in {settings.log_path()}.")
            self.fill()
            return
        got, total, stopped = got or ([], 0, False)
        stopped = stopped and len(got) < total             # Stop pressed as the last night ended: it finished
        bad = [(r, err) for r, _res, err in got if err]
        ok = [(r, res) for r, res, err in got if not err]
        for r, res, err in got:
            settings.log(f"quality check {r['folder']}: " + (f"{res.get('verdict')} — {res.get('summary')}" if res
                                                               else "not checked") + (f" ({err})" if err else ""))
        for r, res in ok:
            self.ticked.discard(r["folder"])
            self._keep.add(r["folder"])                  # listed with its results until Refresh
            self._results[qc.result_path(r["folder"], r["library"])] = res
        words = ", ".join(f"{r['label']}: {qc.VERDICT_WORDS[res['verdict']]}" for r, res in ok[:3])
        words += "…" if len(ok) > 3 else ""
        if bad:
            r, err = bad[0]
            self.app.set_status((f"Stopped after {len(got)} of {ingest.nof(total, 'night')}. " if stopped else "")
                                + f"✖ {ingest.nof(len(bad), 'night')} not checked: {r['label']}: {err}."
                                + (f" Checked {len(ok)}: {words}" if ok else "")
                                + (" Every night not checked is listed in the window that opened." if len(bad) > 1
                                   else ""))
            if len(bad) > 1:                             # Fable review R1-9: every reason shown, never only the log
                show_list(self.app, "Nights not checked", f"{ingest.nof(len(bad), 'night')} could not be checked; "
                          "nothing was saved for them and any earlier result stays as it was:",
                          [f"{r['label']}: {err}" for r, err in bad])
        elif stopped:
            self.app.set_status(f"Stopped after {len(got)} of {ingest.nof(total, 'night')}"
                                + (f": {words}" if ok else ": nothing was saved") + ".")
        elif ok:
            left = getattr(self, "_missing_left", [])
            self.app.set_status(f"Checked {ingest.nof(len(ok), 'night')}. {words}"
                                + (f" Left out (its Lights folder is not there): {', '.join(left[:3])}"
                                   f"{'…' if len(left) > 3 else ''}." if left else ""))
        self._missing_left = []
        self.fill()
        if ok:
            want = ok[-1][0]["folder"]
            for i, r in self.items.items():
                if r["folder"] == want:
                    self.tree.selection_set([i])
                    self.tree.see(i)
                    break

    def empty_words(self) -> str:
        """With no night picked (1.4.1, #10): loading, failed, hidden by Show and empty each say what they are (was one
        hedged line, 'No nights … yet (or the library is still being read)'). Fable 141: an added folder never hides
        a read still running (m1); nights Show hides are not 'no nights' (M2); not read yet says what to do (m2)."""
        cp = self.app.catalogue_page
        if cp.reading and cp.cat is None:
            return "Reading the library…"          # the green busy bar runs on the status strip meanwhile
        if self.items:
            return "Pick a night on the left."
        if cp.reading:
            return "Reading the library…"
        if self.library_nights() or self.outside():
            return f"No nights to show with Show set to {self.show.get()}: change Show to see the others."
        if cp.read_problem:
            return f"The library could not be read: {cp.read_problem.rstrip('.')}. Its nights are not listed."
        if cp.cat is None:
            if not self.app.prefs.get("library"):
                return "Choose your library first (Settings)."
            if self.app.jobs.busy:                 # Fable 141R2-N1: Refresh waits for the running job
                return "The library has not been read yet: press Refresh when the running job ends."
            return "The library has not been read yet: press Refresh."
        return "No nights with lights in the library yet."

    # -- the selected night
    def show_detail(self):
        sel = [self.items[i] for i in self.tree.selection() if i in self.items]
        heads = [g for g in self.tree.selection() if g in self.groups]
        if not sel and heads:                         # issue #2: a heading shows how its nights stand
            self._show_group(heads[0])
            return
        r = sel[0] if sel else None
        self.current = r
        res = r["result"] if r and r["result"] and not r["result"].get("problem") else None
        self.result = res
        self.checks.delete(*self.checks.get_children())
        for w in self.where_row.winfo_children():
            w.destroy()
        self.head_label.configure(foreground=style.TEXT)
        if r is None:
            self.head.set("")
            self.summary.set(self.empty_words())
            self.notes.set("")
            self.draw()
            return
        if r["result"] is self.PENDING:
            self.head.set(r["label"])
            self.summary.set("Reading its results…")
            self.notes.set("")
            self.draw()
            return
        if res is None:
            self.head.set(r["label"])
            if r["result"] and self.kept(r):
                self.summary.set(f"Not checked here: {r['result']['problem']}, so it is left as it is.")
            else:
                self.summary.set("Not checked yet: tick it and press Run checks." +
                                 (f" ({r['result']['problem'][0].upper() + r['result']['problem'][1:]}: it is "
                                  "replaced when the night is checked.)" if r["result"] else ""))
            self.notes.set("")
            self.draw()
            return
        self.head.set(f"{r['label']} · {qc.VERDICT_WORDS[res['verdict']]}")
        self.head_label.configure(foreground={qc.OK: style.OK, qc.MARGINAL: style.WARN_FG,
                                              qc.BAD: style.BAD}[res["verdict"]])
        self.summary.set(res.get("summary", ""))
        for c in res.get("checks", []):
            self.checks.insert("", tk.END, values=tuple(c))
        notes = res.get("notes") or []
        when = res.get("checked", "")
        zone = res.get("local_time")                  # 1.2.0 (nit 3): the times above are the computer's local time
        times = (f"Times are local ({zone})." if zone else "Times are this computer's local time.")
        self.notes.set(("Notes: " + " ".join(notes) + "\n" if notes else "") +
                       f"{times} Checked {when.replace('T', ' ').rstrip('Z')} UTC by {res.get('written_by', '')}.")
        ttk.Label(self.where_row, text="Results file:", style="Hint.TLabel").pack(side=tk.LEFT)
        path = qc.result_path(r["folder"], r["library"])
        Link(self.where_row, self.app, path).pack(side=tk.LEFT, padx=(px(self.frame, 4), 0))
        self.draw()

    def _cell_at(self, e):
        iid = self.checks.identify_row(e.y)
        col = self.checks.identify_column(e.x)
        self._cell = self.checks.set(iid, "result" if col == "#2" else "check") if iid else ""

    def _cell_words(self) -> str:
        return self._cell

    def draw(self):
        """Five strips on one time axis: starlight lost, sky level, star size, field position, target peak; cloud-hit frames shaded,
        gaps gray, the cloud line and the linear limit dashed."""
        c = self.canvas
        c.delete("all")
        res = self.result
        W = max(c.winfo_width(), 300)
        if res is None or not res.get("frames"):
            return
        fr = [f for f in res["frames"] if isinstance(f, dict)]
        times = []
        for f in fr:
            try:
                t = datetime.fromisoformat(str(f["time"]).replace("Z", "+00:00")) if f.get("time") else None
                if t is not None:
                    t.astimezone()                          # a date the computer's clock can't show: not plotted
                times.append(t)
            except (ValueError, OverflowError, OSError, TypeError):
                times.append(None)

        def num(v):
            try:
                v = float(v)
                return v if math.isfinite(v) else None
            except (TypeError, ValueError):
                return None

        def field(v):
            """How far the field is from where its run began."""
            if not isinstance(v, (list, tuple)) or len(v) != 2 or num(v[0]) is None or num(v[1]) is None:
                return None
            return math.hypot(num(v[0]), num(v[1]))
        ok = [t for t in times if t is not None]
        if len(ok) < 2:
            c.create_text(10, 10, anchor="nw", text="Not enough dated frames to plot.", fill=style.HINT)
            return
        t0, t1 = min(ok), max(ok)
        span = max((t1 - t0).total_seconds(), 60.0)
        lab = px(c, 128)
        x0, x1 = lab, W - px(c, 8)
        X = lambda t: x0 + (t - t0).total_seconds() / span * (x1 - x0)
        lim = res.get("limits", {})
        fld = res.get("field") if isinstance(res.get("field"), dict) else {}
        over = [d for d in fld.get("drifts") or [] if isinstance(d, dict) and d.get("over")]
        banded = False
        strips = [
            ("Starlight lost", "mag", [num(f.get("starlight_lost_mag")) for f in fr], 0.0, None,
             num(lim.get("qc_cloud_mag")), style.WARN_FG),
            ("Sky level", "ADU", [num(f.get("sky_adu")) for f in fr], None, None, None, None),
            ("Star size (HFR)", hfr_unit(res), [num(f.get("hfr")) for f in fr], None, None, None, None),
            ("Field position", "px", [field(f.get("field_px")) for f in fr], 0.0, None,      # 1.4.2 (#12)
             num(lim.get("qc_drift_px")), style.WARN_FG),
            ("Target peak", "ADU", [num(f.get("target_peak_adu")) for f in fr], 0.0, None,
             num(res.get("linear_limit_adu")), style.BAD),
        ]
        sh = px(c, 58)
        gapy = px(c, 8)
        y = px(c, 2)
        for name, unit, vals, lo, hi, line, line_col in strips:
            top, bot = y, y + sh
            c.create_rectangle(x0, top, x1, bot, outline=style.LINE, fill=style.CARD)
            if name == "Field position":               # 1.4.2 (#12): shaded where it drifts past the limit; a drift
                for d in over:                         # under it is the line alone (John 26 Dec: "what does it mean?")
                    i, k = d.get("from_index"), d.get("to_index")
                    if isinstance(i, int) and isinstance(k, int) and 0 <= i < k < len(fr) and times[i] and times[k]:
                        c.create_rectangle(X(times[i]), top + 1, X(times[k]), bot - 1, outline="", fill=DRIFT_BG)
                        banded = True
            for i, f in enumerate(fr):                 # cloud-hit frames
                if f.get("cloud") and times[i] is not None:
                    a = X(times[i])
                    c.create_rectangle(a - 1.5, top + 1, a + 1.5, bot - 1, outline="", fill="#f6dfb8")
            for g in res.get("gaps", []):              # gaps
                i = g.get("before_index")
                if not isinstance(i, int) or not 0 < i < len(fr):
                    continue
                if times[i - 1] and times[i]:
                    c.create_rectangle(X(times[i - 1]), top + 1, X(times[i]), bot - 1, outline="",
                                       fill=style.FRAME_BG)
            c.create_text(px(c, 4), top + px(c, 4), anchor="nw", text=name, fill=style.TEXT, font=style.font(9))
            v = [(times[i], x) for i, x in enumerate(vals) if x is not None and times[i] is not None]
            if name == "Starlight lost":                # too few stars to measure: drawn at the top, in orange
                for i, f in enumerate(fr):
                    if f.get("not_measured") == "few stars" and f.get("cloud") and times[i] is not None:
                        a = X(times[i])
                        c.create_line(a, top + 2, a, top + 9, fill=style.WARN_FG, width=2)
            if name == "Sky level" and not res.get("sky_judged", True):
                c.create_text((x0 + x1) / 2, (top + bot) / 2, text="Not judged: these exposures are too short to "
                                                                    "show the sky", fill=style.HINT, font=style.font(9))
                y = bot + gapy
                continue
            if not v:
                c.create_text((x0 + x1) / 2, (top + bot) / 2, text="Not judged", fill=style.HINT, font=style.font(9))
                y = bot + gapy
                continue
            ys = [x for _t, x in v] + ([line] if line else [])
            a, b = (lo if lo is not None else min(ys)), (hi if hi is not None else max(ys))
            if b - a < 1e-9:
                b = a + 1.0
            pad = (b - a) * 0.08
            a2, b2 = (a if lo is not None else a - pad), b + pad
            Y = lambda val: bot - 3 - (val - a2) / (b2 - a2) * (sh - 6)
            if name == "Star size (HFR)":           # 1.2.0 (nits 2, 6): as the table writes it, unit and all
                rng = f"{a:.1f} to {b:.1f}{'″' if unit == '″' else (' ' + unit if unit else '')}"
            else:
                rng = f"{axis_num(a)} to {axis_num(b)} {unit}".strip()
            c.create_text(px(c, 4), bot - px(c, 4), anchor="sw", fill=style.HINT, font=style.font(8), text=rng)
            if line:
                c.create_line(x0, Y(line), x1, Y(line), fill=line_col, dash=(4, 3))
            pts, prev = [], None
            gap_s = (num(lim.get("qc_gap_min")) or 10) * 60
            for t, val in v:
                if prev is not None and (t - prev).total_seconds() > gap_s:
                    if len(pts) >= 4:
                        c.create_line(*pts, fill=style.OK, width=1.5)
                    elif len(pts) == 2:
                        c.create_oval(pts[0] - 1.5, pts[1] - 1.5, pts[0] + 1.5, pts[1] + 1.5, fill=style.OK,
                                      outline="")
                    pts = []
                pts += [X(t), Y(val)]
                prev = t
            if len(pts) >= 4:
                c.create_line(*pts, fill=style.OK, width=1.5)
            elif len(pts) == 2:
                c.create_oval(pts[0] - 1.5, pts[1] - 1.5, pts[0] + 1.5, pts[1] + 1.5, fill=style.OK, outline="")
            y = bot + gapy
        # the time axis in the computer's local time: whole hours, or wider steps on a long span (at most ~12 ticks)
        from datetime import timedelta
        loc0, loc1 = t0.astimezone(), t1.astimezone()
        hours = span / 3600
        stp = next((s_ for s_ in (1, 2, 3, 6, 12, 24, 48, 168, 720, 8760) if hours / s_ <= 12), None)
        if stp is not None:
            h = loc0.replace(minute=0, second=0, microsecond=0)
            if stp >= 24:
                h = h.replace(hour=0)
            else:
                h = h.replace(hour=h.hour - h.hour % stp)
            fmt = "%H:%M" if stp < 24 else "%d %b"
            ticks = 0
            room = px(c, 40)
            while h <= loc1 and ticks < 40:
                if h >= loc0:
                    xx = X(h.astimezone(t0.tzinfo))
                    c.create_line(xx, px(c, 2), xx, y - gapy, fill=style.LINE)
                    if x0 + room < xx < x1 - room:          # not on top of the start and end labels
                        # Fable R1 follow-up: labeled by the clock at that moment (a night across a DST change
                        # reads 00:00, 01:00, 01:00, never a 02:00 the clock never showed)
                        c.create_text(xx, y - gapy + px(c, 2), anchor="n", text=h.astimezone().strftime(fmt),
                                      fill=style.HINT, font=style.font(8))
                h += timedelta(hours=stp)
                ticks += 1
        ends = (lambda t: t.astimezone().strftime("%d %b %H:%M")) if span > 86400 else qc.local_hm
        c.create_text(x0, y - gapy + px(c, 2), anchor="nw", text=ends(t0), fill=style.HINT, font=style.font(8))
        c.create_text(x1, y - gapy + px(c, 2), anchor="ne", text=ends(t1), fill=style.HINT, font=style.font(8))
        ly = y - gapy + px(c, 18)
        items = [("#f6dfb8", "cloud-hit frames"), (style.FRAME_BG, "no frames (a gap)")]
        if banded:
            items.append((DRIFT_BG, "field drifting past the limit"))
        if any(f.get("not_measured") == "few stars" and f.get("cloud") for f in fr):
            items.append((style.WARN_FG, "too few stars to measure"))
        # Fable D120-4: the legend, the zone label and the HFR line wrap to the canvas width (a 1024-wide window
        # leaves it about 390 px), and nothing is drawn on top of anything else
        xx, bottom = x0, ly + 9

        def place(make, width):
            """Put an item of this width at the next spot on the row, or at the start of a new row."""
            nonlocal xx, ly, bottom
            if xx > x0 and xx + width > x1:
                xx, ly = x0, bottom + px(c, 6)
            bb = make(xx, ly)
            xx = bb[2] + 14
            bottom = max(bottom, bb[3])

        def width_of(text):
            t = c.create_text(0, -1000, anchor="w", text=text, font=style.font(8))
            w = c.bbox(t)[2] - c.bbox(t)[0]
            c.delete(t)
            return w
        for col, words in items:
            def legend(x, yy, col=col, words=words):
                r = c.create_rectangle(x, yy, x + 12, yy + 9, fill=col, outline=style.LINE)
                t = c.create_text(x + 16, yy + 4, anchor="w", text=words, fill=style.HINT, font=style.font(8))
                tb, rb = c.bbox(t), c.bbox(r)
                return (rb[0], min(tb[1], rb[1]), tb[2], max(tb[3], rb[3]))
            place(legend, 16 + width_of(words))
        # 1.2.0 (nit 3): the times are the computer's local time; (nit 7): HFR against FLUX's and SHOBS-P's FWHM.
        # Fable D120-13: the ticks above are this computer's clock, so the label is too (and both zones on a night
        # whose clock changed)
        words = f"Times: local ({qc.local_zones(t0, t1)})"
        wz = width_of(words)
        if xx > x0 and xx + wz <= x1:                    # at the right end of the legend's last row
            t = c.create_text(x1, ly + 4, anchor="e", text=words, fill=style.HINT, font=style.font(8))
            bottom = max(bottom, c.bbox(t)[3])
        else:                                            # a row of its own
            ly = bottom + px(c, 6)
            t = c.create_text(x0, ly + 4, anchor="w", text=words, fill=style.HINT, font=style.font(8))
            bottom = c.bbox(t)[3]
        t = c.create_text(x0, bottom + px(c, 6), anchor="nw", fill=style.HINT, font=style.font(8),
                          text=HFR_FWHM_WORDS, width=max(px(c, 100), x1 - x0))
        c.configure(height=c.bbox(t)[3] + px(c, 6))


# ---- 1.3.0: the Sky map ---------------------------------------------------------------------------------------------
WORK_COLORS = {"Exoplanet": "#4fc3f7", "Variables": "#ffb74d", "Discovery": "#ce93d8"}
OTHER_COLOR = "#a5d6a7"
AGE_COLORS = (("Last 30 days", 30, "#fff176"), ("Last 12 months", 365, "#ffb74d"), ("Older", None, "#90a4ae"))
SKY_PERIODS = ("All", "Last 30 days", "Last 90 days", "This year", "Last year")
DOT_PX = 7                      # a field smaller than this (its longer side, in pixels) is shown as its target's dot
SKY_MAX_PX_PER_DEG = 4000.0     # deepest zoom: a 14" RC field is about 1900 px across
SIDE_W = 270


def sky_period(name: str, today: date | None = None) -> tuple:
    """(first, last) night of a Nights choice; None for no limit."""
    from datetime import timedelta
    today = today or date.today()
    if name == "Last 30 days":
        return today - timedelta(days=30), None
    if name == "Last 90 days":
        return today - timedelta(days=90), None
    if name == "This year":
        return date(today.year, 1, 1), None
    if name == "Last year":
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
    return None, None


def sky_fields(nights: list) -> tuple[list, list]:
    """(fields, nights with no position). A field is one target-night's footprint; the same frames filed under two
    names (a copy of a night kept under each of the star's names) are ONE field with both names."""
    fields, seen, none = [], {}, []
    for n in nights:
        fp = n.fp
        if not fp:
            none.append(n)
            continue
        k = (n.first.isoformat() if n.first else catalogue.norm_path(n.lights_dir), round(fp["ra"], 3),
             round(fp["dec"], 3), n.n_lights)
        f = seen.get(k)
        if f is not None:
            f["nights"].append(n)
            if n.target not in f["names"]:
                f["names"].append(n.target)
            continue
        f = {"nights": [n], "names": [n.target], "fp": fp, "ra": fp["ra"], "dec": fp["dec"], "show": True}
        seen[k] = f
        fields.append(f)
    for f in fields:
        f["keys"] = {x.key for x in f["nights"]}
    return fields, none


def group_names(g: dict) -> list:
    """A group's names, one spelling per star (HD219134 and HD 219134 are one star: the spelling used most wins)."""
    from collections import Counter
    by_key: dict = {}
    for it in g["items"]:
        for n in it[3]["nights"]:
            by_key.setdefault(n.key, Counter())[n.target] += 1
    return sorted((c.most_common(1)[0][0] for c in by_key.values()), key=str.lower)


def edge_crossing(across, along, at: float, lo: float, hi: float, skip=None):
    """Where a grid line drawn through points (across, along) crosses across == at: the along value there, found
    between the two points on either side (linear), or None if it never crosses with lo < along < hi. skip marks
    segments that are not drawn (the oval's back seam), which never count. For the Sky map's grid numbers: an RA line
    is found where it crosses the bottom row (across = y, along = x), a Dec line where it crosses the left column
    (across = x, along = y)."""
    a = np.asarray(across, float)
    b = np.asarray(along, float)
    if len(a) < 2:
        return None
    a0, a1, b0, b1 = a[:-1], a[1:], b[:-1], b[1:]
    ok = np.isfinite(a0) & np.isfinite(a1) & np.isfinite(b0) & np.isfinite(b1) & (a0 != a1)
    with np.errstate(invalid="ignore", over="ignore"):
        ok &= (a0 - at) * (a1 - at) <= 0
    if skip is not None:
        ok &= ~np.asarray(skip, bool)
    k = np.nonzero(ok)[0]
    if not len(k):
        return None
    with np.errstate(invalid="ignore", divide="ignore"):
        bb = b0[k] + (b1[k] - b0[k]) * (at - a0[k]) / (a1[k] - a0[k])
    inside = np.nonzero((bb > lo) & (bb < hi))[0]
    return float(bb[inside[0]]) if len(inside) else None


def near_edge(across, along, band: tuple, lo: float, hi: float, nearest_low: bool):
    """For a grid line that ends or turns just short of the label row/column (Fable R2): the along value at its point
    inside the band (band[0] < across < band[1], lo < along < hi) nearest the edge (the lowest across value when
    nearest_low, else the highest), or None. The old rule, kept as the fallback to edge_crossing."""
    a = np.asarray(across, float)
    b = np.asarray(along, float)
    with np.errstate(invalid="ignore"):
        k = np.nonzero((a > band[0]) & (a < band[1]) & (b > lo) & (b < hi))[0]
    if not len(k):
        return None
    i = k[np.argmin(a[k])] if nearest_low else k[np.argmax(a[k])]
    return float(b[i])


def seam_segments(v, x, lon):
    """The segments of a projected line that jump across the oval's back seam (the same test _polyline uses to break
    a line there): a grid number is never placed on one."""
    jump = np.abs(np.diff(lon)) > math.pi * 0.9
    if v.zoom <= 1.6:                                  # only there can a seam crossing look like a long jump
        jump |= np.abs(np.diff(x)) > v.width * 0.6
    return jump


def field_color(f: dict, by: str, today: date | None = None) -> str:
    n = f["nights"][0]
    if by == "Age":
        today = today or date.today()
        d = n.latest
        age = (today - d).days if d else 10 ** 6
        for _name, days, c in AGE_COLORS:
            if days is None or age <= days:
                return c
    return WORK_COLORS.get(n.work, OTHER_COLOR)


def group_words(g: dict) -> dict:
    """What the Selected panel and the hover note say about a group of fields (one target at one place)."""
    fs = g["items"]
    nights = [x for f in fs for x in f[3]["nights"][:1]]
    names = group_names(g)
    days = sorted(d for n in nights for d in (n.night, n.latest) if d)
    frames = sum(n.all_lights for n in nights)
    sizes = sorted({(round(f[3]["fp"]["w"] * 60), round(f[3]["fp"]["h"] * 60)) for f in fs if f[3]["fp"]["w"]})
    scopes = sorted({("MicroObservatory" if n.mobs else n.source_words() if n.lco else (n.camera or n.telescope)).strip() for n in nights} - {""})
    by = {f[3]["fp"]["by"] for f in fs}
    span = ""
    if days:
        a, b = days[0], days[-1]
        span = ingest.night_name(a) if a == b else f"{ingest.night_name(a)} – {ingest.night_name(b)}"
    return {"names": names, "nights": len(fs), "frames": frames, "span": span,
            "field": ", ".join(f"{w}′ × {h}′" for w, h in sizes[:3]) + (" …" if len(sizes) > 3 else ""),
            "scope": ", ".join(scopes[:3]) or "not in the headers",
            "by": "plate solve" if by == {"solve"} else ("mount position (no plate solve)" if by == {"mount"} else
                                                          "plate solve; some by mount position")}


def main_names(g: dict) -> list:
    """A group's names (one spelling per star), the one with the most nights first."""
    from collections import Counter
    count = Counter(n.key for it in g["items"] for n in it[3]["nights"])
    return sorted(group_names(g), key=lambda nm: (-count.get(ingest.norm_name(nm), 0), nm.lower()))


def list_name(g: dict) -> str:
    """A group's name for a list: its first name, and how many more it goes by (the same frames kept under two
    names); the Selected panel and the hover note give them all."""
    names = group_names(g)
    return names[0] + (f" (+{len(names) - 1} name{'s' if len(names) > 2 else ''})" if len(names) > 1 else "")


class SkyPage:
    """Page 4 (1.3.0): where every night in the library pointed, drawn from the frames' own headers on a whole-sky
    oval (RA 0h in the middle, east to the left). A field too small to see at the zoom is shown as its target's dot
    (nights within 1 deg share a dot, bigger for more nights); zoomed in, every night is its true-size rectangle at its
    true angle: solid when placed by a plate solve, dashed when placed by the mount. No warnings: a field is drawn where
    it was."""

    def __init__(self, app: "App", parent):
        self.app = app
        self.fields: list = []
        self.groups: list = []
        self.no_pos: list = []
        self.selected: dict | None = None         # a group
        self.view: skymap.View | None = None
        self._bright = None
        self._lines = None
        self._mw = None
        self._deep = None
        self._deep_state = ""                      # "" / "fetching" / "failed" / "ok"
        self._deep_cancel = threading.Event()
        self._deep_thread = None
        self._closing = False
        self.opener = None                         # tests: what fetches the faint-star file instead of the internet
        self._dirty = False
        self._job = None
        self._drag = None
        self._img = None
        self._fill_job = None
        self.items: dict = {}                      # canvas item -> group index
        self.drawn_px: dict = {}                   # group index -> how it was drawn ('dot' / 'box')
        f = self.frame = ttk.Frame(parent, style="Card.TFrame")
        self._build(f)

    # -- building
    def _build(self, f):
        app = self.app
        row = ttk.Frame(f, style="Card.TFrame")
        row.pack(fill=tk.X)
        ttk.Label(row, text="Find a star", style="Bold.TLabel").pack(side=tk.LEFT)
        self.find = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.find, width=18)
        e.pack(side=tk.LEFT, padx=(px(f, 6), px(f, 12)))
        self.find.trace_add("write", lambda *_a: self.fill_soon())
        ttk.Label(row, text="Work", style="Bold.TLabel").pack(side=tk.LEFT)
        self.work = tk.StringVar(value="All")
        cb = ttk.Combobox(row, textvariable=self.work, state="readonly", width=10,
                          values=("All", *catalogue.WORKS, "Unsorted"))
        cb.pack(side=tk.LEFT, padx=(px(f, 6), px(f, 12)))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        ttk.Label(row, text="Nights", style="Bold.TLabel").pack(side=tk.LEFT)
        self.period = tk.StringVar(value="All")
        cb = ttk.Combobox(row, textvariable=self.period, state="readonly", width=13, values=SKY_PERIODS)
        cb.pack(side=tk.LEFT, padx=(px(f, 6), px(f, 12)))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        row = ttk.Frame(f, style="Card.TFrame")       # the second row: how the map is drawn, and where it looks
        row.pack(fill=tk.X, pady=(px(f, 6), 0))
        ttk.Label(row, text="Color by", style="Bold.TLabel").pack(side=tk.LEFT)
        self.color_by = tk.StringVar(value="Work")
        self.by_buttons = {}
        for name in ("Work", "Age"):
            b = ttk.Button(row, text=name, command=lambda n=name: self.set_color_by(n))
            b.pack(side=tk.LEFT, padx=(px(f, 6) if name == "Work" else 0, 0))
            self.by_buttons[name] = b
        self.show_lines = tk.BooleanVar(value=True)
        self.show_mw = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="Constellation lines", variable=self.show_lines, style="Card.TCheckbutton",
                        command=self.redraw).pack(side=tk.LEFT, padx=(px(f, 14), 0))
        ttk.Checkbutton(row, text="Milky Way", variable=self.show_mw, style="Card.TCheckbutton",
                        command=lambda: self.redraw(background=True)).pack(side=tk.LEFT, padx=(px(f, 8), 0))
        self.plus_b = ttk.Button(row, text="+", width=3, command=lambda: self.zoom_by(2.0))
        self.plus_b.pack(side=tk.RIGHT)
        self.minus_b = ttk.Button(row, text="−", width=3, command=lambda: self.zoom_by(0.5))
        self.minus_b.pack(side=tk.RIGHT, padx=(px(f, 6), px(f, 2)))
        self.fit_b = ttk.Button(row, text="Fit to target", command=self.fit_selected)
        self.fit_b.pack(side=tk.RIGHT, padx=(px(f, 6), 0))
        self.whole_b = ttk.Button(row, text="Whole sky", command=self.whole_sky)
        self.whole_b.pack(side=tk.RIGHT)
        app.gates.add(self.plus_b, lambda: "" if self.view is None or
                      self.view.px_per_deg < SKY_MAX_PX_PER_DEG * 0.999 else "This is the deepest zoom.")
        app.gates.add(self.minus_b, lambda: "The whole sky is showing." if self.is_whole() else "")
        app.gates.add(self.whole_b, lambda: "The whole sky is showing." if self.is_whole() else "")
        app.gates.add(self.fit_b, lambda: "" if self.selected else "Click a target on the map (or in the list) first.")
        self.set_color_by("Work", draw=False)

        body = ttk.Frame(f, style="Card.TFrame")
        body.pack(fill=tk.BOTH, expand=True, pady=(px(f, 8), 0))
        side = self.side = ttk.Frame(body, style="Card.TFrame", width=px(f, SIDE_W))
        side.pack(side=tk.RIGHT, fill=tk.Y, padx=(px(f, 12), 0))
        side.pack_propagate(False)
        left = ttk.Frame(body, style="Card.TFrame")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(left, background=_hex(skymap.OUT_RGB), highlightthickness=1,
                                highlightbackground=style.LINE, cursor="fleur")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        foot = ttk.Frame(left, style="Card.TFrame")
        foot.pack(fill=tk.X, pady=(px(f, 6), 0))
        self.scale_var = tk.StringVar()
        ttk.Label(foot, textvariable=self.scale_var, style="Hint.TLabel").pack(side=tk.LEFT)
        self.nopos_link = ttk.Label(foot, text="", style="Link.TLabel", cursor="hand2")
        self.nopos_link.pack(side=tk.RIGHT)
        self.nopos_link.bind("<Button-1>", lambda _e: self.list_no_position())
        self.nopos_var = tk.StringVar()
        ttk.Label(foot, textvariable=self.nopos_var, style="Hint.TLabel").pack(side=tk.RIGHT)
        self.note_var = tk.StringVar()
        self.note_row = ttk.Frame(left, style="Card.TFrame")
        self.note_row.pack(fill=tk.X)
        ttk.Label(self.note_row, textvariable=self.note_var, style="Hint.TLabel").pack(side=tk.LEFT)
        self.retry_link = ttk.Label(self.note_row, text="", style="Link.TLabel", cursor="hand2")
        self.retry_link.pack(side=tk.LEFT, padx=(px(f, 6), 0))
        self.retry_link.bind("<Button-1>", lambda _e: self.fetch_deep(force=True))
        self._build_side(side)

        c = self.canvas
        c.bind("<Configure>", lambda _e: self.redraw(background=True))
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Double-Button-1>", self.on_double)
        c.bind("<Motion>", self.on_motion)
        c.bind("<Leave>", lambda _e: self.hide_tip())
        c.bind("<MouseWheel>", lambda e: self.wheel(e, 1 if e.delta > 0 else -1))
        c.bind("<Button-4>", lambda e: self.wheel(e, 1))
        c.bind("<Button-5>", lambda e: self.wheel(e, -1))
        for key, fac in (("<plus>", 2.0), ("<equal>", 2.0), ("<KP_Add>", 2.0), ("<minus>", 0.5),
                         ("<KP_Subtract>", 0.5)):
            c.bind(key, lambda _e, k=fac: self.zoom_by(k))

    def _build_side(self, side):
        self.side_title = tk.StringVar(value="In view")
        self.side_sub = tk.StringVar()
        ttk.Label(side, textvariable=self.side_title, style="Section.TLabel", wraplength=px(side, SIDE_W - 10),
                  justify=tk.LEFT).pack(anchor="w")
        ttk.Label(side, textvariable=self.side_sub, style="Hint.TLabel", wraplength=px(side, SIDE_W - 10),
                  justify=tk.LEFT).pack(anchor="w", pady=(0, px(side, 6)))
        # In view: every target in the window
        self.view_box = ttk.Frame(side, style="Card.TFrame")
        tv = self.view_tree = ttk.Treeview(self.view_box, columns=("t", "n"), show="headings", selectmode="browse",
                                           height=10)
        tv.heading("t", text="Target")
        tv.heading("n", text="Nights")
        tv.column("t", width=px(side, 180), stretch=True)
        tv.column("n", width=px(side, 60), anchor="e", stretch=False)
        sb = ttk.Scrollbar(self.view_box, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tv.bind("<<TreeviewSelect>>", lambda _e: self.on_view_pick())
        # Selected: one target's facts, its nights with show tick-boxes, and the way to the Catalog
        self.sel_box = ttk.Frame(side, style="Card.TFrame")
        self.facts = tk.Text(self.sel_box, height=7, wrap="word", relief="flat", background=style.CARD,
                             font=style.font(10), padx=0, pady=0, cursor="arrow")
        self.facts.tag_configure("k", foreground=style.HINT)
        self.facts.pack(fill=tk.X)
        self.facts.configure(state="disabled")
        nb = ttk.Frame(self.sel_box, style="Card.TFrame")
        tv = self.night_tree = ttk.Treeview(nb, columns=("show", "night", "by"), show="headings",
                                            selectmode="browse", height=6)
        tv.heading("show", text="Show")
        tv.heading("night", text="Night")
        tv.heading("by", text="By")
        tv.column("show", width=px(side, 56), anchor="center", stretch=False)
        tv.column("night", width=px(side, 110), stretch=True)
        tv.column("by", width=px(side, 66), stretch=False)
        sb = ttk.Scrollbar(nb, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tv.bind("<ButtonRelease-1>", self.on_night_click)
        tv.bind("<Double-Button-1>", lambda _e: self.open_night())
        tv.bind("<<TreeviewSelect>>", lambda _e: self.app.refresh_gates())
        nb.pack(fill=tk.BOTH, expand=True, pady=(px(side, 6), 0))
        btns = ttk.Frame(self.sel_box, style="Card.TFrame")
        btns.pack(fill=tk.X, pady=(px(side, 6), 0))
        self.open_night_b = ttk.Button(btns, text="Open night", command=self.open_night)
        self.open_night_b.pack(side=tk.LEFT)
        self.open_cat_b = ttk.Button(btns, text="Open in Catalog", command=self.open_in_catalog)
        self.open_cat_b.pack(side=tk.LEFT, padx=(px(side, 6), 0))
        self.app.gates.add(self.open_night_b, lambda: "" if self.picked_field() else "Pick a night in the list.")
        self.app.gates.add(self.open_cat_b, lambda: "" if self.selected else "Click a target first.")
        self.back_b = ttk.Button(self.sel_box, text="Back to the list", command=lambda: self.select(None))
        self.back_b.pack(anchor="w", pady=(px(side, 6), 0))
        # the key
        key = self.key = tk.Canvas(side, height=px(side, 78), background=style.CARD, highlightthickness=0)
        key.pack(side=tk.BOTTOM, fill=tk.X, pady=(px(side, 8), 0))
        self.view_box.pack(fill=tk.BOTH, expand=True)

    # -- data
    def refresh(self):
        cp = self.app.catalogue_page
        lib = self.app.prefs.get("library") or ""
        if cp.cat is not None and catalogue.norm_path(cp.cat.library) != catalogue.norm_path(lib):
            cp.library_changed()
        if cp.stale and not cp.read_why():
            cp.read()                              # the busy bar says 'Reading the library'; fill() follows
        self._dirty = False                        # drawn now (fill draws), whatever changed while out of sight
        self.fill()

    def sky_data(self):
        if self._bright is None:
            try:
                self._bright = skymap.load_bright()
                self._lines = skymap.load_lines()
                self._mw = skymap.load_milky_way()
            except (OSError, ValueError) as exc:
                settings.log(f"sky map: the bundled sky data could not be read: {exc!r}")
                self._bright = (np.zeros(0), np.zeros(0), np.zeros(0))
                self._lines = {"lines": [], "names": []}
                self._mw = None
        return self._bright

    def nights(self) -> list:
        cat = self.app.catalogue_page.cat
        if cat is None:
            return []
        first, last = sky_period(self.period.get())
        out = []
        for n in catalogue.select(cat, self.find.get(), self.work.get()):
            d = n.latest or n.night
            if first and (d is None or d < first):
                continue
            if last and (n.night is None or n.night > last):
                continue
            out.append(n)
        return out

    def fill_soon(self):
        if self._fill_job is not None:
            try:
                self.app.after_cancel(self._fill_job)
            except tk.TclError:
                pass
        if self.app.testing:
            self._fill_job = None
            self.fill()
            return
        self._fill_job = self.app.after(200, self._fill_now)

    def _fill_now(self):
        self._fill_job = None
        self.fill()

    def fill(self):
        keep = set(self.selected["keys"]) if self.selected else None
        hidden = {catalogue.norm_path(n.lights_dir) for f in self.fields if not f["show"] for n in f["nights"]}
        self.fields, self.no_pos = sky_fields(self.nights())
        for f in self.fields:
            if any(catalogue.norm_path(n.lights_dir) in hidden for n in f["nights"]):
                f["show"] = False
        self.groups = skymap.groups([(f["keys"], f["ra"], f["dec"], f) for f in self.fields])
        for i, g in enumerate(self.groups):
            g["index"] = i
        if keep:                                   # the same star, nearest to where it was
            old = self.selected
            near = [g for g in self.groups if g["keys"] & keep]
            self.selected = min(near, key=lambda g: float(skymap.separation(g["ra"], g["dec"], old["ra"],
                                                                             old["dec"]))) if near else None
        else:
            self.selected = None
        n = len(self.no_pos)
        self.nopos_var.set(f"{n} night{'s' if n != 1 else ''} with no position in the headers. " if n else "")
        self.nopos_link.configure(text="List them…" if n else "")
        self.show_side()
        self.redraw(background=True)

    def list_no_position(self):
        if not self.no_pos:
            return
        lines = [f"{n.target}  {n.night_label}  —  {n.rel}" for n in self.no_pos]
        show_list(self.app, "Nights with no position", "These nights' frames say nothing about where the telescope "
                  "pointed (no plate solve and no RA/DEC in the header), so they are not on the map. Every other "
                  "page lists them as usual.", lines)

    # -- the view
    def is_whole(self) -> bool:
        v = self.view
        return v is None or (v.zoom <= 1.0001 and abs(v.dec0) < 1e-6 and abs((v.ra0 + 180) % 360 - 180) < 1e-6)

    def size(self) -> tuple:
        c = self.canvas
        return max(c.winfo_width(), px(c, 200)), max(c.winfo_height(), px(c, 120))

    def set_view(self, ra0: float, dec0: float, scale: float | None):
        w, h = self.size()
        whole = skymap.View(w, h).whole_scale()
        scale = max(whole, min(scale or whole, SKY_MAX_PX_PER_DEG * 180.0 / math.pi))
        if scale <= whole * 1.0001:
            ra0, dec0, scale = 0.0, 0.0, whole        # the whole sky: always RA 0h in the middle, as the key says
        self.view = skymap.View(w, h, ra0, dec0, scale)
        self.redraw(background=True)

    def whole_sky(self):
        self.set_view(0.0, 0.0, None)

    def zoom_by(self, k: float, at: tuple | None = None):
        v = self.view
        if v is None:
            return
        ra0, dec0 = v.ra0, v.dec0
        if at is not None and k > 1:                  # toward the point under the pointer
            ra, dec, inside = v.inverse(np.array([at[0]]), np.array([at[1]]))
            if inside[0]:
                f = 1.0 - 1.0 / k
                a, b = skymap.unit(ra0, dec0), skymap.unit(float(ra[0]), float(dec[0]))
                ra0, dec0 = (float(x) for x in skymap.radec(a * (1 - f) + b * f))
        self.set_view(ra0, dec0, v.scale * k)
        self.app.refresh_gates()

    def wheel(self, e, sign: int):
        self.zoom_by(1.5 if sign > 0 else 1 / 1.5, (e.x, e.y))

    def fit_selected(self):
        g = self.selected
        if g is None:
            return
        pts = [(g["ra"], g["dec"])]
        for it in g["items"]:
            f = it[3]
            pts.extend(tuple(p) for p in (f["fp"]["corners"] or [[f["ra"], f["dec"]]]))
        r = max(float(skymap.separation(g["ra"], g["dec"], a, b)) for a, b in pts)
        w, h = self.size()
        ppd = 0.36 * min(w, h) / max(r, 0.05)
        self.set_view(g["ra"], g["dec"], ppd * 180.0 / math.pi)
        self.app.refresh_gates()

    # -- pointer
    def on_press(self, e):
        self.canvas.focus_set()
        self.hide_tip()
        self._drag = (e.x, e.y, self.view, False)

    def on_double(self, _e=None):
        """Double-click: fit the target the first click selected. The release that follows belongs to the double
        click, so it must not select again in the new view (it found nothing under the pointer and let go)."""
        self._drag = None
        self.fit_selected()

    def on_drag(self, e):
        if not self._drag or self.view is None:
            return
        x0, y0, v0, moved = self._drag
        if not moved and abs(e.x - x0) + abs(e.y - y0) < 4:
            return
        self._drag = (x0, y0, v0, True)
        if v0.zoom <= 1.0001:
            return                                    # the whole sky does not move; zoom in first
        ra, dec, inside = v0.inverse(np.array([v0.cx - (e.x - x0)]), np.array([v0.cy - (e.y - y0)]))
        self.view = skymap.View(v0.width, v0.height, float(ra[0]), float(dec[0]), v0.scale)
        self.redraw(background=True, quick=True)

    def on_release(self, e):
        d, self._drag = self._drag, None
        if d is None:
            return                                    # the release of a double click (or of a press elsewhere)
        if d[3]:
            self.redraw(background=True)
            return
        g = self.group_at(e.x, e.y)
        self.select(g)

    def group_at(self, x, y):
        c = self.canvas
        hit = None
        for item in reversed(c.find_overlapping(x - 3, y - 3, x + 3, y + 3)):
            i = self.items.get(item)
            if i is not None:
                hit = self.groups[i]
                break
        return hit

    def on_motion(self, e):
        if self._drag:
            return
        g = self.group_at(e.x, e.y)
        if g is None:
            self.hide_tip()
            return
        w = group_words(g)
        text = f"{' / '.join(w['names'])}\n{w['nights']} night{'s' if w['nights'] != 1 else ''} · {w['span']}"
        self.show_tip(e.x, e.y, text)

    def show_tip(self, x, y, text):
        c = self.canvas
        c.delete("tip")
        t = c.create_text(x + 14, y + 12, text=text, anchor="nw", fill=style.TEXT, font=style.font(9), tags="tip")
        b = c.bbox(t)
        if b is None:
            return
        w, h = self.size()
        dx = min(0, w - 4 - b[2]) - min(0, b[0] - 4)
        dy = (-(b[3] - b[1]) - 30) if b[3] > h - 4 else 0
        c.move(t, dx, dy)
        b = c.bbox(t)
        r = c.create_rectangle(b[0] - 5, b[1] - 3, b[2] + 5, b[3] + 3, fill="#ffffff", outline=style.LINE,
                               tags="tip")
        c.tag_raise(t, r)

    def hide_tip(self):
        self.canvas.delete("tip")

    # -- choosing a target
    def select(self, g):
        self.selected = g
        self.show_side()
        self.redraw()
        self.app.refresh_gates()

    def on_view_pick(self):
        sel = self.view_tree.selection()
        if sel:
            i = int(sel[0])
            if 0 <= i < len(self.groups):
                self.select(self.groups[i])

    def picked_field(self):
        sel = self.night_tree.selection()
        if not sel or self.selected is None:
            return None
        i = int(sel[0])
        items = self.selected["items"]
        return items[i][3] if 0 <= i < len(items) else None

    def on_night_click(self, e):
        tv = self.night_tree
        if tv.identify_column(e.x) != "#1":
            return
        iid = tv.identify_row(e.y)
        if not iid or self.selected is None:
            return
        f = self.selected["items"][int(iid)][3]
        f["show"] = not f["show"]
        tv.set(iid, "show", "☑" if f["show"] else "☐")
        self.redraw()

    def open_night(self):
        f = self.picked_field()
        if f is None:
            return
        self.app.show_page(PAGES.index("Catalog"))
        self.app.catalogue_page.show_night(f["nights"][0])

    def open_in_catalog(self):
        g = self.selected
        if g is None:
            return
        cp = self.app.catalogue_page
        if cp.night is not None and not cp.keep_or_lose_note():
            return                                    # a note not saved: nothing changed on the Catalog
        names = main_names(g)
        cp.find.set(names[0])
        cp.work.set("All")
        cp.start.set("")
        cp.end.set("")
        cp.results.set(catalogue.RESULTS_CHOICES[0])  # Any: every night of the star shows
        cp.night = None
        self.app.show_page(PAGES.index("Catalog"))
        if len(names) > 1:                            # the same frames kept under another name too
            self.app.set_status(f"Showing {names[0]}; its nights are also filed as {', '.join(names[1:])}.")

    def show_side(self):
        g = self.selected
        if g is None:
            self.sel_box.pack_forget()
            self.view_box.pack(fill=tk.BOTH, expand=True)
            self.side_title.set("In view")
            self.fill_view_list()
        else:
            self.view_box.pack_forget()
            self.sel_box.pack(fill=tk.BOTH, expand=True)
            w = group_words(g)
            self.side_title.set(" / ".join(w["names"]))
            self.side_sub.set(f"{w['nights']} night{'s' if w['nights'] != 1 else ''} at this place")
            t = self.facts
            t.configure(state="normal")
            t.delete("1.0", tk.END)
            for k, v in (("Nights", f"{w['nights']} ({w['span']})"), ("Frames", f"{w['frames']:,}"),
                         ("Field", w["field"] or "size not in the headers"), ("Camera", w["scope"]),
                         ("Placed by", w["by"]), ("Center", f"RA {skymap.ra_words(g['ra'])}  "
                                                            f"Dec {skymap.dec_words(g['dec'])}")):
                t.insert(tk.END, f"{k}  ", "k")
                t.insert(tk.END, f"{v}\n")
            t.configure(state="disabled", height=7)
            tv = self.night_tree
            tv.delete(*tv.get_children())
            order = sorted(range(len(g["items"])), key=lambda i: g["items"][i][3]["nights"][0].night or date.min,
                           reverse=True)
            for i in order:
                f = g["items"][i][3]
                n = f["nights"][0]
                tv.insert("", tk.END, iid=str(i), values=("☑" if f["show"] else "☐", n.night_label,
                                                          "solve" if f["fp"]["by"] == "solve" else "mount"))
        self.app.refresh_gates()

    def in_view(self) -> list:
        """The groups whose center is in the window, most nights first."""
        v = self.view
        shown = []
        for g in self.groups:
            if v is not None and v.zoom > 1.0001:     # zoomed in at all: only what is in the window
                if v.radius() < 180 and float(skymap.separation(g["ra"], g["dec"], v.ra0, v.dec0)) > v.radius():
                    continue
                x, y, _ = v.forward(g["ra"], g["dec"])
                if not (0 <= float(x) <= v.width and 0 <= float(y) <= v.height):
                    continue
            shown.append(g)
        shown.sort(key=lambda g: (-len(g["items"]), list_name(g).lower()))
        return shown

    def fill_view_list(self):
        """The In view list (nothing selected) and the status strip's count (always)."""
        shown = self.in_view()
        nn = sum(len(g["items"]) for g in shown)
        reading = self.reading()
        if self.selected is None:
            tv = self.view_tree
            tv.delete(*tv.get_children())
            for g in shown:
                tv.insert("", tk.END, iid=str(g["index"]), values=(list_name(g), len(g["items"])))
            if reading and not shown:
                words = "Reading the library…"
            elif shown:
                words = f"{len(shown)} target{'s' if len(shown) != 1 else ''}, {nn} night{'s' if nn != 1 else ''}"
            elif self.app.catalogue_page.cat is None:
                words = "The library has not been read."
            else:
                words = "No nights here. Zoom out, or change Find a star, Work or Nights."
            self.side_sub.set(words)
        # the count goes on the status strip only when the strip has nothing else to say: a read's words or its ✖
        # (the library is not there) stay until there is something new
        line = self.app.status_var.get()
        if self.app.page_index == PAGES.index("Sky map") and not reading and \
                self.app.catalogue_page.cat is not None and (not line or line.startswith("Sky map: ")):
            self.app.set_status(f"Sky map: {len(shown)} target{'s' if len(shown) != 1 else ''}, {nn} "
                                f"night{'s' if nn != 1 else ''} in view.")

    def reading(self) -> bool:
        j = self.app.jobs
        return j.busy and j.label == "Reading the library"

    def set_color_by(self, name: str, draw: bool = True):
        self.color_by.set(name)
        for k, b in self.by_buttons.items():
            b.configure(style="SegOn.TButton" if k == name else "TButton")
        if draw:
            self.redraw()

    # -- the faint stars (downloaded once per PC)
    def deep(self):
        if self._deep is not None:
            return self._deep
        p = skymap.deep_path(settings.data_dir())
        skymap.sweep_parts(skymap.deep_dir(settings.data_dir()))   # pieces of a download cut off long ago
        if skymap.deep_ok(p):
            try:
                self._deep = skymap.DeepStars(p)
                self._deep_state = "ok"
                return self._deep
            except (OSError, ValueError) as exc:
                settings.log(f"sky map: the faint-star file could not be read: {exc!r}")
        return None

    def fetch_deep(self, force: bool = False):
        if self._closing or self._deep_state == "fetching" or (self._deep_state == "failed" and not force):
            return
        if not skymap.DEEP_SHA256 or (self.app.testing and self.opener is None):
            return                                    # tests never reach the internet (they give an opener)
        self._deep_state = "fetching"
        self.note_var.set("")
        self.retry_link.configure(text="")
        mb = skymap.DEEP_BYTES / 1e6
        tok = self.app.busy_bar.begin(f"Fetching the faint-star catalog ({mb:.1f} MB, once for this PC)…")
        cancel = self._deep_cancel = threading.Event()

        def step(got):
            self.app.jobs.q.put(("words", tok, f"Fetching the faint-star catalog: {got / 1e6:.1f} of {mb:.1f} MB…"))

        def work():
            try:
                skymap.download_deep(settings.data_dir(), step, cancel, opener=self.opener)
                err = None
            except Exception as exc:                  # noqa: BLE001 - offline, refused, cut short: all say the same
                err = exc
                if not isinstance(exc, InterruptedError):
                    settings.log(f"sky map: the faint-star download failed: {exc!r}")
            self.app.jobs.later(lambda: self._fetched(tok, err))
        self._deep_thread = threading.Thread(target=work, daemon=True)
        self._deep_thread.start()
        self.redraw()                                 # the note now says the stars are on their way

    def _fetched(self, tok, err):
        self.app.busy_bar.end(tok)
        self._deep_thread = None
        if err is None:
            self._deep_state = "" if self.deep() is not None else "failed"   # never fetched again in a loop
        else:                                         # called off (closing): no note, try again next time
            self._deep_state = "" if isinstance(err, InterruptedError) else "failed"
        self.redraw(background=True)

    def stop(self):
        """Closing: call the download off (and never start another) and give it a moment to remove its part-file."""
        self._closing = True
        self._deep_cancel.set()
        t = getattr(self, "_deep_thread", None)
        if t is not None:
            t.join(timeout=3.0)

    # -- drawing
    def on_page(self) -> bool:
        return getattr(self.app, "page_index", None) == PAGES.index("Sky map")

    def redraw(self, background: bool = False, quick: bool = False):
        if not self.on_page():
            self._dirty = True                        # drawn when the page is shown (never while out of sight)
            return
        w, h = self.size()
        if self.view is None:
            self.view = skymap.View(w, h)
        elif (w, h) != (self.view.width, self.view.height):
            v = self.view
            whole = skymap.View(w, h).whole_scale()
            if v.zoom <= 1.0001 or v.scale <= whole * 1.0001:
                self.view = skymap.View(w, h)         # the whole sky, as big as the new window allows
            else:
                self.view = skymap.View(w, h, v.ra0, v.dec0, v.scale)
            background = True
        if self._job is not None:
            try:
                self.app.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        if quick or self.app.testing:
            self._draw(background, quick)
        else:
            self._job = self.app.after_idle(lambda: self._draw(background, False))

    def _draw(self, background: bool, quick: bool):
        self._job = None
        v, c = self.view, self.canvas
        bright = self.sky_data()
        deep = None
        want_deep = skymap.star_limit(v) > 8.0 and v.radius() <= 20.0
        if want_deep:
            deep = self.deep()
            if deep is None and self._deep_state != "fetching":
                self.fetch_deep()
        if want_deep and deep is None and not self._closing:
            if self._deep_state == "fetching":
                self.note_var.set("Fainter stars appear here once the faint-star catalog has arrived.")
                self.retry_link.configure(text="")
            else:
                self.note_var.set("Stars to magnitude 8 shown here: fainter stars come from a one-time download "
                                  "that needs the internet.")
                self.retry_link.configure(text="Fetch it now" if skymap.DEEP_SHA256 else "")
        else:
            self.note_var.set("")
            self.retry_link.configure(text="")
        if background or self._img is None:
            stars = skymap.stars_near(v, bright, deep)
            # a big window (over about 4 megapixels) is drawn at half size and doubled: the same chart, quicker
            step = 3 if quick else (2 if v.width * v.height > 4_000_000 else 1)
            img = skymap.render(v, self._mw if self.show_mw.get() else None, stars, step=step,
                                dot=style.ui_scale(c))     # 1.3.0 reshoot: stars sized for the screen's scaling
            photo = tk.PhotoImage(master=c, data=skymap.ppm(img), format="PPM")
            if step > 1:
                photo = photo.zoom(step)
            self._img = photo
        c.delete("all")
        c.create_image(0, 0, image=self._img, anchor="nw", tags="bg")
        self._grid(v, c)
        if self.show_lines.get():
            self._constellations(v, c)
        self._targets(v, c, quick)
        across = (v.width / v.px_per_deg) if v.zoom > 1.0001 else 360.0
        self.scale_var.set("Whole sky · RA 0h in the middle, east to the left" if v.zoom <= 1.0001 else
                           f"About {_deg_words(across)} across · north up, east to the left")
        self._key()
        if not quick:
            self.fill_view_list()
            self.app.refresh_gates()

    def _polyline(self, v, pts, **kw):
        """A line through sky points, broken where it crosses the oval's back seam, and cut to the window (with a
        margin), so a long line seen up close is never bent or dropped."""
        if len(pts) < 2:
            return
        ra = np.array([p[0] for p in pts], float)
        dec = np.array([p[1] for p in pts], float)
        x, y, lon = v.forward(ra, dec)
        jump = np.abs(np.diff(lon)) > math.pi * 0.9
        near_whole = v.zoom <= 1.6                    # only there can a seam crossing look like a long jump
        m = 40.0
        box = (-m, -m, v.width + m, v.height + m)
        seg: list = []
        for i in range(1, len(x)):
            if jump[i - 1] or (near_whole and abs(x[i] - x[i - 1]) > v.width * 0.6):
                self._flush(seg, **kw)
                seg = []
                continue
            cut = _clip(float(x[i - 1]), float(y[i - 1]), float(x[i]), float(y[i]), box)
            if cut is None:
                self._flush(seg, **kw)
                seg = []
                continue
            x0, y0, x1, y1 = cut
            if not seg or (abs(seg[-2] - x0) > 1e-6 or abs(seg[-1] - y0) > 1e-6):
                self._flush(seg, **kw)
                seg = [x0, y0]
            seg += [x1, y1]
        self._flush(seg, **kw)

    def _flush(self, seg, **kw):
        if len(seg) >= 4:
            self.canvas.create_line(*seg, **kw)

    def _grid(self, v, c):
        col = "#2c4356"
        lab = "#7f98ab"
        lines = skymap.graticule(v)
        for kind, val, pts in lines:
            self._polyline(v, pts, fill=col, width=1, tags="grid")
        f = style.font(8)

        def p(n):                                     # offsets at the screen's scaling, like the 8 pt numbers
            return style.px(c, n)

        if v.zoom <= 1.0001:
            for hh in range(0, 24, 2):
                if hh == 12:
                    continue                          # the seam: both edges of the oval
                x, y, _ = v.forward(hh * 15.0, 0.0)
                c.create_text(float(x), float(y) + p(9), text=f"{hh}h", fill=lab, font=f, tags="grid")
            for d in (-60, -30, 30, 60):
                x, y, _ = v.forward(180.0 - 1e-6, d)
                c.create_text(float(x) - p(4), float(y), text=f"{d:+d}°", fill=lab, font=f, anchor="e", tags="grid")
            return
        # zoomed: numbers along the bottom (RA) and the left edge (Dec), where their lines meet the edges; seconds of
        # RA once the lines are closer than a minute
        # 1.3.0 reshoot: where a line CROSSES the label row (bottom) or column (left), found between its points, so a
        # line whose points step over the row (tens of pixels apart when zoomed in) still gets its number; never on a
        # segment across the oval's back seam (Fable: a false Dec number at the left edge at 1.2x-3x)
        secs = any(abs(val * 4 - round(val * 4)) > 1e-6 for kind, val, _p in lines if kind == "ra")
        for kind, val, pts in lines:
            ra = np.array([p_[0] for p_ in pts], float)
            dec = np.array([p_[1] for p_ in pts], float)
            x, y, lon = v.forward(ra, dec)
            seam = seam_segments(v, x, lon)
            if kind == "ra":
                at = edge_crossing(y, x, v.height - p(14), p(20), v.width - p(20), skip=seam)
                if at is None:                        # bottoms out just above the row
                    at = near_edge(y, x, (v.height - p(22), v.height - p(6)), p(20), v.width - p(20), False)
                if at is not None:
                    c.create_text(at, v.height - p(10), text=skymap.ra_words(val, secs), fill=lab, font=f,
                                  tags="grid")
            else:
                at = edge_crossing(x, y, p(12), p(14), v.height - p(24), skip=seam)
                if at is None:                        # ends just short of the left column
                    at = near_edge(x, y, (p(6), p(60)), p(14), v.height - p(24), True)
                if at is not None:
                    c.create_text(p(8), at - p(7), text=skymap.dec_words(val), fill=lab, font=f, anchor="w",
                                  tags="grid")

    def _constellations(self, v, c):
        data = self._lines or {}
        for seg in data.get("lines", []):
            self._polyline(v, seg, fill="#4d6a80", width=1, tags="con")
        if v.zoom >= 2.5:
            names = data.get("names", [])
            if names:
                ra = np.array([n[1] for n in names], float)
                dec = np.array([n[2] for n in names], float)
                x, y, _ = v.forward(ra, dec)
                for (name, _r, _d), xx, yy in zip(names, x, y):
                    if 0 <= xx <= v.width and 0 <= yy <= v.height:
                        c.create_text(float(xx), float(yy), text=name.upper(), fill="#6f8ba0", font=style.font(8),
                                      tags="con")

    def _targets(self, v, c, quick: bool):
        self.items = {}
        by = self.color_by.get()
        ppd = v.px_per_deg
        today = date.today()
        labels = []
        for g in self.groups:
            shown = [it[3] for it in g["items"] if it[3]["show"]]
            if not shown:
                continue
            col = field_color(shown[0], by, today)
            sized = [f for f in shown if f["fp"]["corners"]]
            big = max((max(f["fp"]["w"], f["fp"]["h"]) for f in sized), default=0.0) * ppd
            sel = g is self.selected
            gx, gy, _ = v.forward(g["ra"], g["dec"])
            gx, gy = float(gx), float(gy)
            drawn = []
            if big >= DOT_PX:
                for f in shown:
                    cs = f["fp"]["corners"]
                    if not cs:                        # a night with no size in its header: a small mark
                        fx, fy, _ = v.forward(f["ra"], f["dec"])
                        fx, fy = float(fx), float(fy)
                        if 0 <= fx <= v.width and 0 <= fy <= v.height:
                            it = c.create_rectangle(fx - 3, fy - 3, fx + 3, fy + 3, outline=col, width=1.5,
                                                    dash=(2, 2), tags=("fp",))
                            self.items[it] = g["index"]
                            drawn.append((fx + 4, fy))
                        continue
                    x, y, lon = v.forward([p[0] for p in cs], [p[1] for p in cs])
                    if np.ptp(lon) > math.pi:
                        continue                      # split by the oval's seam: shown as the dot below
                    if max(x) < -10 or min(x) > v.width + 10 or max(y) < -10 or min(y) > v.height + 10:
                        continue
                    pts = [float(q) for xy in zip(x, y) for q in xy]
                    dash = (4, 3) if f["fp"]["by"] == "mount" else ()
                    # outlines only (Tk has no see-through fill): nights stacked on one field read as one thick edge
                    it = c.create_polygon(*pts, fill="", outline=col, width=2.2 if sel else 1.3, dash=dash,
                                          tags=("fp",))
                    self.items[it] = g["index"]
                    drawn.append((float(max(x)), float(min(y)) + 6))
            if drawn:
                labels.append((g, max(a for a, _ in drawn) + 4, min(b for _, b in drawn), sel))
                continue
            # too small to see (or split by the seam): the target's dot
            if not (-20 <= gx <= v.width + 20 and -20 <= gy <= v.height + 20):
                continue
            r = min(12.0, 3.0 + 1.6 * math.sqrt(len(shown)))
            if sel:
                c.create_oval(gx - r - 4, gy - r - 4, gx + r + 4, gy + r + 4, outline="#ffffff", width=2, tags="sel")
            it = c.create_oval(gx - r, gy - r, gx + r, gy + r, fill=col, outline=_dark(col), width=1, tags=("fp",))
            self.items[it] = g["index"]
            labels.append((g, gx + r + 4, gy, sel))
        # names beside the targets: always the selected one; every one when they are few enough to read
        few = len(labels) <= 24
        for g, x, y, sel in labels:
            if not (sel or few):
                continue
            n = len([it for it in g["items"] if it[3]["show"]])
            text = list_name(g) + (f" · {n}" if n > 1 else "")
            if 0 <= x <= v.width and 0 <= y <= v.height:
                c.create_text(x, y, text=text, anchor="w", fill="#ffffff" if sel else "#dfe8ee",
                              font=style.font(9, "bold") if sel else style.font(8), tags="label")

    def _key(self):
        k = self.key
        k.delete("all")
        f = style.font(9)
        y = 8
        if self.color_by.get() == "Age":
            entries = [(c, n) for n, _d, c in AGE_COLORS]
        else:
            entries = [(c, n) for n, c in WORK_COLORS.items()] + [(OTHER_COLOR, "Other")]
        x = 2
        for col, name in entries:
            k.create_oval(x, y - 5, x + 10, y + 5, fill=col, outline=_dark(col))
            t = k.create_text(x + 14, y, text=name, anchor="w", font=f, fill=style.TEXT)
            x = k.bbox(t)[2] + 10
            if x > px(k, SIDE_W - 70):
                x, y = 2, y + 18
        y += 22
        k.create_rectangle(2, y - 6, 18, y + 6, outline="#c27c0e", fill="#ffe0b2", width=1.5)
        k.create_text(24, y, text="Placed by plate solve", anchor="w", font=f, fill=style.TEXT)
        y += 18
        k.create_rectangle(2, y - 6, 18, y + 6, outline="#c27c0e", fill="#ffe0b2", width=1.5, dash=(3, 2))
        k.create_text(24, y, text="No solve: mount position", anchor="w", font=f, fill=style.TEXT)
        if any(not it[3]["fp"]["corners"] for g in self.groups for it in g["items"]):
            y += 18                                   # only when such a night is on the map
            k.create_rectangle(7, y - 3, 13, y + 3, outline="#c27c0e", width=1.5, dash=(2, 2))
            k.create_text(24, y, text="No size in the header", anchor="w", font=f, fill=style.TEXT)
        k.configure(height=y + 10)


def _clip(x0, y0, x1, y1, box):
    """A line segment cut to a box (Liang-Barsky): (x0, y0, x1, y1), or None when it misses the box."""
    xmin, ymin, xmax, ymax = box
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            if t > t1:
                return None
            t0 = max(t0, t)
        else:
            if t < t0:
                return None
            t1 = min(t1, t)
    return x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def _dark(col: str) -> str:
    return style.mix(col, "#000000", 0.35)


def _deg_words(d: float) -> str:
    if d >= 10:
        return f"{d:.0f}°"
    if d >= 1:
        return f"{d:.1f}°"
    return f"{d * 60:.0f}′"


# ---- the window -----------------------------------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self, testing: bool = False):
        style.enable_windows_dpi()
        set_app_id()
        super().__init__(className="SHOBS-DATA")
        self.testing = testing
        self.answers: list | None = None      # tests: answers to the next questions
        self.asked: list = []
        self.shown: list = []                 # tests: what a link would have shown
        self.title(settings.APP_TITLE)
        self.configure(bg=style.FRAME_BG)
        self._set_window_icon()
        style.setup(self)
        self.prefs = settings.load()
        ingest.SITE["utc_offset"] = self.prefs.get("site_utc_offset")   # 1.1.0 (DATA-10a)
        ingest.SITE["night_style"] = self.prefs.get("night_style") or "start"   # 1.1.0 (DATA-11)
        self.probe = Probe(sync=testing)
        self.gates = Gates()
        self.jobs = Jobs(self)
        self._build()
        self._place_window()
        self.refresh_steps()
        self.show_page(SETTINGS_PAGE if not self.prefs.get("library") else 0)
        self.set_status("First run: choose a library folder to start." if not self.prefs.get("library") else
                        f"Library: {self.prefs['library']}")
        settings.log(f"opened {settings.WRITTEN_BY}")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._gate_tick()
        if not testing:
            self.after(3000, self.check_for_update)   # 1.0.0: never slows the start

    def close(self):
        """Closing while copying or deleting: ask, then stop after the current file and close. While a question is
        open the question is answered first."""
        if getattr(self, "_asking", False):
            return
        if not self.catalogue_page.keep_or_lose_note():
            return
        if (not self.jobs.busy or self.jobs.label == "Reading the library") and not self.jobs.deleting:
            self.jobs.cancel.set()                    # a library read just stops: nothing is written
            self.sky_page.stop()                      # 1.3.0: a faint-star download stops (its part-file removed)
            self.destroy()
            return
        key = ask(self, "Stop and close?", "SHOBS-DATA is still working. Close now and it stops after the current "
                  "file: nothing half-copied is left, and an old dark or bias set is replaced only when its new set "
                  "is complete.", [("keep", "Keep going"), ("stop", "Stop and close")], safe="keep")
        if key != "stop":
            return
        self.jobs.cancel.set()
        self.jobs.bg_cancel.set()                     # 1.2.0 (#5): the background delete stops too
        self.sky_page.stop()                          # 1.3.0: and a faint-star download
        self.set_status("Stopping after the current file, then closing…")

        def wait():
            if self.jobs.busy or self.jobs.deleting:
                self.after(200, wait)
            else:
                self.destroy()
        wait()

    def _gate_tick(self):
        """Typing in a box changes what a button can do: the gates are looked at twice a second."""
        self.refresh_gates()
        try:
            self.after(500, self._gate_tick)
        except tk.TclError:
            pass

    def _set_window_icon(self):
        ico = os.path.join(APP_DIR, "shobs_data.ico")
        png = os.path.join(APP_DIR, "shobs_data.png")
        try:
            if sys.platform == "win32" and os.path.exists(ico):
                self.iconbitmap(default=ico)
            elif os.path.exists(png):
                self._icon_image = tk.PhotoImage(master=self, file=png)
                self.iconphoto(True, self._icon_image)
        except Exception:
            pass

    def report_callback_exception(self, exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        settings.log("Error in the window; traceback follows.\n" + text)
        try:
            self.set_status(f"✖ Something went wrong: {val}. Details are in {settings.log_path()}.")
        except Exception:
            pass
        if self.testing:
            raise val

    def destroy(self):
        try:
            for aid in self.tk.splitlist(self.tk.call("after", "info")):
                try:
                    self.tk.call("after", "cancel", aid)
                except tk.TclError:
                    pass
        except tk.TclError:
            pass
        super().destroy()

    def set_status(self, text: str):
        try:
            self.status_var.set(text or "")
        except tk.TclError:
            return
        kind = style.kind_of(text or "")
        self.status_label.configure(style={"bad": "StatusBad.TLabel", "warn": "StatusWarn.TLabel"}.get(
            kind, "Status.TLabel"))

    def refresh_gates(self):
        if getattr(self, "gates", None) is not None:
            self.gates.refresh()
            self.refresh_steps()

    def refresh_steps(self):
        pass                                     # the page buttons are gates (step_why), refreshed with the others

    def step_why(self, i: int) -> str:
        """The pages are greyed until there is a library, and while a job runs."""
        if i != SETTINGS_PAGE and not self.prefs.get("library"):
            return "Choose your library first (Settings)."
        if self.jobs.busy and i not in (getattr(self, "page_index", None), self.jobs.page) and \
                self.jobs.label != "Reading the library":
            # 1.2.0 (Fable D120-15): the Ingest page (its Cancel) stays in reach while the originals are deleted
            if not (i == PAGES.index("Ingest") and self.jobs.deleting):
                return "Wait for the running job to finish."
        return ""

    def _build(self):
        self.status_var = tk.StringVar(value="")
        status = ttk.Frame(self, style="Status.TFrame")
        status.pack(side=tk.BOTTOM, fill=tk.X)
        row = ttk.Frame(status, style="Status.TFrame")
        row.pack(fill=tk.X, padx=px(self, 12), pady=px(self, 5))
        self.busy_bar = style.BusyBar(row, label_style="Status.TLabel", frame_style="Status.TFrame",
                                      bar_style="Status.Horizontal.TProgressbar")
        self.busy_bar.pack(side=tk.LEFT)
        # 1.0.0: a newer release (shobs_update.py, shared with the other SHOBS apps): its own note at the right
        self.update_var = tk.StringVar(value="")
        self.update_url = ""
        self.update_note: dict = {}
        self.update_label = ttk.Label(row, textvariable=self.update_var, style="StatusLink.TLabel", cursor="hand2")
        self.update_label.pack(side=tk.RIGHT, anchor="e", padx=(px(self, 10), 0))
        self.update_label.bind("<Button-1>", lambda _e: self.open_update())
        self.status_label = ttk.Label(row, textvariable=self.status_var, style="Status.TLabel", anchor="w",
                                      justify=tk.LEFT)
        self.status_label.pack(side=tk.LEFT, anchor="w", fill=tk.X, expand=True)
        # shots 1.0.0: a long line (a target's series line) ran off the window: wrap it to the bar's width instead
        self.status_label.bind("<Configure>", lambda e: self.status_label.configure(
            wraplength=max(px(self, 200), e.width - px(self, 4))), add="+")

        outer = ttk.Frame(self)
        outer.pack(fill=tk.BOTH, expand=True)
        side = ttk.Frame(outer, style="Side.TFrame")
        side.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Label(side, text="Shiloh Hill\nObservatory\nData", style="SideTitle.TLabel",
                  justify=tk.LEFT).pack(anchor="w", padx=px(self, 16), pady=(px(self, 18), px(self, 2)))
        ttk.Label(side, text="(SHOBS-DATA)", style="SideHint.TLabel").pack(anchor="w", padx=px(self, 16))
        ttk.Label(side, text="Brings each night's\nframes into your\nlibrary, every copy\nproven", style="SideHint.TLabel",
                  justify=tk.LEFT).pack(anchor="w", padx=px(self, 16), pady=(px(self, 8), px(self, 12)))
        ttk.Label(side, text="PAGES", style="SideHead.TLabel").pack(anchor="w", padx=px(self, 16))
        self.step_buttons = []
        for i, name in enumerate(PAGES):
            b = ttk.Button(side, text=f"{i + 1}   {name}", style="Step.TButton", command=lambda n=i: self.show_page(n))
            b.pack(fill=tk.X, padx=px(self, 10), pady=px(self, 2))
            self.step_buttons.append(b)
            self.gates.add(b, lambda n=i: self.step_why(n))
        self.library_var = tk.StringVar()
        ttk.Label(side, text=f"Version {settings.APP_VERSION}", style="SideHint.TLabel").pack(
            side=tk.BOTTOM, anchor="w", padx=px(self, 16), pady=px(self, 10))
        self.credits_button = ttk.Button(side, text="Credits and sources", style="Step.TButton",
                                         command=self.show_credits)   # 1.0.0: like SHOBS-P's and FLUX's
        self.credits_button.pack(side=tk.BOTTOM, fill=tk.X, padx=px(self, 10), pady=(0, px(self, 4)))
        # check 2 (found by its test): a long library path widened the whole sidebar and squeezed every page; the line
        # now wraps at the sidebar's width
        self._library_label = ttk.Label(side, textvariable=self.library_var, style="SideHint.TLabel",
                                        justify=tk.LEFT)
        self._library_label.pack(side=tk.BOTTOM, anchor="w", padx=px(self, 16))

        right = ttk.Frame(outer)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        card = ttk.Frame(right, style="Card.TFrame", padding=(px(self, 16), px(self, 12)))
        card.pack(fill=tk.BOTH, expand=True, padx=px(self, 12), pady=px(self, 12))
        self.title_var = tk.StringVar()
        self.subtitle_var = tk.StringVar()
        ttk.Label(card, textvariable=self.title_var, style="Title.TLabel").pack(anchor="w")
        sub = ttk.Label(card, textvariable=self.subtitle_var, style="Hint.TLabel", justify=tk.LEFT)
        sub.pack(anchor="w", fill=tk.X, pady=(0, px(self, 10)))
        style_follow(sub, card)
        holder = ttk.Frame(card, style="Card.TFrame")
        holder.pack(fill=tk.BOTH, expand=True)
        self.ingest_page = IngestPage(self, holder)
        self.quality_page = QualityPage(self, holder)
        self.catalogue_page = CataloguePage(self, holder)
        self.sky_page = SkyPage(self, holder)
        self.settings_page = SettingsPage(self, holder)
        self.pages = [self.ingest_page, self.quality_page, self.catalogue_page, self.sky_page, self.settings_page]
        self.history_win = None
        self.log_page = None                   # the Ingest history window's list, while it is open
        for p in self.pages:
            p.frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.credits_page = CreditsPage(self, holder)
        self.credits_page.frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.page_index = None

    def show_history(self):
        """Ingest history…: every ingest in its own window (one at a time; a second click brings it forward)."""
        if self.history_win is not None:
            try:
                self.history_win.deiconify()
                self.history_win.lift()
                self.log_page.refresh()
                return
            except tk.TclError:
                self.history_win = self.log_page = None
        w = self.history_win = tk.Toplevel(self)
        w.title("Ingest history")
        w.transient(self)
        w.configure(background=style.CARD)
        body = ttk.Frame(w, style="Card.TFrame", padding=px(self, 16))
        body.pack(fill=tk.BOTH, expand=True)
        hint = ttk.Label(body, text="Every ingest, newest first: when, from where, how many files, and anything that "
                                    "did not verify. Each night folder also keeps its own ingest_log.txt.",
                         style="Hint.TLabel", justify=tk.LEFT)
        hint.pack(anchor="w", fill=tk.X, pady=(0, px(self, 8)))
        style_follow(hint, body)
        self.log_page = LogPage(self, body)
        ttk.Button(body, text="Close", command=self.close_history).pack(side=tk.BOTTOM, anchor="e",
                                                                         pady=(px(self, 8), 0),
                                                                         before=self.log_page.frame)
        w.protocol("WM_DELETE_WINDOW", self.close_history)
        w.bind("<Escape>", lambda _e: self.close_history())
        try:                                       # beside the main window, always on the screen
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            ww, wh = min(px(self, 1000), sw - 40), min(px(self, 620), sh - 80)
            x = min(max(0, self.winfo_rootx() + px(self, 60)), max(0, sw - ww - 10))
            y = min(max(0, self.winfo_rooty() + px(self, 60)), max(0, sh - wh - 60))
            w.geometry(f"{ww}x{wh}+{x}+{y}")
        except tk.TclError:
            pass
        self.log_page.refresh()

    def close_history(self):
        w, self.history_win, self.log_page = self.history_win, None, None
        if w is not None:
            try:
                w.destroy()
            except tk.TclError:
                pass

    def refresh_history(self):
        if self.log_page is not None:
            try:
                self.log_page.refresh()
            except tk.TclError:
                self.history_win = self.log_page = None

    def _place_window(self):
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            # 3/4 of a big screen; on a small one (1366x768) as much as fits beside the taskbar, so every page's
            # buttons are on screen without scrolling
            w = max(int(sw * 0.75), min(sw - 40, px(self, 1120)))
            h = max(int(sh * 0.78), min(sh - 80, px(self, 700)))
            self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
            # check 2 S-d: 1024 wide at least, so the Quality check's Result column is never a sliver
            self.minsize(min(w, px(self, 1024)), min(h, px(self, 560)))
        except tk.TclError:
            pass

    def show_page(self, i: int, keep_status: bool = False):
        """keep_status: the caller has just set a line for the new page (first Save: 'Library: …')."""
        if not keep_status and i != self.page_index:
            # Fable 1.0.0 S1: a plain line from another page (the Catalogue's '… in a series: …') never follows you
            try:
                if style.kind_of(self.status_var.get()) == "ok":
                    self.set_status("")
            except (AttributeError, tk.TclError):
                pass
        self.page_index = i
        page = self.pages[i]
        page.frame.tkraise()
        welcome = i == SETTINGS_PAGE and not self.prefs.get("library")
        self.title_var.set("Welcome" if welcome else PAGES[i])
        # the Welcome page shows no Flats box, so its line leaves the flats out
        self.subtitle_var.set(WELCOME_SUBTITLE if welcome else SUBTITLES[PAGES[i]])
        for k, b in enumerate(self.step_buttons):
            b.configure(style="StepOn.TButton" if k == i else "Step.TButton")
        self.credits_button.configure(style="Step.TButton")
        self.show_library()
        page.refresh()
        self.refresh_gates()


    def show_library(self):
        """The sidebar's Library line: the library in use (shots session 1.0.0: it kept the old one after Save)."""
        lib = self.prefs.get("library") or ""
        self.library_var.set(f"Library\n{lib}" if lib else "")
        try:    # wrap at the width the rest of the sidebar sets (its title, page buttons), never wider
            side = self._library_label.master             # (labels and buttons know their size at once)
            def pads(w):
                p = w.pack_info().get("padx", 0)
                p = p if isinstance(p, (tuple, list)) else str(p).split()
                p = list(p) if len(p) > 1 else [p[0], p[0]]
                return int(p[0]) + int(p[1])
            room = max(w.winfo_reqwidth() + pads(w)
                       for w in side.winfo_children() if w is not self._library_label and w.winfo_manager() == "pack")
            # (less the label's own few pixels of padding round its text)
            self._library_label.configure(wraplength=max(px(self, 80), room - 2 * px(self, 16) - px(self, 6)))
        except (tk.TclError, AttributeError, ValueError):
            pass

    # ---- 1.0.0: Credits and sources, and the new-version note (as SHOBS-P and SHOBS-FLUX) ---------------------------
    def show_credits(self):
        try:                                            # check 2: a plain line from a page does not follow you here
            if style.kind_of(self.status_var.get()) == "ok":
                self.set_status("")
        except (AttributeError, tk.TclError):
            pass
        self.credits_page.frame.tkraise()
        self.title_var.set(CreditsPage.title)
        self.subtitle_var.set(CreditsPage.subtitle)
        for b in self.step_buttons:
            b.configure(style="Step.TButton")
        # shots 1.0.0: lit like a page but not bold, so the sidebar keeps its width (bold widened it and every
        # page jumped sideways)
        self.credits_button.configure(style="StepOnPlain.TButton")

    def check_for_update(self):
        """Ask, in the background, whether a newer release is out (once a day at most; never downloads anything)."""
        import shobs_update
        shobs_update.start(self, settings.APP_NAME, settings.REPO, settings.APP_VERSION, self.prefs, settings.save,
                           self.show_update)

    def show_update(self, note: dict):
        if not self.prefs.get("check_updates", True):
            return                                     # unticked while the check ran
        self.update_note = dict(note or {})
        self.update_url = self.update_note.get("url") or ""
        self._fit_update_note()
        settings.log(f"new version: {self.update_note.get('tag')} ({self.update_url})")

    UPDATE_STATUS_ROOM = 640       # px kept for the status message beside the note (as FLUX and SCHED)

    def _fit_update_note(self, _e=None):
        """The note with its first highlight when the strip has room for it, else the short form (as FLUX)."""
        note = self.update_note
        if not note:
            return
        full = note.get("text") or ""
        short = (f"{note.get('app') or settings.APP_NAME} {note.get('version') or note.get('tag')} is available — "
                 + ("click for details" if note.get("highlights") else "see the release notes"))
        try:
            from tkinter import font as tkfont
            room = int(self.winfo_width()) - px(self, self.UPDATE_STATUS_ROOM)
            f = getattr(self, "_update_font", None)
            if f is None:
                f = self._update_font = tkfont.Font(self, font=style.font(10, "underline"))
            text = full if full and f.measure(full) <= room else short
        except Exception:
            text = short
        if self.update_var.get() != text:
            self.update_var.set(text)
        if not getattr(self, "_update_fit_bound", False):
            self._update_fit_bound = True
            self.bind("<Configure>", lambda e: self._fit_update_note() if e.widget is self else None, add="+")

    def open_update(self):
        note = self.update_note
        if not note:
            return
        if note.get("highlights"):
            w = getattr(self, "_new_version_win", None)
            try:
                if w is not None and w.win.winfo_exists():
                    w.win.lift()
                    return
            except tk.TclError:
                pass
            self._new_version_win = NewVersionWindow(self, note)
        else:
            self.open_release()

    def clear_update(self):
        self.update_var.set("")
        self.update_note = {}
        self.update_url = ""
        w = getattr(self, "_new_version_win", None)
        if w is not None:
            w.close()
            self._new_version_win = None

    def open_release(self, url: str | None = None):
        url = url or self.update_url
        if url and str(url).startswith("https://github.com/"):
            if self.testing:
                self.shown.append(url)
                return
            import webbrowser
            try:
                webbrowser.open(url)
            except Exception:
                pass


class NewVersionWindow:
    """1.0.0: what the newer release brings (its notes' Highlights), with Open release page and Close. Never downloads
    or installs anything. Same window as SHOBS-P's, SCHED's and FLUX's."""

    def __init__(self, app, note: dict):
        self.app, self.note = app, note
        self.win = tk.Toplevel(app)
        self.win.title("New version")
        self.win.configure(bg=style.CARD)
        self.win.transient(app)
        body = ttk.Frame(self.win, style="Card.TFrame", padding=px(app, 16))
        body.pack(fill=tk.BOTH, expand=True)
        when = note.get("published") or ""
        try:
            when = date.fromisoformat(when).strftime("%d %b %Y") if when else ""
        except ValueError:
            pass
        ttk.Label(body, text=f"{note.get('app') or settings.APP_NAME} {note.get('version') or note.get('tag')} is "
                             f"available" + (f" (released {when})" if when else ""), style="Section.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(body, text=f"You have {settings.APP_VERSION}. What's new:", style="Card.TLabel").grid(
            row=1, column=0, sticky="w", pady=(px(app, 4), px(app, 2)))
        r = 2
        self.lines = []
        for h in note.get("highlights") or []:
            ttk.Label(body, text=f"\u2022  {h}", style="Card.TLabel", justify=tk.LEFT, wraplength=px(app, 440)).grid(
                row=r, column=0, sticky="w", padx=(px(app, 6), 0), pady=px(app, 1))
            self.lines.append(h)
            r += 1
        ttk.Label(body, text="The release page has the full notes, the zip and the user's manual. Install it the way "
                             "you installed this one; your library and settings are kept.", style="Hint.TLabel",
                  justify=tk.LEFT, wraplength=px(app, 440)).grid(row=r, column=0, sticky="w", pady=(px(app, 8), 0))
        r += 1
        btns = ttk.Frame(body, style="Card.TFrame")
        btns.grid(row=r, column=0, sticky="w", pady=(px(app, 10), 0))
        self.open_btn = style.green_button(btns, "Open release page", self.open_page)
        self.open_btn.pack(side=tk.LEFT)
        ttk.Button(btns, text="Close", command=self.close).pack(side=tk.LEFT, padx=(px(app, 8), 0))
        try:
            self.win.bind("<Escape>", lambda _e: self.close())
        except tk.TclError:
            pass
        self._place()

    def _place(self):
        """Over the middle of the main window, kept on the screen (as FLUX's)."""
        try:
            self.win.update_idletasks()
            w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
            x = self.app.winfo_rootx() + max(0, (self.app.winfo_width() - w) // 2)
            y = self.app.winfo_rooty() + max(0, (self.app.winfo_height() - h) // 3)
            sw, sh = self.app.winfo_screenwidth(), self.app.winfo_screenheight()
            if 0 <= self.app.winfo_rootx() < sw and 0 <= self.app.winfo_rooty() < sh:   # primary screen only
                x, y = min(max(0, x), max(0, sw - w)), min(max(0, y), max(0, sh - h - 40))
            self.win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def open_page(self):
        self.app.open_release(self.note.get("url"))
        self.close()

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class CreditsPage:
    title = "Credits and sources"
    subtitle = "The services, designs and libraries SHOBS-DATA uses, with the citation each asks for."

    def __init__(self, app: "App", parent):
        self.app = app
        self.frame = ttk.Frame(parent, style="Card.TFrame")
        nav = ttk.Frame(self.frame, style="Card.TFrame")
        nav.pack(side=tk.BOTTOM, fill=tk.X, pady=(px(app, 8), 0))
        ttk.Button(nav, text="Save credits as text…", command=self.save_text).pack(side=tk.LEFT)
        ttk.Button(nav, text="Back", command=self.back).pack(side=tk.RIGHT)
        self.msg_var = tk.StringVar()
        self.msg = ttk.Label(nav, textvariable=self.msg_var, style="Card.TLabel")
        self.msg.pack(side=tk.LEFT, padx=px(app, 10))
        head = ttk.Frame(self.frame, style="Card.TFrame")
        head.pack(fill=tk.X, pady=(0, px(app, 8)))
        ttk.Label(head, text=f"SHOBS-DATA {settings.APP_VERSION}   {cr.COPYRIGHT}", style="Bold.TLabel").pack(anchor="w")
        self.check_var = tk.BooleanVar(value=bool(app.prefs.get("check_updates", True)))
        ttk.Checkbutton(head, text="Check for new versions at start (asks GitHub once a day; never downloads "
                                   "anything)", variable=self.check_var, style="Card.TCheckbutton",
                        command=self.set_check).pack(
            anchor="w", pady=(px(app, 2), px(app, 2)))
        lic = ttk.Label(head, text=cr.LICENSE_LINE, style="Card.TLabel", justify=tk.LEFT)
        lic.pack(anchor="w", fill=tk.X)
        style_follow(lic, head, 10)
        ttk.Label(head, text="How to cite SHOBS-DATA", style="Section.TLabel").pack(anchor="w", pady=(px(app, 6), 0))
        cl = ttk.Label(head, text=cr.citation_text(settings.APP_VERSION), style="Card.TLabel", justify=tk.LEFT)
        cl.pack(anchor="w", fill=tk.X)
        style_follow(cl, head, 10)
        tf = ttk.Frame(self.frame, style="Card.TFrame")
        tf.pack(fill=tk.BOTH, expand=True)
        self.text = tk.Text(tf, wrap="word", font=style.font(10), background="#ffffff", foreground=style.TEXT,
                            relief="flat", padx=px(app, 8), pady=px(app, 8), height=10)
        vb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.text.yview)
        self.text.configure(yscrollcommand=vb.set)
        vb.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.text.insert("1.0", cr.credits_text())
        self.text.configure(state="disabled")

    def refresh(self):
        pass

    def set_check(self):
        self.app.prefs["check_updates"] = bool(self.check_var.get())
        settings.save(self.app.prefs)
        if not self.check_var.get():
            self.app.clear_update()

    def back(self):
        self.app.show_page(self.app.page_index if self.app.page_index is not None else 0)

    def save_text(self, path: str | None = None):
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.app, defaultextension=".txt",
                                                initialfile="SHOBS-DATA credits.txt", filetypes=[("Text", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f"SHOBS-DATA {settings.APP_VERSION}\n{cr.COPYRIGHT}\n{cr.LICENSE_LINE}\n\n"
                         f"How to cite: {cr.citation_text(settings.APP_VERSION)}\n\n" + cr.credits_text())
        except OSError as exc:
            self.msg_var.set(f"✖ Not saved ({exc.strerror or exc}).")
            return
        self.msg_var.set(f"✔ Saved {os.path.basename(path)}.")


def main():
    ingest.clear_stale_unzipped()                       # a zip's working copy left by a crash or a power cut
    app = App()
    try:
        app.mainloop()
    finally:
        ingest.clear_stale_unzipped()                   # this window's working copy never outlives it


if __name__ == "__main__":
    main()
