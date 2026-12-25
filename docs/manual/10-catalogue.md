# 10. The Catalog

The **Catalog** page lists every night in your library: what was shot, what came out of it, **where its results
went**, and which SHOBS-P series holds it. It only **reads** your frames and results. The things it can change are a
night's note and its ledger (both small files you write from its page) and the name of a results folder spelled
*Ouput* (only after asking).

It finds nights by what is in the folders, not by how SHOBS-DATA would have named them, so **folders you filed by
hand count too**: older nights, frames someone sent you, MicroObservatory nights, Matthew's loose-frame folders.

![The Catalog, grouped by night](images/10-catalogue-night.png)

## Reading the library

The first time you open the page, SHOBS-DATA reads the library. The busy bar at the lower left counts the folders
(*Reading the library: folder 40 of 120*). On a big library the first read takes a minute or two, because it opens the
first and last light of every night. It keeps what it read (in `.shobs\data_catalogue.json`), so later reads take
seconds: only folders that changed are opened again. You can use the other pages while it reads.

**Read the library again** reads it afresh, for example after you moved or renamed folders by hand. After an ingest,
the Catalog reads the library again by itself the next time you open it.

## What counts as a night

- **A lights folder** is a folder of light frames: by their header (IMAGETYP), or with no IMAGETYP at all
  (MicroObservatory writes none). Files whose names say dark, flat or bias (*Dark_…*, *MasterFlat.fits*) are never
  counted as lights, even when they sit among them. Frames named *Light_…* in a *Lights* or *Science* folder count even when the header
  says *Flat* or *Dark* (some early nights were written that way); the night's page says so.
- **The night folder** is the folder above a folder named *Lights…* or *Science…* (`10Nov26\Lights` is the night
  10Nov26), or the lights folder itself when the frames sit loose in it (`TrES-1b_20250611\*.fit`).
- **The night** is the local date at the start of the night (noon to noon) of the first light, the same rule Ingest
  uses. MicroObservatory times carry their own time zone (*-0700*), and the night follows it.
- **The target** is the folder above a dated night folder (`Variables\HD219134\10Nov26` → HD219134), the target folder
  when the lights sit right in it (`Variables\BL Cam\Lights`), and otherwise the frames' OBJECT.
- **A camera folder**, *MC* (color) or *MM* (mono), right under the target folder is passed over (1.4.1):
  `Variables\HD219134\MC\10Nov26` is a night of HD219134, listed with the nights filed right under HD219134, and
  `Variables\BL Cam\MC\Lights` is BL Cam's. You make these folders yourself, to keep an older camera's nights apart
  from a new one's: Ingest files new nights right under the target and does not look in a camera folder (chapter 4).
- **An LCO folder**, right under the target folder, holds Las Cumbres Observatory runs by telescope (1.4.2):
  `Variables\HD219134\LCO\Texas sq31\19Dec26` is a night of HD219134. Its **From** column says *LCO Texas sq31*. A run filed by hand
  counts too, with its lights in a folder named `raw` and its flats in `raw_flat_V` or the like (a `…_dusk` one is left out); it
  is dated from its frames, whatever its folder is called.
- **Lights filed inside a night** (a second *Lights post-flip* folder, a *Defocus Test*, a *bad* folder) belong to that
  night: the Lights column shows them as *210 + 6 × 0.75 s* (*210 × 0.75 s (+ 6)* when their exposure differs). A dated night folder is never folded into another, and a
  frame left loose in a target folder stays a row of its own beside the night it was shot on (it never takes that
  night's place).
- **One lights folder holding more than one night** (frames from 19 and 24 Oct in `BL Cam\Lights`) shows as
  *19Oct26–24Oct26*, and its page says so with a ⚠: give each night its own folder to see them apart.
- Folders SHOBS-P, EXOTIC or other programs made (*Debayered*, *SHOBS-P masters*, EXOTIC's *…_Results1_4.3.2*,
  *pipelineout*, *Lights_calibrated*, *process*, *stacked*…) are never read as nights, and nor are calibration folders.

At the bottom, *N folders in the library are not read as nights* lists the folders that hold no night, with the
reason (*no frames in it*, *frames still zipped (.gz)*, *no lights with a date in them*, *could not be read*). The
library's other top folders are listed there too (1.1.0), by name only, as *not under Exoplanet, Variables, Discovery
or Unsorted, where SHOBS-DATA reads nights*: a *Comets* folder or an observer's own folder is left as it is and not
read (Darks, Bias, the Recycle Bin and folders starting with a dot or `_` are not named). Move a folder under a Work
folder if you want its nights in the Catalog. One
frame SHOBS-DATA cannot make sense of never stops the read: its folder is listed here, and the details are in
`data.log`. **Show them** opens the list; each folder name is a link.

If the library cannot be reached (the drive is unplugged or asleep), the status strip says *✖ W:\ is not there (is the
drive connected?)* and nothing is listed; what SHOBS-DATA kept from the last read stays, so the next read is quick.

## Finding a night

- **Find a star**: a star's name, with spaces, hyphens and capitals ignored (*hd219134* finds *HD 219134*; *HD 219134 b*
  finds it too), or any part of a folder name (*MOBS*, *Joanna*, *Matthew*, *Defocus*). A night's note is searched too.
  The list follows as you type; while any filter is on, every heading is open so no match is hidden.
- **Work**: Exoplanet, Variables, Discovery, or Unsorted (anything filed elsewhere).
- **Nights from … to**: type a date like *1Nov26* or *2026-11-01*; leave a box empty for no limit. A box that is not a
  date turns the hint line yellow and says how to type it.
- **Results**: *Reduced* (its Output folder has files), *Not reduced*, or **Pending (not sent yet)**: a night with at
  least one result made but not marked sent (see *The ledger* below).

There is no search by sky position: a star's name or its folder is enough.

## Group by Night or Target

**Night** shows each night as a heading (its date, how many lights, targets and how many reduced, and its size), with
its targets under it.

**Target** shows each star as a heading, with its nights under it, newest first. The heading says how many nights,
how many are reduced, the first and last night and **how long since the last one** (*last 1Dec26, 1 day ago*), and
the series that holds most of its nights. Select a heading and the status strip gives the whole line: every series file
that holds the star's nights, the nights in no series, the newest whole-series report, and any series file in the
star's folder that holds none of its nights (*holds no night found here*) or *could not be read*. With a heading
selected, **Show its folder** shows the star's folder. *HD219134*, *HD 219134* and
*HD-219134* are one star.

![The Catalog, grouped by target](images/10-catalogue-target.png)

On a small screen (a 1366 × 768 laptop) the columns keep their width and a scrollbar under the table lets you slide
sideways, here and in a night's ledger.

The columns:

| Column | What it shows |
|---|---|
| **Target** (or **Night**) | The star, or in Group by Target the night. |
| **Work** | The top folder it is filed under. |
| **Lights** | How many lights and their exposure (*+ N* for lights filed inside the night). When the first and the last light differ in exposure (a test frame before the run, say), every light's exposure is read, once: *206, mostly 0.15 s*, or *mixed exposures* when none is more than half; the night's own page then lists them all (1.4.1). A lone test frame in the middle of a run is not seen. Exposures within 1% count as one. When the lights filed inside the night were shot at another exposure, their number stands apart: *210 × 0.75 s (+ 6)*. |
| **Flats** | How many flats are in the night folder. |
| **From** | *Own (ingested)* when SHOBS-DATA brought it in (it has an ingest log), *MicroObservatory*, *LCO* and the telescope, or the camera's name. |
| **Night results (Output)** | What is in the night's results folder: AAVSO report, ExoFOP package, ExoClock file, transit fit, light curve, field image, EXOTIC run… A report that spans the whole series is not counted here: it is *listed with the series*. ⚠ when the folder is spelled *Ouput*. |
| **Sent** | Where the results went, from the night's ledger: *AAVSO ✔* (sent), *ExoFOP pending* (made, not sent yet). Results marked *Not planned* are left out. A heading shows how many of its nights have something pending. |
| **In a series** | The SHOBS-P series file (.cvseries) holding this night: the one that holds most nights first, and *(+2 more)* when other series files hold it too. |
| **Size** | The night folder's size on disk. |

Select a night and the status strip gives its whole results, sent and series line. Double-click a night (or select it
and press **Open night**) for its own page. **Show its folder** opens the night folder. A cell too narrow for its text
shows the whole text when you rest the pointer on it.

**Mark pending as sent…** marks every pending result of the selected night as sent in one go, or, with a heading
selected, of every night under it (a star's whole history in Group by Target). It is meant for results you sent before
the ledger existed: leave **Sent to** empty to keep each result's own place (AAVSO, ExoFOP, ExoClock…) and the date
empty when you don't know it. It is grayed when nothing selected has anything pending.

**Export CSV…** saves the nights shown (with your filters) as a spreadsheet file, its **Sent** column included (**Exposure s** gives a mixed night's commonest exposure, as
*60 (mixed)*, and says so too when lights filed inside the night differ); a link to it appears beside the
buttons.

## Links: seeing where a file is

Every folder and file name shown in blue and underlined is a **link**. Clicking it **shows you where it is**: a folder
opens in File Explorer, and for a file, its folder opens with that file selected. A link **never opens the file itself**,
so clicking a report or a series file never starts another program.

## One night's page

![One night](images/10-night.png)

The top line is the night folder (a link), its Work and size. Below:

- **The frames**: lights (count, exposure, filter, binning, first and last frame in local time), the camera (gain,
  offset, temperature), where they point and the focus, the airmass of the first and last frame, the flats (and their
  focus, with the lights' focus when it differs), the library's darks for that exposure, and where the night came from
  (with a link to its ingest log).
- **Night results (Output)**: each result, every file a link, and **Made by**: the SHOBS-P version named in its
  settings file.
- **In a series**: every series file that holds the night (links), how many nights each holds, and for each the
  newest whole-series report and the times-of-maximum file kept with it.

**Ledger: where the results went**: see *The ledger* below.

**Night note**: type anything about the night (*Clear until midnight, then thin cloud from the west*) and press
**Save note**. It is kept in the night folder as `night_note.txt`, travels with the night, and **Find a star** searches
it. Empty the box and save to remove the note. **Save note** is grayed until you change the text. If you leave the
night (**← Catalog**, or opening another night) with a changed note, SHOBS-DATA asks *Save the note?* (Enter saves
it); typed text is also kept when the page is refreshed, for example after a rename.

**Rename … to …** names the folder it will rename (*Rename SHOBS-P Ouput to SHOBS-P Output…*) and is live only when one
of the night's results folders is spelled *Ouput*. It asks first, and only the folder's name changes. It is grayed with the reason when a folder of the
right name is already there. A SHOBS-P settings file that names the old folder keeps the old name.

**← Catalog** goes back to the list.

## The ledger

![The ledger on a night's page](images/10-ledger.png)

Each night's page has a **Ledger** table: one row for each result that is usually sent somewhere, found in the night's
Output folder, plus any row you add.

- **Rows found by themselves**: every **AAVSO report**, **ExoFOP package**, **ExoClock file** and **times-of-extremum**
  file in Output. Each starts as **Pending** (made, not sent yet) with its usual place: *AAVSO Exoplanet Database* for
  an AAVSO report of an Exoplanet night, *AAVSO WebObs* for Variables and Discovery, *ExoFOP*, *ExoClock*; a
  times-of-extremum file has none until you say. Transit fits, light curves and field images get no row (they are
  usually not sent); a whole-series report goes with the series, not the night.
- **An ExoFOP package** is one row whether SHOBS-P saved it as a zip, as a folder, or both (`X.zip` beside the `X`
  folder it unzips to). A row marked sent stays sent when the zip appears later or is deleted after the upload. A
  package or zip inside a re-run's sub-folder counts as its own package, and the **File** column shows the sub-folder
  (*Rerun with 90s no flats/K2-113b_…zip*) so two results of the same name are told apart; on a night with more than
  one results folder it shows which one (*Output/…*, *Results/…*).
- **Mark sent…**: where it went (pick from the list or type, e.g. *AAVSO campaign team*), the **date** and a
  **reference / note**: a WebObs submission, an ExoFOP tag, a DOI, or who it was emailed to. For **one row** the boxes
  show what the row says now (a pending row: today's date), and what you leave in them is what it says: an empty date
  means *not known*, an empty **Sent to** means the result's usual place (written down by name, so it never changes later). For **several rows** an empty box keeps what
  each row already says (its own place, date and reference). A sent row can be marked again to change what it says.
  **Mark sent** is grayed while the date is not a date or is still to come, with the reason under the boxes. Enter
  presses **Mark sent**, Escape (or Enter on **Cancel**) cancels.
- **Not planned**: keeps a row out of Pending, for a result you won't send (a second AAVSO report after a re-run, a
  practice reduction, someone else's data). Its date goes (a date says when a result was sent); its reference stays,
  as a note of why.
- **Pending again**: back to not sent yet; its date and reference are cleared.
- **Add a row…**: something sent that is not a file in Output, for example *Times of maximum* emailed to the Campaign
  #938 team, or a transit time sent through Exoplanet Watch. Give it a name, where it went, its status, the date (only
  for *Sent*: the box is grayed otherwise) and a reference. **Add the row** is grayed until it has a name.
- **Remove row**: only for rows you added, and for rows whose file is no longer in Output (*gone*: a sent report that
  was renamed or deleted keeps its row, so what was sent stays on record). It asks first. A result still in Output
  can't be removed, since it would only come back: mark it **Not planned** instead.

Each button is grayed, with the reason on hover, until it can do something for the selected rows. Double-click a row
for **Mark sent…**.

The ledger is kept with the night as **night_ledger.json** in the night folder (beside `night_note.txt`), so it travels
with the night if you copy or move the library. Only what you said is written there: a result you have not touched is
found again from Output each time. If every row is back to plain Pending the file is removed. If the file cannot be
read (damaged, written by a newer SHOBS-DATA, or holding a row SHOBS-DATA can't understand, such as a status typed
*Sent* instead of *sent* or a date not written like *2026-12-02*), the page says so with a ⚠ naming the row, the
ledger buttons are grayed, and the file is **never written over**: fix or rename it, then **Read the library again**.
Such a night is not counted as pending (the status strip counts it apart). Anything else in a row that SHOBS-DATA does
not know (a key a later version adds) is kept as it is.

**Rename … to …** (an *Ouput* folder) takes the night's ledger with it: its rows name the new folder at once, even
before the library has been read again. A ledger change made while the library is being read is kept: when the read
lands, that night's ledger is read again from its file.

**Mark pending as sent…** marks only the results the list showed as pending (a row added in another window since the
library was read is left as it is).

The status strip on a night's page says what is pending (*2 results pending (ExoClock, ExoFOP).*), and on the list how
many target-nights have results not sent yet.

Previous: [9. Troubleshooting](09-troubleshooting.md) · Next: [11. The quality check](11-quality-check.md)
