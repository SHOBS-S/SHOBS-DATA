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

The columns:

- **Night**: the night (chapter 3).
- **Target**: the OBJECT name in the frames, and the library folder it goes into.
- **Work**: Exoplanet, Variables or Discovery. *All work* for darks and bias.
- **Lights, Flats, Darks, Bias**: how many of each.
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
within 2°; a meridian flip keeps the angle, so 30° and 211° match). Flats that suit two targets that night are copied to
both. When no target that night was shot at the flats' angle, the flats still go with every target that night, each
with a ⚠ note (*Its flats are at another camera angle than its lights*): look at whether they suit.

Flats shot when there were no lights that night (at dawn after a session, or in daylight before the next one) go with
the targets at the same camera angle the night **before**, else the night **after**, if their lights are in the same
source; a note under the table says so, for example *HD219134: Its flats are from the night of 14Nov26 (no lights
that night).* Only flats with no such lights go to `Unsorted\<night>\Flats`.

The ASIAIR writes the site's longitude only on lights, so flats, darks and bias get their night from the source's
lights' site; the computer's time zone is used only when no frame in the source names a site.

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
