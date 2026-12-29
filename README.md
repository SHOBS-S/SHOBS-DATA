# SHOBS-DATA

**Shiloh Hill Observatory Data Ingest and Library**: brings each night's frames from the ASIAIR's SSD or the camera's own storage (or any capture
folder, a MicroObservatory zip, or Las Cumbres Observatory frames) into your library, sorted the way SHOBS-P expects, every copy proven against its original (size, SHA-256
checksum read back, header to END, full pixel data decoded). The originals are never changed; once copies have verified, it
offers to delete those originals, and deletes them only if you say so.

Part of the SHOBS family with [SHOBS-P](https://github.com/SHOBS-S/SHOBS-P) (photometry),
[SHOBS-SCHED](https://github.com/SHOBS-S/SHOBS-SCHED) (planning) and [SHOBS-FLUX](https://github.com/SHOBS-S/SHOBS-FLUX)
(optical system characterization). Each works on its own.

**Version 1.4.2** (December 2026): frames from Las Cumbres Observatory (LCO) come in as its archive delivers them
(`.fits.fz`), each telescope's runs in a folder of their own under the star (`HD219134\LCO\Texas sq31\19Dec26`) with
their own bias, darks and flats, dawn and dusk flats apart; runs you filed by hand are in the Catalog too (issue #15). The
Quality check says when the field drifts across the chip, and does not trust header pointing that wanders while the stars
hold still (issue #12); it leaves cloud-hit frames out of star size and shape (issue #14), and knows a filter by its system's name (*Bessell B*). Darks and bias from another
camera never count as a match, whatever the capture program calls it (issue #13). The ledger of where results were sent
(the *Sent* column and *pending* counts) is gone; the files it wrote are left in the night folders. **Version 1.4.1** (December 2026): deleting the originals no longer reads each copy and original again first (the
copy step's own check, SHA-256 of the read-back, is the only one; the reads cost about two and a half minutes a night),
so it takes seconds; data.log's copy line counts copies of originals when a flat set went to two targets (issue #8).
The Quality check page says *Reading the library…* while the library is read, and *No nights with lights in the
library yet.* only when there are none; a read that failed says so (issue #10). Nights filed in a camera folder (*MC* or *MM*) between the star and its nights,
as `HD219134\MC\10Nov26`, are listed under the star. The dark check looks at the pictures too: darks that light got into
(far brighter than the bias) are said with a ⚠, and never replace a good set unasked. When flats go to two targets, the
Copy button gives files and copies, and the busy bar counts copies. In the Catalog, two stars whose nights are in
camera folders no longer share a series by mistake, and a night with a test frame of another exposure says *361, mostly 60 s*. Quality check headings say *Reading…* until their nights' results are read. **Version 1.4.0** (December 2026): lights the camera saved as flats (the ASIAIR left in Flat mode: IMAGETYP Flat, no
OBJECT, no site, no plate solve) are found at the scan by four signs (a run longer than a burst of flats, a picture of
dark sky with stars, a pointing away from the park position, an exposure far from the night's other flats) and filed as
lights of the target they point at, ticked when every sign agrees and offered unticked with a ⚠ when not; the library
copy gets IMAGETYP Light (the type as shot kept as ORIGTYPE), OBJECT when it had none, and the file name Light_… for
Flat_… (issue #7). A night's flats at one focus also split into sets where their exposure jumps (58.3 ms and 750 ms are
two sets), and **Name fixes…** is now **Fixes…**, holding both kinds of fix. **Version 1.3.0** (December 2026): a new Sky map page (page 4; Settings is now page 5) draws where every night in
the library pointed, from the frames' own headers: each night is its true-size field at its true angle (placed by the
plate solve, or by the mount's position brought to J2000 and drawn dashed), on an offline whole-sky chart with stars,
constellation figures and the Milky Way; on the whole sky a dot marks each target, zoom in for the fields, with Find a
star, Work, Nights and Color by Work or Age, and each target's nights listed with the way to the Catalog. Fainter
stars (to magnitude 11.5) are fetched once per PC when you zoom in. **Version 1.2.0** (December 2026): deleting the originals runs in the background, with each copy and its original
read again side by side (until 1.4.1), and every copy writes its drive timings to data.log
(issue #5), with Cancel always reaching it and its outcome kept on the Ingest page and in Ingest history; a name the
ASIAIR cut short at 20 characters (*2MASS J02481220+5052*) is filed with its whole name, OBJECT fixed in the copy, and
a folder left under the cut name can be merged into the whole name's; a TOI's .01 and .02 keep their own folders; the
Quality check finds a target by its library folder's name when SIMBAD does not know the frames' spelling,
labels its times as local, says which star size range it gives (and that FWHM is about 2 × HFR), and names the few
frames on one side of a meridian flip as such; the shared files of build kit 1.0.5. **Version 1.1.0** (December 2026): the four-app review's fixes (Scan waits for the library and a library changed
since the scan stops the copy; a dark or bias set at other settings is never replaced unasked; each copy and original
read again before an original is deleted, until 1.4.1; a taken file name gets "name (2)"), the Quality check grouped by Night or
Target with plain verdict words, night names and a site clock (UTC offset) everywhere, and the setup and start files
shared with SHOBS-P and SHOBS-SCHED (kit 1.0.4). **Version 1.0.1** (December 2026): the citation now gives
SHOBS-DATA's Zenodo DOI. **Version 1.0.0** (December 2026),
the first release, built in six milestones: **M1** verified ingest; **M2** fixing capture mistakes (lights filed by
where they point with OBJECT fixed in the library copy, flats matched by focus and camera angle, a dark check for every
night, cut-short and already-calibrated frames kept apart); **M3** the catalog (every night in the library, grouped by
night or by target, every file a link that shows where it is); **M4** a ledger of where results were sent
(taken out in 1.4.2); **M5** the quality check (clouds, sky, star size and shape, the target and gaps, judged before
you reduce a night, never touching a frame); **M6** SHOBS-P and SHOBS-FLUX read the library folder and a night's quality
check (`shobs_data_link.py`, a read-only file both carry); SHOBS-SCHED 1.5.0 finds a night's lights in the library
through it.

- User's manual: [docs/manual](docs/manual/README.md)
- Cite: Armbrust, J. W., and Shiloh Hill Observatory, SHOBS-DATA: Shiloh Hill Observatory Data Ingest and Library,
  Zenodo, [doi:10.5281/zenodo.24841136](https://doi.org/10.5281/zenodo.24841136) (all versions; see `CITATION.cff`)
- Install on Windows: unzip somewhere permanent, run **Create shortcuts.bat**, then **Run self-test.bat**
  (Linux: `./run_linux.sh`; Mac: **Start SHOBS-DATA.command**, and **Create shortcut.command** for an app). Needs
  Python 3.11+ with Tkinter (3.14 from python.org on Windows and the Mac; 3.13 on Linux); NumPy, SciPy and Astropy
  are installed for you.
- Tests: `python -m pytest tests` (the window tests need a display). Release zip: `python tools/make_release_zip.py`.
  The shared files come from shobs-build-kit (`shared_manifest.json`); never edit them here.

License: GPL-3.0-or-later (see LICENSE). © 2026 John W. Armbrust, Shiloh Hill Observatory.
