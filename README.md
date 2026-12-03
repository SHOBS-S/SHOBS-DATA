# SHOBS-DATA

**Shiloh Hill Observatory Data Ingest and Library**: brings each night's frames from the ASIAIR's SSD or the camera's own storage (or any capture
folder) into your library, sorted the way SHOBS-P expects, every copy proven against its original (size, SHA-256
checksum read back, header to END, full pixel data decoded). The originals are never changed; once copies have verified, it
offers to delete those originals, and deletes them only if you say so.

Part of the SHOBS family with [SHOBS-P](https://github.com/SHOBS-S/SHOBS-P) (photometry),
[SHOBS-SCHED](https://github.com/SHOBS-S/SHOBS-SCHED) (planning) and [SHOBS-FLUX](https://github.com/SHOBS-S/SHOBS-FLUX)
(optical system characterization). Each works on its own.

**Version 0.4.0 (milestones M1, verified ingest; M2, fixing capture mistakes:** lights filed by where they point
with OBJECT fixed in the library copy, flats matched by focus as well as camera angle, a dark check for every night,
frames cut short on the source or already calibrated kept out of the targets; **and M3, the catalogue:** every night in
the library, folders filed by hand included, grouped by night or by target, with its results, its SHOBS-P series and a
note, and every file a link that shows where it is; **and M4, the ledger:** where each night's results went (AAVSO,
ExoFOP, ExoClock…), what is still pending, kept with the night**).** Later milestones: the Quality check page, checking a
night's data before reduction (M5), SHOBS-P and FLUX opening in the library (M6).

- User's manual: [docs/manual](docs/manual/README.md)
- Install on Windows: unzip somewhere permanent, run **Create shortcuts.bat**, then **Run self-test.bat**
  (Linux: `./run_linux.sh`; Mac: **Start SHOBS-DATA.command**). Needs Python 3.11+ with Tkinter; NumPy and Astropy are
  installed for you.
- Tests: `python -m pytest tests` (the window tests need a display).

License: GPL-3.0-or-later (see LICENSE). © 2026 John W. Armbrust, Shiloh Hill Observatory.
