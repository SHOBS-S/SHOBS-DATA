# SHOBS-DATA

**Shiloh Hill Observatory Data Ingest and Library**: brings each night's frames from the ASIAIR's SSD or the camera's own storage (or any capture
folder, or a MicroObservatory zip) into your library, sorted the way SHOBS-P expects, every copy proven against its original (size, SHA-256
checksum read back, header to END, full pixel data decoded). The originals are never changed; once copies have verified, it
offers to delete those originals, and deletes them only if you say so.

Part of the SHOBS family with [SHOBS-P](https://github.com/SHOBS-S/SHOBS-P) (photometry),
[SHOBS-SCHED](https://github.com/SHOBS-S/SHOBS-SCHED) (planning) and [SHOBS-FLUX](https://github.com/SHOBS-S/SHOBS-FLUX)
(optical system characterization). Each works on its own.

**Version 1.0.1** (December 2026): the citation now gives SHOBS-DATA's Zenodo DOI. **Version 1.0.0** (December 2026),
the first release, built in six milestones: **M1** verified ingest; **M2** fixing capture mistakes (lights filed by
where they point with OBJECT fixed in the library copy, flats matched by focus and camera angle, a dark check for every
night, cut-short and already-calibrated frames kept apart); **M3** the catalogue (every night in the library, grouped by
night or by target, every file a link that shows where it is); **M4** the ledger (where each night's results went and
what is still pending); **M5** the quality check (clouds, sky, star size and shape, the target and gaps, judged before
you reduce a night, never touching a frame); **M6** SHOBS-P and SHOBS-FLUX read the library folder and a night's quality
check (`shobs_data_link.py`, a read-only file both carry).

- User's manual: [docs/manual](docs/manual/README.md)
- Cite: Armbrust, J. W., and Shiloh Hill Observatory, SHOBS-DATA: Shiloh Hill Observatory Data Ingest and Library,
  Zenodo, [doi:10.5281/zenodo.24841136](https://doi.org/10.5281/zenodo.24841136) (all versions; see `CITATION.cff`)
- Install on Windows: unzip somewhere permanent, run **Create shortcuts.bat**, then **Run self-test.bat**
  (Linux: `./run_linux.sh`; Mac: **Start SHOBS-DATA.command**). Needs Python 3.11+ with Tkinter; NumPy, SciPy and
  Astropy are installed for you.
- Tests: `python -m pytest tests` (the window tests need a display).

License: GPL-3.0-or-later (see LICENSE). © 2026 John W. Armbrust, Shiloh Hill Observatory.
