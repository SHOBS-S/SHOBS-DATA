# 4. Ingesting a night

## 1. Pick the source

On the **Ingest** page, click **Browse…** beside **Source** and pick where the night's frames are: the ASIAIR's SSD
(for example `E:\`), the camera's own storage when the ASIAIR saves to it (a camera such as the ASI2600MC Duo Air shows
up as a drive, for example `D:\`), a camera's capture folder, or any folder of frames. SHOBS-DATA reads it straight
away. To read it again (after plugging the drive back in, say), click **Scan**.

**A MicroObservatory delivery** (the zip Exoplanet Watch sends, its frames gzipped as `.FITS.gz`, with a `darks`
folder): click **Zip…** and pick the zip itself, or pick its unzipped folder with **Browse…**. This is what SHOBS-DATA
was first thought of for: a delivered night is worth checking before anyone spends an evening reducing it.

![A MicroObservatory delivery, scanned](images/04-mobs.png)

- A zip is unpacked into SHOBS-DATA's own working folder to be read (only its FITS files, never anywhere outside that
  folder); the zip itself is never changed, and it is never offered for deleting. The working copy goes when the
  copy is done, when a scan is called off or fails, at the next scan, and when SHOBS-DATA closes. It is unpacked
  only when the drive holding SHOBS-DATA's own folder has room for it (else *✖ The zip could not be unpacked (… not
  enough room …)*). Two entries in the zip that would land on one name (differing only in capitals or a slash)
  both arrive, the second as *name (2)*.
- A frame both unpacked and gzipped in one folder (`X.FITS` beside `X.FITS.gz`, a delivery partly unpacked
  already) is one exposure: only one copy goes in, with a note under the table. Same-named files with different
  pictures are both kept.
- Each frame goes to the library **unpacked** (`…WASP-43200207074839.FITS`), as SHOBS-P reads it, and is proven
  against the original's unpacked bytes (see *What "verified" means*).
- MicroObservatory frames name no frame type, so the darks are found by their name (*Dark-C-…*) or the Opaque filter;
  everything else is a light. Their time (DATE-OBS, written in Arizona time with its offset) and the site's
  longitude (written west-positive) are read the way MicroObservatory means them, so the night is right.
- The night folder is `<night> MOBS`, for example `Exoplanet\WASP-43\6Feb20 MOBS`, never a folder of your own frames.
  If your own lights of the same target and night are in the same source, they get a row of their own (your
  folder, your flats); changing either row's Work moves both.
- The night's **darks stay with it**, in its own `Darks` folder: they are another camera's, so they never go to (or
  replace) your library's Darks. A note under the table says so (*Its 2 MicroObservatory darks go with this night (its Darks folder),
  not to your library's Darks.*), and its dark check is *✔ its own darks*, or *⚠ no MOBS darks* when none came.
- The Work guess is Exoplanet (it came through Exoplanet Watch), as for any planet survey's star (*WASP-43*,
  *HAT-P-32*, *TOI-2046*, …); change it as for any target.

Then check it on the **Quality check** page (chapter 11) before you reduce it.

**A Las Cumbres Observatory (LCO) run** (1.4.2): pick the folder you downloaded with **Browse…**, or its zip with **Zip…**.
Several runs, nights and telescopes may be in it together, with their calibration frames in any folders.

- Each telescope's runs go in a folder of their own under the star: `Variables\HD219134\LCO\Texas sq31\19Dec26`. *Texas sq31*
  is the site and the camera (Texas, Tenerife, Hawaii, Chile, South Africa, Australia). LCO moves cameras, so when that folder
  already holds another telescope's frames, the telescope is added (*Texas sq31 0m4-16*). Your own nights and LCO's never
  share a folder, and neither do two LCO telescopes.
- The star is found as any target is, by name and then by where the frames point: LCO may call it *TOI-1469* and it still goes
  with your *HD219134*.
- **Calibration stays with its telescope.** Bias, darks and flats go with a run only when they come from the same telescope and
  camera, at the same frame size and binning; flats also in the lights' filter. They go in the night's own **Bias**, **Darks** and
  **Flats** folders and never touch your library's Darks and Bias. Bias and darks are those within a day of the run, else the nearest
  night's (up to 14 days). Every run gets its own copy, so a night is complete by itself.
- **Dawn and dusk flats are kept apart.** The run gets the nearest dawn set in **Flats**. A dusk set beside it goes in **Flats dusk**,
  so the two are never stacked together. With no dawn set within 14 days, the nearest dusk set is the run's **Flats**.
- What suits no run (a small-window bias, another filter, a farther flat set) stays on the source, and a note says how many:
  *121 LCO calibration frames suit no run in this source (…): they stay on the source, untouched.* The same exposure in two folders
  goes in once for each run that needs it.
- The frames stay packed (`.fits.fz`), byte for byte as LCO made them. SHOBS-P (2.4.0) and SHOBS-FLUX (1.4.0) read them as they are.
- The dark check says *✔ its own bias* (or *✔ its own bias, darks*). *⚠ no LCO bias* means the night's bias must be downloaded first.
  Above 30 s of exposure with no darks it says *its own bias; no darks*, a plain note.
- LCO's own **reduced** frames (their names end in `e91`) are the night's lights when the raw ones are not there (*✔ reduced by
  LCO*). Beside the raw ones, they and LCO's master frames go in the night's **LCO reduced** folder. Raw and reduced frames never share a **Lights** folder, also when they
  come in on different days: reduced frames arriving later go to **LCO reduced** (*reduced, beside the raw*). Raw frames arriving
  where the reduced ones are the lights already cannot be ticked (*⚠ reduced frames are there*, State *Move the reduced frames
  first*): move the reduced ones to a
  folder named **LCO reduced** beside Lights, then scan again.
- The raw frames of LCO's 1 m telescopes come in pieces, one per amplifier, which SHOBS-P cannot read as one image: *⚠ frames in
  pieces* says so. Download the `e91` frames too.
- **A run already in your library**, in a folder you made by hand anywhere under the star's `LCO` folder, starts **unticked** with a note that says
  where it is, so nothing is filed twice. Tick it if you want it copied all the same.

While it reads, the busy bar at the lower left says *Reading headers: 120 of 506…*, then *Reading the library: target
12 of 41…*, for a target new to the library *Guessing the kind of work for BL Cam…*, and when darks or bias of the
same names are already in the library, *Comparing the darks with the library: 12 of 50…*. **Cancel** calls the scan
off (*Scan called off.*).

SHOBS-DATA reads every FITS file (`.fit`, `.fits`, `.fts`, and packed ones, `.fits.fz`) in the source and every folder under it, except:

- **Preview** and **Live** folders (the ASIAIR's preview frames and live stacks), and folders of things made from
  frames (**SHOBS-P masters**, **Debayered**);
- the ASIAIR's own working folders: **GuidingDarkLibrary** (the guide camera's dark library, which the ASIAIR needs
  for guiding), **Stacked** and **batch_stack_tmp** wherever they are, and **log** and **Video** at the top of the
  source. They are never copied and never offered for deleting, and a note names them (log and Video only when they
  hold FITS files). A source that is itself inside GuidingDarkLibrary, Stacked or batch_stack_tmp cannot be scanned:
  **Scan** grays and says why. The note reads: *The ASIAIR's own folders are left alone (not copied, never deleted): the guide
  camera's dark library (GuidingDarkLibrary).* The **Plan** folder is read: the ASIAIR's plan mode keeps its lights
  there;
- files that are not FITS (thumbnails and so on);
- a FITS file it cannot read, or one with no frame type in its header (IMAGETYP): each kind is counted in a ⚠ note
  and not copied;
- a frame **cut short on the source itself** (its header has no END, or its pixel data is shorter than the header
  says): no copy of it could ever be whole, so a ⚠ note names it (*⚠ 2 files are cut short on the source itself, so
  no copy can be whole: …*), it stays on the source, and the ingest log lists it;
- your library's own folders, if the library happens to be inside the source (a note says so).

The line under **Source** then says what it found, for example *E:\  (ASISSD): 506 FITS files to copy, 21.4 GB*. When
a flat set goes with two targets it is copied to both, and the line adds how many copies that makes (two rows going
to one night folder share it there, as one copy). The line is brought up to date when you change a row's **Work**, and
so is the note *Flats shared with another target that night (copied to each).*

> **Note:** A source inside the library's own folders (Exoplanet, Variables, Discovery, Darks, Bias, Unsorted), or the
> library itself, cannot be scanned: **Scan** is grayed and says why. A capture folder elsewhere on the library's drive
> (say `W:\Incoming` with the library `W:\`) is fine.
>
> **Scan** is also grayed while the library itself cannot be reached (a drive not plugged in): *The library W:\ cannot
> be reached (is its drive plugged in?). Scan once it is there…* A scan has to see what the library holds, or every
> target would look new and every dark or bias set empty.

## 2. Check the table

Each row is one thing to put away:

![The Ingest page after a scan](images/04-ingest-ready.png)

| Row | What it is |
|---|---|
| A **target** (e.g. *HD 219134 b → HD219134*) | One target's lights from one night. An arrow means the target was found in your library under that folder's name. |
| **↳ Flats (focus 6,311, 33.3 ms)**, right under its target | One flat set that goes with that target: its focus position and exposure (sky flats whose exposure grows with the dawn show the range, *10.0 ms to 50.0 ms*). Each set has its own row, so a night with an in-focus and a defocused set shows which went where. |
| **Darks (120 s, gain 100, -10 °C)** | One dark set per exposure. |
| **Bias (gain 100, -10 °C)** | The bias set. |
| **Flats with no lights that night** | Flats from a night with no lights in this source: they go to `Unsorted\<night>\Flats`. |
| **Pre-calibrated frames** | Frames that are already calibrated (CALSTAT in the header, a *Master* IMAGETYP, or a calibration HISTORY line): not raw data, so they go to `Unsorted\<night>\Pre-calibrated`, apart from the targets. |

The columns:

- **Copy**: a tick-box, ticked to start with. See *Choosing the rows to copy* below.
- **Night**: the night (chapter 3). For a flat set, darks or bias, the night they were shot (the newest night, when
  a set spans several). A set with no date in its headers (DATE-OBS) shows its files' date instead, marked
  *(file date)*.
- **Target**: the OBJECT name in the frames, and the library folder it goes into.
- **Work**: Exoplanet, Variables or Discovery. *All work* for darks and bias.
- **Lights, Flats, Darks, Bias**: how many of each.
- **Checks**: what SHOBS-DATA found for the row, in a few words (*3 names fixed*, *✔ 0.75 s darks*, *no flats*; for a
  flat set, *✔ focus matches* when it is within 20 steps of its lights' focus, else how many steps off it is, and
  *shared* when the set also goes to another target);
  the full sentence for anything that is not a plain ✔ is in the notes under the table (see *The checks* below).
  When the notes are long, they scroll in their own box, so the table and the buttons keep their room.
- **Goes to**: the folder, inside your library (its path is in the sidebar). Each target's night folder also gets an
  empty **Output** folder beside Lights and Flats, ready for SHOBS-P's results. The night folder is always right under the
  target's folder, never in a camera folder you made there (*MC* or *MM*, chapter 10). A night you moved into one is not seen
  as already copied: if you ingest its originals again, untick it, or it goes in a second time.
- **State**: *Ready*, or for darks and bias *Replaces the old set* (or *Asks before replacing* for a smaller set or one shot
  at other settings; chapter 5); for an unticked row, *Left on the source* (or, for a flat set, *Copied with the other
  row*: see below); while copying, how far it has got.

Hover over a column heading for what it means. On a small screen (a 1366 × 768 laptop) every column keeps its width and a scrollbar under the table lets you slide sideways; the Catalog's tables do the same.

### Choosing the rows to copy

Every row starts ticked. Untick a row to leave its frames on the source, untouched: they are not copied, they are not
offered for deleting, and they show again the next time you scan. Click a row's box to tick or untick it. For
several rows, select them (click, then **Ctrl**-click or **Shift**-click) and press **Space**. Space unticks them all
when the first one was ticked, and ticks them all when it was not.

![A night with one row unticked](images/04-ticks.png)

- Every box stands alone: it is only the row it is on. A **target**'s box is its lights; each **flat set**'s box is
  that set. Unticking a target leaves its flat sets ticked (untick them too if you want them left), and a flat set
  can be unticked on its own (a set you don't want, or one you will shoot again). A target whose lights are unticked
  but whose flat set is ticked gets a night folder with just **Flats**, the empty **Output** folder and its
  `ingest_log.txt`; the lights come in with a later scan.
- A flat set that goes with two targets stays on the source if it is unticked under either one. It is still copied
  to the target where it is ticked, but its originals are not offered for deleting, so the next scan finds it again
  for the other target. When the two rows go to one night folder (two names for one star that night), the set is
  copied into that folder by the row where it is ticked, so the unticked line reads *Copied with the other row*; untick
  it under both to leave it on the source.
- An unticked **darks** or **bias** row is left out of the dark checks, as if it were not in the source: the checks
  then say what your library already has.
- **Copy and verify (N files)**, or **(N files, M copies)**, counts the ticked rows only. With every row unticked it is grayed (*Every row is
  unticked: tick the rows to copy.*). A note under the table says how many files the unticked rows leave on the source.

Your ticks are kept when **Fixes…** reads the source again.

### How a target finds its folder

1. **By name.** A library folder of the same name: spaces, hyphens and case are ignored, and so is a planet letter
   after a number (*TOI-2046 b* matches *TOI-2046b*, *HD 219134 b* matches *HD219134*) or standing alone in lower case
   (*55 Cnc e* matches *55 Cnc*). A supernova's or transient's letters are part of its name (*SN 2024b* and
   *SN 2024c* stay two targets), and so is a star's capital (*Alpha Cen B*).
2. **By sky position**, when no folder has that name: SHOBS-DATA knows where each target folder in your library
   points (from one of its lights), and lights pointing within 0.3° of one go into that folder, whatever the OBJECT
   name says.
3. Otherwise the target is **new**, and gets its own folder under its **Work** guess.

### The Work guess for a new target

| The target | Goes to |
|---|---|
| A planet-style name (*WASP-12 b*, *TOI-2046 b*, *HAT-P-32b*, *HD 219134 b*) | Exoplanet |
| A star that VSX (AAVSO's Variable Star Index) knows | Variables |
| Anything else | Discovery |

A note under the table says what was guessed and why, for example *BL Cam is new to the library: Variables (a VSX
star).* If VSX does not answer (no internet, or the site is busy), the guess is Discovery and the note says *VSX did
not answer, so this is only a guess*.

**To change it,** click the target's **Work** cell and pick from the list. The **Goes to** folder changes with it. If
you move a target that was found in your library to another Work, it gets a new folder of its own there; pick its
first Work again and it goes back to the library folder that was found.

![A target's Work drop-down](images/04-work-dropdown.png)

### Flats

Flats go with the targets of that night whose lights were taken at the **same camera angle** (ROTATOR in the header,
within 2°; a meridian flip keeps the angle, so 30° and 211° match) **and the same focus** (FOCUSPOS within the window
on the Settings page, 250 steps unless you change it; chapter 7 says when it matters and how to choose it), so a flat
set shot at a very different focus does not go with lights it may no longer suit.

A target's flats are shown as **sets**, each with its own row and tick: flats of one night within 20 focus steps of
each other, split (from 1.4.0) where their exposures jump more than **3×**, so 58.3 ms and 750 ms flats at one focus
are two sets (1.3.0 showed them as one set, *58.3 ms to 750.0 ms*). Sky flats whose exposure creeps up as the sky
brightens stay one set.

When **more than one** flat set suits a target, it gets the set **nearest its lights' focus**. On 30Nov26, for
example, GSC 03308-00462 was shot in focus (6,186) and HD 219134 defocused (6,311), and two dawn sets were shot, one
at each focus: both are within 250 steps of both targets, so each target gets its own set, not all 100 flats. A set
is copied to two targets only when it is the nearest set for each (usually the only set that night). A set that no
target finds nearest still goes with the target it is nearest to, so no flat is left behind. When no target that night was shot at the flats' angle, the flats still go with every target that night, each
with a ⚠ note (*Its flats are at another camera angle than its lights*): look at whether they suit.

Flats shot when there were no lights that night (at dawn after a session, or in daylight before the next one) go with
the targets at the same camera angle and focus the night **before**, else the night **after**, if their lights are in
the same source; a note under the table says so, for example *HD219134: Its flats are from the night of 14Nov26 (no lights
that night).* Only flats with no such lights go to `Unsorted\<night>\Flats`. Such flats with **no focus position**
(no FOCUSPOS in their headers) can't show that they suit a night's lights, so they join only a night that has no good
flats of its own (flats, not dark-flats, from its own night, not flagged at another camera angle or focus); a night
with its own good flats keeps just those (new in 0.5.0: before, five leftover flats from 1Dec26 were
offered to both 2Dec26 targets beside their own dawn flats).

The ASIAIR writes the site's longitude only on lights, so flats, darks and bias get their night from the source's
lights' site; the computer's time zone is used only when no frame in the source names a site.

### The checks

Every scan also looks for what the capture got wrong. What it finds shows in the **Checks** column and, as a full
sentence, under the table. ⚠ is kept for what needs you before you reduce the night; the rest are plain notes.

![The checks: the Checks column (a name fix and the darks found for each night) and the notes under the table](images/04-checks.png)

**Lights under the wrong name.** The ASIAIR's Autorun sometimes keeps the last target's name for the next target:
on 13–14 October 2026 all 420 HD 219134 lights of the night came in named *HAT-P-23 b*. Its fingerprint: the
telescope moved to a new place, but the name did not change. So SHOBS-DATA goes through each night's lights in the
order they were taken, by name and by place (the plate solution, else RA/DEC):

1. **A carried-over name.** Each name has its places that night: its runs of at least 3 lights (a run on another
   known target does not count); before it has one, your library's folder of that name. A run that keeps a name
   within an hour of that name's last run, more than **1°** from every place the name had that night, is the carried
   one, unless the name was already shot there earlier that night, or your library or another night of this source
   has the name there. It is filed with the target **known** to be at its place: another name's lights there that night (when the
   ASIAIR caught up part-way through, or later), else a target in your library under another name, within **0.3°**
   (the same 0.3° that finds a target's library folder). A carried run that drifts on a little (a recenter) goes
   with it. The note says, for example, *HD 219134 b: 420 lights named HAT-P-23 b were shot here, more than 1° from
   the HAT-P-23 b lights just before (the ASIAIR kept the last target's name), so they are filed with HD 219134 b
   (OBJECT fixed in the library copy, the old name kept as ORIGOBJ).* If you untick such a fix later and the library
   already has those lights with the target they were shot at (an earlier ingest with the fix on), the fix stays on
   for them, so the same exposures are never filed a second time under the name they were shot with: in **Fixes…** they are a grayed, ticked row (*(already in the library with this target)*), and the note says *3 lights
   filed by their pointing are already in the library with the target they were shot at (an earlier ingest with the
   fix on), so the fix stays on for them and the copy finds them there (Fixes… shows them).*

   With **no known target** at that place, nothing is moved: a mosaic, or a second field of the same target, looks
   the same. The lights stay under their name with one ⚠ for that name: *⚠ 12 lights named HAT-P-23 b were shot more
   than 1° (up to 51.0°) from where HAT-P-23 b was shot before (or your library has it), within the hour, with no
   known target there: the
   ASIAIR may have kept the last target's name (or it is a second field or a mosaic of HAT-P-23 b). They stay under
   HAT-P-23 b: check them.*
2. **The night's first run under the last session's name.** Moved only onto a target in your library under another
   name at its place, when your library's own target of that name is more than 1° away and nothing else was shot
   there that night. Without the library to say so, a carried name cannot be told from a real target (a comet moves
   from night to night), so it is left as named. When it sits more than 1° from every place its name has (its own
   runs later that night, else your library's folder of it) and on no known target, it gets a ⚠: *⚠ 3 lights named
   HAT-P-23 b at the start of the night were shot 51.0° from where HAT-P-23 b is shot later that night (or your
   library has it), with no known target there: the ASIAIR may have kept the last session's target name (or it is a
   second field or a mosaic of HAT-P-23 b). They stay under HAT-P-23 b: check them.*

3. **A name the camera cut short** (from 1.2.0). The ASIAIR keeps only **20 characters** of a target's name, so
   *2MASS J02481220+5052548* is shot as *2MASS J02481220+5052*. Lights whose name is exactly 20 characters long and
   is, letter for letter, the start of exactly **one** longer name (a library folder, its lights' OBJECT, or another
   name shot that night) are filed with that target, and their library copies get the whole name as OBJECT (the cut
   name kept as ORIGOBJ). When both pointings are known they must agree within **1°**; a whole-name folder you made
   by hand, with no light in it yet, is enough on its own. The row says, for example, *50 lights named 2MASS
   J02481220+5052 (the camera cut the name short) are filed with 2MASS J02481220+5052548; OBJECT set to the whole
   name in the library copies, the cut name kept as ORIGOBJ.*, and the notes *50 lights with a name the camera cut
   short are filed under the whole name (Fixes… to see or undo).* A shorter name is never taken for a cut one
   (*HD 219134* is not *HD 219134 comp* cut short, nor *TIC 123456789* *TIC 123456789.01*), nor is a name that could
   be the start of two names, or lights pointing elsewhere. These fixes are in **Fixes…** too (*the name cut
   short*), where you can untick them. This works whatever OBJECT the whole-name folder's own lights carry (frames
   from the same ASIAIR carry the cut name too).

   **A leftover cut-name folder.** Before 1.2.0 such a night was filed as a new target under the cut name (usually
   in Discovery). When your library has a folder of the cut name beside the folder of the whole name, new nights
   still go to the whole name, and a ⚠ note says *Your library has a folder named with a name the camera cut short,
   …, beside the folder of the whole name, …*. **Merge cut-name folders…** (under the notes) asks first, then
   moves every night folder (and any other file) from the cut-name folder into the whole name's folder. Nothing is
   overwritten: a file of the same name already there (or a file where its night folder would go) stays in the
   cut-name folder and is listed afterwards (*Not moved*); a night's `ingest_log.txt`, kept in both, is added to the end of the other. Files are
   moved, never copied, so both folders must be on the same drive: when they are not (a work folder linked to
   another drive) the button is not offered and a ⚠ note says to move the nights by hand. The moved frames keep their OBJECT as shot (the cut name). The cut-name folder goes
   once it is empty. **Cancel** stops between files. Merging changes the library, so scan again afterwards (*✔ Merged:
   12 files moved into the whole name's folder. Scan again.*). It is grayed while a job runs, while the originals are
   deleted, and after a copy (scan again first). When the cut-name folder holds only files that are already in the
   whole name's (the same night ingested under both names), the button is not offered; a ⚠ note says to compare them
   and remove the cut-name folder's copies by hand. Once it is empty, the next scan removes its empty folders; when
   all that is left is a night's `ingest_log.txt`, the button is offered again, so the merge adds that log to the
   other and the folder goes. When a file (not a folder) in the whole name's folder has a night's name, that night
   cannot be merged: a ⚠ note says *… cannot be merged whole into the folder of the whole name, …: a file stands
   where a folder would go (…). Move or rename that file, then scan again.* The brackets give the file's place below
   the whole name's folder (such as *10Dec26*). Until it is moved, the *holds only files that are already in…* note
   is not shown for that folder (nights a merge can move are still offered).

   Lights may already be in the whole name's folder with the name as shot: a night ingested with the cut-name fix
   unticked, a night brought in by **Merge cut-name folders…**, or lights with a CHECKSUM card. Scanning the same
   source again then leaves the fix off for those lights alone and files them in that folder (*… already in the whole
   name's folder with the name as shot (an earlier ingest with the fix unticked, a merged night, or a CHECKSUM card),
   so the fix is left off for them and the copy finds them there (Fixes… shows them)*), so the copy finds them
   already there instead of failing on them. New lights of the same run, shot after that ingest, still get their fix,
   in the same row. Lights carried onto that run (named for the last target, shot at the star's place) go to that
   row too, with the OBJECT their copies already have (in **Fixes…** their **Filed as** cell adds *(OBJECT …, as
   in the library)*). The night's `ingest_log.txt` marks each kept light *(OBJECT '…' kept as shot)*, and **Ingest
   history…** says *already in the whole name's folder with the name as shot*. In **Fixes…** those lights are a
   grayed row (**Filed as**: the whole name, *(already in the library, OBJECT as shot)*) whose tick cannot be
   changed, whatever you tick for the rest. Lights ingested the ordinary way (fix on) are found as they are: the fix
   stays on. If you untick the fix for such lights later, the library already has them under the whole name, so the
   fix stays on for them: a grayed, ticked row (*(already in the library under the whole name)*) and the note *N
   lights with a name the camera cut short are already in the whole name's folder under the whole name (an earlier
   ingest with the fix on), so the fix stays on for them and the copy finds them there (Fixes… shows them).*

Nothing else moves: lights of the right name, going back to a target after a carried run or after a long pause, two
names shot at one place, a target revisited later in the night, a meridian flip, dithering, a comet whose library
folder points where it was last month, a folder whose first light came from another observatory. Lights that stay
under their name although they sit on another known target, while that name is elsewhere tonight or in your library,
get a ⚠ to check them (*⚠ 6 lights named A were shot at HD 219134 b's place, …: nothing showed which name is right, so
they stay under A: check them.*). A folder's lights' OBJECT counts as another name for that folder (a folder *Vega
field* whose lights say *Alpha Lyr*) only when no other folder has that name.

**Fixes…** (beside Cancel; **Name fixes…** before 1.4.0) lists each group: its frames and times (your computer's
clock, as on the ASIAIR's file names), the name on them, where they point, how far that
is from each target, and where they are filed (with *OBJECT left as shot* where it is). Untick a group to file it by its name instead; **OK** reads the source
again so its flats and darks follow. Lights the camera saved as flats are in the same window, below (see the next
check). The button is grayed (*No fixes in this scan*) when every light points where its name says and no flat looks
like a light.

![The Fixes window](images/04-fixes.png)

A fixed light's **library copy** gets the new OBJECT, and its old name, exactly as shot, is kept in the header as
**ORIGOBJ**; every other header card and all the pixel data are proven unchanged (see *What "verified" means*). A
frame that carries a **CHECKSUM** card (written by some programs, not the ASIAIR), or a name too long to keep whole
in ORIGOBJ (over 60 characters, or with characters other than plain ASCII), is filed by its pointing but copied byte for byte, OBJECT and all, so nothing is
lost; its row says so. SHOBS-P will show the old name for such a frame: type the right Star ID on SHOBS-P's Input
page when you reduce that night (the frame's line in `ingest_log.txt` says *OBJECT '…' kept, but it points
elsewhere*). The **original** on the source is never changed. Each fix
is in the night folder's `ingest_log.txt` and in **Ingest history…**.

If an earlier ingest (0.1.0, or with a fix unticked) already put such lights under the wrong name, a ⚠ note says
where and names the files (the same exposures: same DATE-OBS and pixel data, even if their headers were repaired
since): that copy is left as it is, for you to remove by hand. When they are under a cut name, the note points to
**Merge cut-name folders…** instead (*⚠ 4 lights now filed under the whole name are already in … under the cut name
…*).

If the source is gone when you press **OK** (the drive unplugged), nothing changes and the status line says so
(*✖ The source could not be read again, so the fixes are as they were: …*).

**Lights saved as flats** (from 1.4.0). Left in Flat mode, the ASIAIR saves every frame as a flat: on 15–16 December
2026, 175 HD 219134 lights came in as `Autorun\Flat\Flat_750.0ms_…`, labeled *Flat*, with no OBJECT, no site and
no plate solve (the ASIAIR writes none of them in Flat mode), and 1.3.0 put them in with the next morning's flats. So
each run of flats is weighed on four signs, never on one alone. A run is one night's flats at one focus whose
exposures creep rather than jump (the same 3× rule as the flat sets, so sky flats are one run), taken with no gap over
30 minutes and no jump in pointing (two targets shot back to back at one exposure are two runs; a slow drift is one):

| Sign | Says *lights* when… | 15–16 Dec 2026 |
|---|---|---|
| How long it ran | first to last frame takes more than **20 minutes** (real flats take a few; frames with no time in the header can't tell) | 96 min ✔ |
| The picture | in 3 of its frames (first, middle, last), the median is under **a quarter of full scale** and the brightest pixels stand far above it: dark sky with stars. Flats are bright and even. | median 503 of 65,535, with stars ✔ |
| Where it pointed | the telescope was away from the pole (**Dec under 85°**), where the ASIAIR parks to shoot flats | Dec +57° ✔ |
| The exposure | more than **3×** off the night's other flats (when there are any) | 0.75 s against 66.7 ms ✔ |

Only the runs that ran long or pointed away from the pole have their picture read, so a scan stays quick. When
**every** sign that can be told says lights, the run is filed as lights, **ticked**: the note says *175 frames labeled
Flat look like lights of HD219134 (1.6 h of dark sky with stars, 0.75 s): filed as lights (Fixes… to see or undo).*
and the row's Checks column *175 lights shot as flats*. When the picture says lights but another sign does not (a
5-minute run, say), or the picture can't be told (dark, but no stars: clouds) while every other sign says lights, the
run is offered **unticked** with a ⚠: *⚠ 8 frames labeled Flat may be lights of HD219134 (5 min of dark sky with stars,
0.75 s), but not every sign agrees, so they stay flats: Fixes… to file them as lights.* (or *…, but its picture can't
confirm it, …* when the picture is the only sign missing). A run whose picture is bright and even is a flat, and is
never offered; a bright run counts as one of the night's flats for the exposure sign, wherever it pointed.

The **target** is the one the run points at when it starts (the mount's position of date brought back to J2000, as the
Sky map does; on 15 December the mount's position crept 0.5° during the unguided run, so the start is what counts):
a target in your library within 0.3° (its first light's position brought to J2000 the same way, so like is compared
with like), else lights of a named target shot there in the same source. With none, the whole run is filed as one new
target named by where it starts (*RA 120.00 Dec +20.00*), and the note says *(no known target there)*. Frames that
carry an OBJECT name of their own keep it: that name is their target. The **night** comes from the frame's time and the site of the source's own lights (or the site clock in
Settings), so 01:27 UTC on 16 December is the night of 15Dec26. The night's real flats then go with these lights by
focus, as any flats do (on 15 December, the 58.3 ms set at focus 6,332).

![The Ingest page after scanning the camera stick of 15–16 December 2026: the HD219134 row of lights saved as flats, its 58.3 ms flats, and the note](images/04-as-flats.png)

In **Fixes…**, under *Lights saved as flats*, each run has its tick, its frames and times, every sign (✔ says lights,
✖ says flat, – can't tell), where it points and where it is filed. Untick a run to keep it as flats, or tick a ⚠ run
to file it as lights; **OK** reads the source again.

A run filed as lights gets, in its **library copy** only: **IMAGETYP** *Light*, the type as shot kept as
**ORIGTYPE** (*Flat*), **OBJECT** set to the target when the header had none or a blank one (the name the target's own
lights carry, as for a name fix), and a file name **Light_…** for **Flat_…**
(`Flat_750.0ms_Bin1_CV_20261215-202724_30.2deg_0001.fit` → `Light_750.0ms_…`; a name that does not start with Flat_
keeps it). Every other header card and
all the pixel data are proven unchanged, as for a name fix. A frame with a **CHECKSUM** card keeps its header as shot
(only its file name changes; its row says so). The **original** on the source keeps its name and is never changed.
Each frame's line in the night's `ingest_log.txt` says *(labeled Flat as shot, Flat_…: IMAGETYP set to Light, ORIGTYPE
kept, OBJECT set to '…'; lights saved as flats)*, and **Ingest history…** lists the run (*Lights saved as flats 15Dec26:
175 frames labeled Flat, HD219134: filed as lights*).

**Flats by focus.** When one night's flats were shot at two focus settings and went to lights at each, a note says
so (*Flats of 29Nov26: 20 flats at focus 3,000 and 30 flats at focus 3,600; each set went with the lights within 250
steps of its focus.*). Each set's own row says which target it went to.
Flats from a night with no lights are matched one flat at a time, as same-night flats are, so an in-focus set and a
defocused set shot the next afternoon each find their own lights. A set the night next to it cannot use (another focus) stays in
Unsorted, and the target's row says why (*flats at another focus*). A target with no flats at all says *no flats*.

**Darks.** For each target and exposure, SHOBS-DATA looks for a way to calibrate the lights, as SHOBS-P does it: darks
at the same exposure, gain, offset and binning (*✔ 120 s darks*), or else another exposure's darks scaled, with a bias
set at the same gain and offset (*✔ bias + 20 s darks*). The darks coming in with this source count, and stand in for
the library's set they replace; a set that mixes gains is judged by its frames at the lights' gain. A ⚠ appears only
when nothing can calibrate them right (*⚠ no darks to calibrate*: no darks at that gain and offset, or none to scale
and no bias). Darks more than 2 °C from the lights' temperature are a plain note (*darks 5 °C off*). If you then keep
the new set out (*Keep the old sets*) or it does not verify, the check is done again after copying, and the notes say
what your library really has (not after **Cancel**: the run simply stopped). Lights with no exposure time in the header say *darks not checked*.

**Which camera.** From 1.4.2 darks and bias also have to come from the lights' own camera. Programs name one camera in different
ways (*ZWO ASI2600MC Air*, *ZWO CCD ASI2600MC Pro*), so SHOBS-DATA goes by the model (*ASI2600MC*), else by color or mono, else by
the pixel size. Another camera's set is never a match, whatever its settings, and the ⚠ names both: *the darks at these settings
are from another camera (ZWO ASI2600MC Air); these lights are from ZWO ASI2600MM Pro*. When the headers do not tell (a driver's
name with no model in it), the set is still used, and its ✔ line adds *Their headers do not say whether both are from one camera.*

**Light in the darks.** From 1.4.1 the check also looks at the pictures: up to three darks of each new set (the first, the
middle and the last), and one of each library set the lights would use. A capped camera's darks read almost the same as
its bias. They are compared with the bias of the same gain, offset and binning, from this source or else the library;
light got in when they are more than 10 counts over it (two counts of a 12- or 14-bit camera, when that is more), and
more than this for each second of exposure: 1 count at −5 °C or colder, 3 up to 10 °C, 10 when warmer or with no
temperature in the header. (An uncooled camera has a dark current of its own, so there the note adds *or it is a warm
camera's own dark current*.) For a camera at −5 °C or colder, a new set clearly brighter than
the library's own set of that exposure, at the same settings and within 2 °C, is said too. The darks' row and the targets that would use them then say *⚠ light in the darks*, and
the note gives the numbers: *Light got into these darks: they read 10,258 to 33,603, the bias 501. Do not calibrate with
them: untick the row, cover the telescope, and shoot them again in the dark.* With nothing to compare with, darks whose
levels differ widely are said (*their levels run from 10,258 to 33,603 within the set*); an even set says *level not
checked*, as do darks whose pictures cannot be read (.gz or floating-point files). Nothing is refused: the choice is
yours. An open-truss telescope lets daylight in
past a cap on the front, so shoot darks after dark or with the camera itself capped.

![Light in the darks (an example): the ⚠ on the darks and on the targets that would use them, and the notes](images/04-dark-light.png)

**Pre-calibrated frames** are found by CALSTAT, a *Master* IMAGETYP, or a calibration program's own HISTORY words
(*ImageCalibration*, *dark subtracted*, *flat fielded*, *master dark*); HISTORY such as *uncalibrated* or an
astrometric or photometric calibration of a raw frame does not count.

## 3. Copy and verify

The button says how many files will be copied, for example **Copy and verify (506 files)**. Flats that suit two targets
go to both, so there are then more copies than files, and the button says both (1.4.1): **Copy and verify (777 files,
877 copies)**; the busy bar then counts copies (*copy 12 of 877*). A darks or bias set you then keep out (**Keep the old sets**) is
not copied, so the busy bar's total is smaller by that set. The button is grayed, with the
reason on hover, while there is nothing to copy or the library has no room:
*Not enough room in the library: it needs 21.4 GB and 12.0 GB is free.*

![Copying and verifying](images/04-copying.png)

Two different frames that would get the same name in one folder (two capture runs both numbering from 0001) are both
kept: the second becomes *name (2).fit*, and a note under the table says so (*…: both are kept, the new one as
"name (2).fit"*). The same goes for a different exposure already in the night folder under that name (the night came
in from two sources, say): the new frame becomes *name (2).fit* (1.1.0; it used to fail). Two rows going to one night
folder count as that one folder here too (1.2.0). An identical copy already there is not "another": it is found as
*already there*.

If a dark or bias set would replace a bigger old one, or one shot at other settings, SHOBS-DATA asks first (chapter
5). Just before copying it reads the library again: if it changed since the scan (a dark frame added to a set that
is being copied, a new target folder, the drive unplugged and back), nothing is copied (hidden files such as
*.DS_Store*, a note beside a set, a new master in *SHOBS-P masters* and an unticked set do not count) and the status strip says *✖ The library changed
since the scan (…): nothing was copied. Press Scan again so the plan matches what the library holds now.* Then it
copies, one file at a time.
The busy bar says *Copying and verifying: file 453 of 506 (TOI-2046 b, 29Nov26)…*, the table's **State** column shows
each row's progress, and **Cancel** stops after the current file. While it runs, Browse, Scan and the other pages are
grayed. Closing the window while it copies asks first (**Keep going** or **Stop and close**); stopping waits for the
current file, so nothing half-copied is left.

### What "verified" means

For every frame:

1. It is copied to a temporary name beside its final place (`….fit.part`).
2. The copy's **size** must match the original's.
3. The copy is **read back** whole and its **SHA-256 checksum** must match the original's, read as it was copied.
   (This read-back can come from the computer's memory rather than the drive, so it proves what was sent to the
   drive, not what the drive kept. From 1.4.1 this is the **only** check of the copy: nothing is read again before an
   original is deleted. Chapter 6 says why.)
4. Its **header** must read to its END card, and its **pixel data** must be all there (the size BITPIX and NAXIS
   promise) and **decode** (Astropy). Astropy's warnings (a stray non-ASCII character in a header value, say) do not
   fail a frame: by then the copy is proven identical to the original byte for byte.
5. Only then does it get its real name. A copy that fails any check is removed, and the frame is listed as ✖.

For a light whose name was fixed, the copy is the original with only its OBJECT card changed and an ORIGOBJ card
added: SHOBS-DATA reads the original whole, proves its pixel data is all there, makes the fixed copy, proves the
copy's pixel data is byte for byte the original's and every other header card unchanged, writes it, and reads it back
against its own checksum.

A file of the same name already in the library is compared, not overwritten: an identical one counts as verified
(*already there*). A different one found at the scan gets the new frame named *name (2).fit* (above); one that
appears between the scan and the copy is left as it is and the frame is listed as ✖ *a different file with this name
is already there*.

The originals are only read, never changed.

## 4. When it is done

The status strip says, for example, *✔ Done: all 506 files copied and verified (21.4 GB, 6 min 12 s).* Frames that did
not verify are listed under the table with the reason (the first twelve); **Failed files…** under them opens a window
listing every one, with its full path and reason. If one frame
of a target fails, the target's other frames are still copied; a dark or bias set is all or nothing (chapter 5). An
`ingest_log.txt` in each night folder lists what came in.

Then SHOBS-DATA asks whether to delete the originals (chapter 6). **Copy and verify** stays grayed (*Done. Scan again to
copy more.*) until you scan again.

---

Previous: [3. The first run: your library](03-first-run.md) · Next: [5. Darks and bias: replacing a set](05-darks-and-bias.md)
