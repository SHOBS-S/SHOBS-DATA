# 1. What SHOBS-DATA is

SHOBS-DATA takes the frames from a night of observing (the ASIAIR's SSD, the camera's own storage, a camera's capture folder, or a folder someone
sent you) and puts them away in **your library**, sorted the way SHOBS-P expects to find them. Every copy is
**proven** against its original before it counts, and the originals are never changed. Once copies have verified,
SHOBS-DATA offers to delete those originals (only those), and only if you say so.

It exists because most of October's problems at Shiloh Hill were data handling, not photometry: lights filed under the
wrong target, two flat sets in each other's folders, a dark cut short in copying that later stopped a calibration, and
a lot of copying by hand.

## What 1.0.0 does (milestones M1 to M6)

- **Reads every FITS frame's header** in the source: what it is (light, flat, dark, bias), when it was taken, what it
  points at, its exposure, gain and camera angle. It goes by the headers, not by the file or folder names.
- **Sorts** the frames: lights and their flats into the target's night folder; darks and bias into the library's
  shared Darks and Bias folders.
- **Finds the folders already there**: a target already in your library is found by where the telescope pointed, so
  frames named *HD 219134 b* still go into your existing *HD219134* folder.
- **Guesses the kind of work** for a new target (Exoplanet, Variables or Discovery); you can change it before copying.
- **Copies and verifies** every frame (chapter 4 says exactly what is checked), and never overwrites a file that is
  different.
- **Replaces** an old dark or bias set with a new one, after asking, once the new set has verified.
- **Offers to delete the originals** whose copies verified.
- **Keeps a log** of every ingest, in each night folder and in **Ingest history…** on the Ingest page.

New in 0.2.0 (M2, fixing what the capture got wrong; chapter 4, *The checks*):

- **Lights under the wrong name** (the ASIAIR Autorun keeping the last target's name for the next one) are caught
  because the telescope moved but the name did not, and are filed with the target they really show. Their library copies get the right OBJECT,
  with the name as shot kept in the header (ORIGOBJ); the originals are never changed. **Fixes…** shows each one
  and lets you undo it.
- **Flats by focus** as well as camera angle: defocused flats go with defocused lights, and one night's mixed flats are
  split.
- **A dark check** for every target and night: can its lights be calibrated with the darks and bias in your library
  (or in this source)?
- **Frames cut short on the source itself**, and frames that are **already calibrated**, are kept apart from the raw
  data.

New in 0.3.0 (M3, the catalog; chapter 10):

- **The Catalog page** lists every night in your library, including folders filed by hand: what was shot, what is in
  its Output folder, which SHOBS-P series holds it, grouped by night or by target (with how long since a star's last
  night).
- **Find a star** by name or any part of a folder name; a **note** for each night, kept in its folder.
- **Every file and folder name is a link** that shows you where it is (never opening the file itself).

New in 0.4.0 (M4, the ledger; chapter 10, *The ledger*):

- **Where each night's results went**: every AAVSO report, ExoFOP package, ExoClock file and times-of-extremum file in
  a night's Output gets a ledger row, **Pending** until you mark it **Sent** (where, when, a reference) or **Not
  planned**; add a row for anything sent another way. Kept with the night (`night_ledger.json`).
- The Catalog's **Sent** column, a **Pending (not sent yet)** choice in its Results filter, and **Mark pending as
  sent…** for results sent before the ledger existed.
- The sidebar has four pages: **Ingest · Quality check · Catalog · Settings** (1.3.0 adds **Sky map** as page 4). The Ingest log page became
  **Ingest history…** on the Ingest page.

New in 0.5.0 (M5, the quality check; chapter 11):

- **The Quality check page** looks at every light frame of the nights you tick, before you reduce them: starlight lost
  to cloud, the sky, star size and shape, the target (on the frame, under the linear limit) and gaps (the meridian flip
  named). Each night gets **Worth reducing**, **Marginal** or **Not worth reducing** (1.1.0 words), with plots and a
  table of checks.
- It runs only when you press **Run checks**, never touches a frame, and writes one small file in the night folder.
  Its limits are on the Settings page.
- **Flats:** a night that has its own flats that suit it is no longer offered another night's flats that carry no
  focus position (FOCUSPOS) (chapter 4).

New in 1.0.0 (M6, the other programs read your library; chapter 13):

- **SHOBS-P 2.4.0 and SHOBS-FLUX 1.2.0** open their folder pickers in your library when they have nowhere better to
  start.
- **SHOBS-P** shows a night's quality-check verdict (a plain note) on its Input page and offers to leave out the frames the check
  marks cloud-hit (it keeps them unless you press the button). **SHOBS-FLUX** shows the verdict as a plain note.
- Nothing is written into SHOBS-DATA's files by the other programs, and each still works fully without SHOBS-DATA.
- **Credits and sources** (sidebar) and a **new-version check** at start, like the other SHOBS programs (chapter 14).
- **MicroObservatory deliveries** (Exoplanet Watch's zip of `.FITS.gz` frames): pick the zip with **Zip…** (or its
  unzipped folder). Frames go to the library unpacked and proven, to a `<night> MOBS` night folder with the night's own
  darks beside them; your library's Darks are never touched (chapter 4). Then check the night on the Quality check
  page before reducing it: the poor delivered nights are what started SHOBS-DATA.
- Every time SHOBS-DATA shows is your computer's clock time.

New in 1.1.0 (the four-app review; chapters 2 to 14):

- **Safer with darks, bias and the originals.** Scan waits for the library drive, and a library that changed between
  Scan and Copy stops the copy (scan again), so dark and bias sets never mix and a night never lands in a second
  target folder. A dark or bias set shot at another gain, offset, binning or temperature is never replaced without
  asking. Before an original was deleted, its library copy and the original were each read again from the disk and
  had to still match (until 1.4.1, which reads nothing again at deleting: chapter 6).
- **The Quality check page groups nights by Night or by Target**, as the Catalog does; ticking a heading's box ticks
  every night under it. The verdict is a plain word in its own color (**Worth reducing**, **Marginal**, **Not worth
  reducing**), the same words SHOBS-P and SHOBS-FLUX show; a short clear run (3 frames for an AAVSO point, 12 long
  exposures) is worth reducing.
- **Night names** follow your Settings choice on every page, and a **site clock** setting (UTC offset) serves sites
  near the date line. Night folders named by hand (`29Nov2026`, `20261129`, `29Nov26_run2`) are read too.
- **A frame name already taken** in a night folder by another exposure gets `name (2).fit` instead of failing; the
  library's other top folders (`Comets`, an observer's own folder) are named on the Catalog page instead of being
  left out without a word; every failed file is listed (**Failed files…**).
- **The same setup and start files as SHOBS-P and SHOBS-SCHED** (Python 3.13, 3.12 and 3.11 tried first, ready-made
  packages only; a Mac app with **Create shortcut.command**), and a self-test that checks them.

New in 1.2.0 (chapters 4, 6, 8 and 11):

- **Deleting the originals runs in the background.** You can use the Catalog, the Quality check and Settings while
  it runs. Each copy and its original were still read again before anything was deleted, now side by side, so each
  file took as long as the slower drive (until 1.4.1, which reads nothing again at deleting). **Cancel** stops it between files, and the outcome stays on the Ingest page
  (**Kept originals…**) and in **Ingest history…** (chapter 6).
- **A name the camera cut short.** The ASIAIR keeps only 20 characters of a target's name; those lights are filed
  with the whole name, their library copies get the whole name as OBJECT, and a folder left under the cut name can be
  merged into the whole name's (chapter 4).
- **The Quality check** labels its times as local, says which star size range it gives and in what unit, finds a
  target by its library folder's name when SIMBAD does not know the frames' spelling, and names the few frames on one
  side of a meridian flip as such (chapter 11).

New in 1.3.0 (chapter 12):

- **The Sky map page** (page 4; Settings is now page 5) shows where every night in your library pointed, on an
  offline chart of the whole sky (stars, constellation figures, the Milky Way). On the whole sky a dot marks each
  target; zoom in and each night is its true-size field at its true angle, placed by the frame's plate solve or, with
  none, by the mount's position brought to J2000 (drawn dashed). Find a star, Work, Nights and Color by Work or Age;
  click a target to see its nights and open one in the Catalog.
- **Fainter stars** (to magnitude 11.5) are fetched once for the PC the first time you zoom in close, and kept in the
  SHOBS data folder for every SHOBS program.

New in 1.4.0 (chapter 4, *The checks*):

- **Lights the camera saved as flats.** Left in Flat mode, the ASIAIR saves a night of lights as flats, with no target
  name, no site and no plate solve. The scan now finds such a run by four signs (how long it ran, a picture of dark sky
  with stars, where the telescope pointed, and an exposure far from the night's other flats) and files it as lights of
  the target it points at: ticked when every sign agrees, offered unticked with a ⚠ when not. The library copy says
  IMAGETYP Light (the type as shot kept as ORIGTYPE), gets OBJECT when it had none, and is named Light_… for Flat_….
- **Flat sets split by exposure** as well as focus: 58.3 ms and 750 ms flats at one focus are two sets, each with its
  own tick; sky flats whose exposure creeps up as the sky brightens stay one set.
- **Name fixes… is now Fixes…**, holding both kinds of fix.

New in 1.4.1 (chapters 4, 6, 8, 10, 11 and 13):

- **Deleting the originals takes seconds.** Nothing is read again before an original goes: the copy step's check
  (the SHA-256 of the read-back against the original's) is the only one. That read-back may come from the computer's
  memory, so it proves what was written, not what the drive kept; chapter 6 says this plainly. The guards stay: each
  copy still there at its proven size, never the original itself, the original still on the source, Cancel between
  files. `data.log`'s copy line says *534 copies of 484 originals* when a flat set went to two targets, so the delete
  line's smaller count is not taken for files left behind.
- **The Quality check page says when the library is still being read** (*Reading the library…*, with the green busy
  bar), says *No nights with lights in the library yet.* only when there are none, and says when the read failed.
- **Nights in a camera folder keep their star's name.** A night filed as `HD219134\MC\10Nov26` is listed under
  HD219134, not under *MC* (chapter 10). The names passed over are *MC* and *MM*.
- **A night is listed in its own star's series only.** With camera folders, two stars shot the same night could share a
  series in the Catalog's list (the series files were right).
- **While nights' results are read, their headings say *Reading…*** on the Quality check page (not *0 of 16 checked*),
  and the status strip says *Reading the library* once.
- **A night of several exposures says so.** The Catalog's Lights column gave the first frame's exposure for all of them;
  now it reads *361, mostly 60 s*, and the night's page lists them (*360 × 60 s, 1 × 120 s*; chapter 10).

New in 1.4.2 (Las Cumbres Observatory, and a sharper quality check):

- **Las Cumbres Observatory (LCO) frames** come in as its archive delivers them (`.fits.fz`). Each telescope's runs get a
  folder of their own under the star, with their own bias, darks and flats (chapter 4). Runs you filed by hand before
  are in the Catalog too (chapter 10).
- **The Quality check watches the field**: how far it drifts across the chip, and from when (chapter 11). It no longer
  measures star size and shape through cloud, and does not trust header pointing that wanders while the stars hold still.
- **The dark check tells cameras apart**: darks or bias from another camera never count as a match (chapter 4).

## How it was built

| Milestone | What it adds |
|---|---|
| M2 (0.2.0, done) | Fixing what the capture got wrong: lights under the wrong OBJECT name (caught by sky position), flats matched by focus and camera angle, dark-library checks for each night |
| M3 (0.3.0, done) | A catalog: every night in the library, searchable |
| M4 (0.4.0, done) | A ledger: where each night's results were reported (AAVSO, ExoClock, ExoFOP…) and what is still pending |
| M5 (0.5.0, done) | The **Quality check** page: checking a night's frames (yours and others') **before** anyone spends time reducing it |
| M6 (1.0.0, done) | SHOBS-P and SHOBS-FLUX open their folder pickers in your library and read each night's quality check |
| 1.1.0 | The four-app review's fixes; SHOBS-SCHED finds a night's lights in your library; Group by on the Quality check page |
| 1.2.0 | Originals deleted in the background; names the camera cut short filed under the whole name; clearer Quality check labels |
| 1.3.0 | The Sky map: every night's field on a chart of the whole sky (phase 1 of the sky atlas) |
| 1.4.0 | Lights the camera saved as flats found and filed as lights; flat sets split by exposure; **Fixes…** |
| 1.4.1 | Deleting the originals in seconds (the copy's check is the only one); the Quality check says when the library is still being read; nights in an *MC* or *MM* camera folder keep their star's name and series; the Catalog says when a night has several exposures |
| 1.4.2 | Las Cumbres Observatory (LCO) frames taken in, each telescope's runs with their own calibration; the Quality check watches for a drifting field and no longer judges stars through cloud; darks and bias from another camera never count as a match |

## With the other SHOBS programs

SHOBS-DATA works on its own: you need nothing else to use it. With the others, the chain is: SHOBS-SCHED plans the
night, SHOBS-DATA brings the frames in, SHOBS-P reduces them, SHOBS-FLUX learns your system from them. SHOBS-SCHED
finds a night's lights in your library when you mark a block done (chapter 13). SHOBS-DATA keeps its settings in the
SHOBS data folder (`.shobs` in your user folder), as SHOBS-FLUX does.

---

Back to the [contents](README.md) · Next: [2. Installing and starting](02-installing.md)
