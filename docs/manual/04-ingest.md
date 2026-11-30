# 4. Ingesting a night

## 1. Pick the source

On the **Ingest** page, click **Browse…** beside **Source** and pick the ASIAIR SSD (for example `E:\`), a camera's
capture folder, or any folder of frames. SHOBS-DATA reads it straight away. To read it again (after plugging the SSD
back in, say), click **Scan**.

While it reads, the busy bar at the lower left says *Reading headers: 120 of 506…*, then *Reading the library: target
12 of 41…*, for a target new to the library *Guessing the kind of work for BL Cam…*, and when darks or bias of the
same names are already in the library, *Comparing the darks with the library: 12 of 50…*. **Cancel** calls the scan
off (*Scan called off.*).

SHOBS-DATA reads every FITS file (`.fit`, `.fits`, `.fts`) in the source and every folder under it, except:

- **Preview** and **Live** folders (the ASIAIR's preview frames and live stacks), and folders of things made from
  frames (**SHOBS-P masters**, **Debayered**);
- files that are not FITS (thumbnails and so on);
- a FITS file it cannot read, or one with no frame type in its header (IMAGETYP): each kind is counted in a ⚠ note
  and not copied;
- a frame **cut short on the source itself** (its header has no END, or its pixel data is shorter than the header
  says): no copy of it could ever be whole, so a ⚠ note names it (*⚠ 2 files are cut short on the source itself, so
  no copy can be whole: …*), it stays on the source, and the ingest log lists it;
- your library's own folders, if the library happens to be inside the source (a note says so).

The line under **Source** then says what it found, for example *E:\  (ASISSD): 506 FITS files to copy, 21.4 GB*. When
a flat suits two targets it is copied to both, and the line adds how many copies that makes.

> **Note:** A source inside the library's own folders (Exoplanet, Variables, Discovery, Darks, Bias, Unsorted), or the
> library itself, cannot be scanned: **Scan** is greyed and says why. A capture folder elsewhere on the library's drive
> (say `W:\Incoming` with the library `W:\`) is fine.

## 2. Check the table

Each row is one thing to put away:

| Row | What it is |
|---|---|
| A **target** (e.g. *HD 219134 b → HD219134*) | One target's lights from one night, with the flats that go with them. An arrow means the target was found in your library under that folder's name. |
| **Darks (120 s, gain 100, -10 °C)** | One dark set per exposure. |
| **Bias (gain 100, -10 °C)** | The bias set. |
| **Flats with no lights that night** | Flats from a night with no lights in this source: they go to `Unsorted\<night>\Flats`. |
| **Pre-calibrated frames** | Frames that are already calibrated (CALSTAT in the header, a *Master* IMAGETYP, or a calibration HISTORY line): not raw data, so they go to `Unsorted\<night>\Pre-calibrated`, apart from the targets. |

The columns:

- **Night**: the night (chapter 3).
- **Target**: the OBJECT name in the frames, and the library folder it goes into.
- **Work**: Exoplanet, Variables or Discovery. *All work* for darks and bias.
- **Lights, Flats, Darks, Bias**: how many of each.
- **Checks**: what SHOBS-DATA found for the row, in a few words (*3 names fixed*, *✔ 0.75 s darks*, *no flats*);
  the full sentence for anything that is not a plain ✔ is in the notes under the table (see *The checks* below).
- **Goes to**: the folder, inside your library (its path is in the sidebar).
- **State**: *Ready*, or *Replaces the old set* for darks and bias (chapter 5); while copying, how far it has got.

Hover over a column heading for what it means.

### How a target finds its folder

1. **By sky position.** SHOBS-DATA knows where each target folder in your library points (from one of its lights).
   New lights pointing within 0.3° of one go into that folder, whatever the OBJECT name says. That is how
   *HD 219134 b* goes into *Variables\HD219134*.
2. **By name**, when no library folder points within 0.3° (or the frames carry no pointing): spaces, hyphens and case
   are ignored, and so is a planet letter after a number (*TOI-2046 b* matches *TOI-2046b*).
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
you move a target that was found in your library to another Work, it gets a new folder of its own there.

### Flats

Flats go with the targets of that night whose lights were taken at the **same camera angle** (ROTATOR in the header,
within 2°; a meridian flip keeps the angle, so 30° and 211° match) **and the same focus** (FOCUSPOS within 100 steps,
so the flats for a defocused campaign go with its defocused lights, not with the in-focus targets of the night). Flats that suit two targets that night are copied to
both. When no target that night was shot at the flats' angle, the flats still go with every target that night, each
with a ⚠ note (*Its flats are at another camera angle than its lights*): look at whether they suit.

Flats shot when there were no lights that night (at dawn after a session, or in daylight before the next one) go with
the targets at the same camera angle and focus the night **before**, else the night **after**, if their lights are in
the same source; a note under the table says so, for example *HD219134: Its flats are from the night of 14Nov26 (no lights
that night).* Only flats with no such lights go to `Unsorted\<night>\Flats`.

The ASIAIR writes the site's longitude only on lights, so flats, darks and bias get their night from the source's
lights' site; the computer's time zone is used only when no frame in the source names a site.

### The checks

Every scan also looks for what the capture got wrong. What it finds shows in the **Checks** column and, as a full
sentence, under the table. ⚠ is kept for what needs you before you reduce the night; the rest are plain notes.

**Lights under the wrong name.** The ASIAIR's Autorun sometimes starts the next target before it changes the name,
so its first lights carry the last target's OBJECT. SHOBS-DATA compares each light's pointing (the plate solution, else
RA/DEC) and at **when** it was taken, because the Autorun mistake has a fingerprint in time: at a new place, the
**first** lights still carry the last target's name, and the lights after them, at the same place, carry the new one.

1. **The fingerprint.** In a run of lights at one place, lights before the first light of the run's last name,
   all under another name, are filed with that last name, if something says their name really belongs elsewhere:
   that name's other lights that night or on another night of this source, or your library's target of that name,
   more than **1°** away. The note says, for example, *TOI-2046 b: 12 lights named HD 219134 b point here, so they
   are filed with TOI-2046 b (OBJECT fixed in the library copy, the old name kept as ORIGOBJ).* Lights of the right
   name are never moved by this, and a name with nothing to say it is elsewhere is left alone (the night's first
   target under the last session's name, with no other trace of that name, stays as named).
2. **Lights far from their name's place.** What is left of each name is grouped by place; the name's main place
   is the one by your library's target of that name (within 1°), else the biggest. A group more than 1° from it goes
   to the target at its place: another name's main place that night, or a target in your library under another name,
   within **0.3°** (the same 0.3° that finds a target's library folder). With no target known there, it gets a row of
   its own named by its pointing (*RA 83.63 Dec +22.02*), its OBJECT left as shot.
3. **A whole night under the wrong name** moves only onto a target in your library under another name, when your
   library's own target of that name is more than 1° away and no other name was shot at that place that night.

So a stale library position on its own (a comet that has moved on, a folder whose first light came from another
observatory) never moves anything, and two names shot at one place with nothing to tell them apart are both left as
named. A folder's lights' OBJECT counts as another name for that folder (a folder *Vega field* whose lights say
*Alpha Lyr*) only when no other folder has that name.

Small pointing changes (dithering, a re-centring after a flip, a target near the pole or across RA 0h) never count.

**Name fixes…** (beside Cancel) lists each group: its frames and times, the name on them, where they point, how far that
is from each target, and where they are filed (with *OBJECT left as shot* where it is). Untick a group to file it by its name instead; **OK** reads the source
again so its flats and darks follow. The button is greyed (*No name fixes in this scan*) when every light points where
its name says.

A fixed light's **library copy** gets the new OBJECT, and its old name, exactly as shot, is kept in the header as
**ORIGOBJ**; every other header card and all the pixel data are proven unchanged (see *What "verified" means*). A
frame that carries a **CHECKSUM** card (written by some programs, not the ASIAIR), or a name too long to keep whole
in ORIGOBJ (over 60 characters, or with characters other than plain ASCII), is filed by its pointing but copied byte for byte, OBJECT and all, so nothing is
lost; its row says so. SHOBS-P will show the old name for such a frame: type the right Star ID on SHOBS-P's Input
page when you reduce that night (the frame's line in `ingest_log.txt` says *OBJECT '…' kept, but it points
elsewhere*). The **original** on the source is never changed. Each fix
is in the night folder's `ingest_log.txt` and on the Ingest log page.

If an earlier ingest (0.1.0, or with a fix unticked) already put such lights under the wrong name, a ⚠ note says
where: that copy is left as it is, for you to remove by hand.

If the source is gone when you press **OK** (the SSD unplugged), nothing changes and the status line says so
(*✖ The source could not be read again, so the name fixes are as they were: …*).

**Flats by focus.** When one night's flats were shot at two focus settings, a note says so (*Flats of 29Nov26: 20
flats at focus 3,000 and 30 flats at focus 3,125; each set went with the lights within 100 steps of its focus.*).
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

**Pre-calibrated frames** are found by CALSTAT, a *Master* IMAGETYP, or a calibration program's own HISTORY words
(*ImageCalibration*, *dark subtracted*, *flat fielded*, *master dark*); HISTORY such as *uncalibrated* or an
astrometric or photometric calibration of a raw frame does not count.

## 3. Copy and verify

The button says how many files will be copied, for example **Copy and verify (506 files)**. It is greyed, with the
reason on hover, while there is nothing to copy or the library has no room:
*Not enough room in the library: it needs 21.4 GB and 12.0 GB is free.*

Two different frames that would get the same name in one folder (two capture runs both numbering from 0001) are both
kept: the second becomes *name (2).fit*, and a note under the table says so (*…: both are kept, the second as
"name (2).fit"*).

If a dark or bias set would replace an old one, SHOBS-DATA asks first (chapter 5). Then it copies, one file at a time.
The busy bar says *Copying and verifying: file 453 of 506 (TOI-2046 b, 29Nov26)…*, the table's **State** column shows
each row's progress, and **Cancel** stops after the current file. While it runs, Browse, Scan and the other pages are
greyed. Closing the window while it copies asks first (**Keep going** or **Stop and close**); stopping waits for the
current file, so nothing half-copied is left.

### What "verified" means

For every frame:

1. It is copied to a temporary name beside its final place (`….fit.part`).
2. The copy's **size** must match the original's.
3. The copy is **read back** whole and its **SHA-256 checksum** must match the original's, read as it was copied.
4. Its **header** must read to its END card, and its **pixel data** must be all there (the size BITPIX and NAXIS
   promise) and **decode** (Astropy). Astropy's warnings (a stray non-ASCII character in a header value, say) do not
   fail a frame: by then the copy is proven identical to the original byte for byte.
5. Only then does it get its real name. A copy that fails any check is removed, and the frame is listed as ✖.

For a light whose name was fixed, the copy is the original with only its OBJECT card changed and an ORIGOBJ card
added: SHOBS-DATA reads the original whole, proves its pixel data is all there, makes the fixed copy, proves the
copy's pixel data is byte for byte the original's and every other header card unchanged, writes it, and reads it back
against its own checksum.

A file of the same name already in the library is compared, not overwritten: an identical one counts as verified
(*already there*), a different one is left as it is and the frame is listed as ✖ *a different file with this name is
already there*.

The originals are only read, never changed.

## 4. When it is done

The status strip says, for example, *✔ Done: all 506 files copied and verified (21.4 GB, 6 min 12 s).* Frames that did
not verify are listed under the table with the reason, and the whole list is in `data.log` (chapter 9). If one frame
of a target fails, the target's other frames are still copied; a dark or bias set is all or nothing (chapter 5). An
`ingest_log.txt` in each night folder lists what came in.

Then SHOBS-DATA asks whether to delete the originals (chapter 6). **Copy and verify** stays greyed (*Done. Scan again to
copy more.*) until you scan again.

---

Previous: [3. The first run: your library](03-first-run.md) · Next: [5. Darks and bias: replacing a set](05-darks-and-bias.md)
