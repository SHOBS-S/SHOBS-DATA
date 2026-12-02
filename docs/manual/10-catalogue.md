# 10. The Catalogue

The **Catalogue** page lists every night in your library: what was shot, what came out of it, and which SHOBS-P
series holds it. It only **reads** your library. The two things it can change are a night's note (you type it) and the
name of a results folder spelled *Ouput* (only after asking).

It finds nights by what is in the folders, not by how SHOBS-DATA would have named them, so **folders you filed by
hand count too**: older nights, frames someone sent you, MicroObservatory nights, Matthew's loose-frame folders.

![The Catalogue, grouped by night](images/10-catalogue-night.png)

## Reading the library

The first time you open the page, SHOBS-DATA reads the library. The busy bar at the lower left counts the folders
(*Reading the library: folder 40 of 120*). On a big library the first read takes a minute or two, because it opens the
first and last light of every night. It keeps what it read (in `.shobs\data_catalogue.json`), so later reads take
seconds: only folders that changed are opened again. You can use the other pages while it reads.

**Read the library again** reads it afresh, for example after you moved or renamed folders by hand. After an ingest,
the Catalogue reads the library again by itself the next time you open it.

## What counts as a night

- **A lights folder** is a folder of light frames: by their header (IMAGETYP), or with no IMAGETYP at all
  (MicroObservatory writes none). Frames named *Light_…* in a *Lights* or *Science* folder count even when the header
  says *Flat* or *Dark* (some early nights were written that way); the night's page says so.
- **The night folder** is the folder above a folder named *Lights…* or *Science…* (`10Nov26\Lights` is the night
  10Nov26), or the lights folder itself when the frames sit loose in it (`TrES-1b_20250611\*.fit`).
- **The night** is the local date at the start of the night (noon to noon) of the first light, the same rule Ingest
  uses. MicroObservatory times carry their own time zone (*-0700*), and the night follows it.
- **The target** is the folder above a dated night folder (`Variables\HD219134\10Nov26` → HD219134), the target folder
  when the lights sit right in it (`Variables\BL Cam\Lights`), and otherwise the frames' OBJECT.
- **Lights filed inside a night** (a second *Lights post-flip* folder, a *Defocus Test*, a *bad* folder) belong to that
  night: the Lights column shows them as *210 + 6 × 0.75 s*.
- Folders SHOBS-P or EXOTIC made (*Debayered*, *SHOBS-P masters*, EXOTIC's *…_Results1_4.3.2*, *pipelineout*…) are
  never read as nights, and nor are calibration folders.

At the bottom, *N folders in the library are not read as nights* lists the folders that hold no night, with the
reason (*no frames in it*, *frames still zipped (.gz)*, *no lights with a date in them*). **Show them** opens the list;
each folder name is a link.

## Finding a night

- **Find a star**: a star's name, with spaces, hyphens and capitals ignored (*hd219134* finds *HD 219134*), or any part
  of a folder name (*MOBS*, *Joanna*, *Matthew*). A night's note is searched too.
- **Work**: Exoplanet, Variables, Discovery, or Unsorted (anything filed elsewhere).
- **Nights from … to**: type a date like *1Nov26* or *2026-11-01*; leave a box empty for no limit. A box that is not a
  date turns the hint line yellow and says how to type it.
- **Results**: *Reduced* (its Output folder has files) or *Not reduced yet*.

There is no search by sky position: a star's name or its folder is enough.

## Group by Night or Target

**Night** shows each night as a heading (its date, how many lights, targets and how many reduced, and its size), with
its targets under it.

**Target** shows each star as a heading, with its nights under it, newest first. The heading says how many nights,
how many are reduced, the first and last night and **how long since the last one** (*last 1Dec26, 1 day ago*), and
the series that holds most of its nights. Select a heading and the status bar gives the whole line: every series file
that holds the star's nights, the nights in no series, and the whole-series reports. *HD219134*, *HD 219134* and
*HD-219134* are one star.

![The Catalogue, grouped by target](images/10-catalogue-target.png)

The columns:

| Column | What it shows |
|---|---|
| **Target** (or **Night**) | The star, or in Group by Target the night. |
| **Work** | The top folder it is filed under. |
| **Lights** | How many lights and their exposure (*+ N* for lights filed inside the night). |
| **Flats** | How many flats are in the night folder. |
| **From** | *Own (ingested)* when SHOBS-DATA brought it in (it has an ingest log), *MicroObservatory*, or the camera's name. |
| **Night results (Output)** | What is in the night's results folder: AAVSO report, ExoFOP package, ExoClock file, transit fit, light curve, field image, EXOTIC run… A report that spans the whole series is not counted here: it is *listed with the series*. ⚠ when the folder is spelled *Ouput*. |
| **In a series** | The SHOBS-P series file (.cvseries) holding this night: the one that holds most nights first, and *(+2 more)* when other series files hold it too. |
| **Size** | The night folder's size on disk. |

Select a night and the status bar gives its whole results and series line. Double-click a night (or select it and
press **Open night**) for its own page. **Show its folder** opens the night folder.

**Export CSV…** saves the nights shown (with your filters) as a spreadsheet file.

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
- **In a series**: every series file that holds the night (links), how many nights each holds, and the whole-series
  report and times-of-maximum file kept with the series.

**Night note**: type anything about the night (*Clear until midnight, then thin cloud from the west*) and press
**Save note**. It is kept in the night folder as `night_note.txt`, travels with the night, and **Find a star** searches
it. Empty the box and save to remove the note. **Save note** is greyed until you change the text.

**Rename Ouput to Output…** appears live only when the night's results folder is spelled *Ouput* (or *SHOBS-P Ouput*,
*Exotic Ouput*). It asks first, and only the folder's name changes. It is greyed with the reason when a folder of the
right name is already there. A SHOBS-P settings file that names the old folder keeps the old name.

**Reduce in SHOBS-P** is greyed: SHOBS-P opening a night from here comes in a later version (M6).

**← Catalogue** goes back to the list.

Where each result was **sent** (AAVSO, ExoFOP, ExoClock) and what is still pending is the next milestone, the ledger
(M4). The catalogue lists only what is on disk.

Previous: [9. Troubleshooting](09-troubleshooting.md) · Back to the [contents](README.md)
