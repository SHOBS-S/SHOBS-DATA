# 3. The first run: your library

The first time SHOBS-DATA starts it opens on the **Welcome** page. **Ingest**, **Quality check** and **Catalogue** are
greyed in the sidebar until you have chosen a library: there is nowhere to put frames yet.

## Choose the library folder

Your **library** is the folder SHOBS-DATA copies every night's frames into. It can be any drive or folder; SHOBS-DATA
never assumes one. At Shiloh Hill it is the whole data drive, `W:\`.

![The Welcome page on a fresh start](images/03-welcome.png)

1. Click **Browse…** beside **Library folder** and pick the folder (or type its path).
2. The line under it says what SHOBS-DATA found there, for example *Found Exoplanet, Variables and Discovery here.
   New nights go into them; nothing already here is moved or renamed.*
3. Choose how night folders are named (below).
4. Click **Use this library**. It is greyed, with the reason on hover, until the folder exists.

![The Welcome page with W:\ chosen](images/03-welcome-filled.png)

SHOBS-DATA then opens the **Ingest** page.

## What the library looks like

SHOBS-DATA keeps to one layout, the one SHOBS-P's pickers expect:

```
W:\
  Exoplanet\  TOI-2046b\  29Nov26\  Lights\   Flats\   ingest_log.txt
  Variables\  HD219134\   29Nov26\  Lights\   Flats\   ingest_log.txt
  Discovery\  NGC7789\    ...
  Darks\      120 Sec\  180 sec\  ...        (one folder per exposure)
  Bias\
  Unsorted\   29Nov26\  Flats\               (flats from a night with no lights)
```

- **Exoplanet, Variables, Discovery** (the *Work* folders) hold one folder per target, and in each target one folder per
  night. A night folder holds **Lights** and **Flats** (dark flats go with the flats, where SHOBS-P finds them).
- **Darks** and **Bias** sit at the top of the library, because every night and every kind of work uses them. Darks
  have one folder per exposure; a folder already there is used whatever its spelling (*120 Sec*, *180 sec*).
- Folders already in your library are used as they are. SHOBS-DATA adds to them; it never moves or renames anything.

## Night folder names

A **night** is the local date at the start of the night, noon to noon: the observing convention. Frames taken at 04:00
on 30 November belong to the night of 29 November. SHOBS-DATA works the local time out from the frame's time
(DATE-OBS, in UTC) and the site longitude in its header (SITELONG), so it is right anywhere in the world and is never
thrown by daylight saving time. A frame with no SITELONG (the ASIAIR writes it on lights only) uses the site of
the other frames in the source, and the computer's time zone only when none says. A frame whose DATE-OBS has a date
but no time (and no readable TIME-OBS or UT either) files under that date.

| Style | Looks like |
|---|---|
| The date the night starts (the default) | `29Nov26` |
| Both dates | `29-30Nov26` |
| ISO | `2026-11-29` |

If a folder for that night is already there, in any style (`29-30Nov26`, `17-18Oct 26`, `2026-11-29`), SHOBS-DATA uses
it. A folder holding someone else's data, such as `15Nov26 MOBS (Joanna)`, is left alone.

You can change the library and the style later on the **Settings** page (chapter 7).

---

Previous: [2. Installing and starting](02-installing.md) · Next: [4. Ingesting a night](04-ingest.md)
