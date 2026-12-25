# 7. Ingest history and Settings

## Ingest history

**Ingest history…** on the Ingest page opens every ingest in its own window (until version 0.4.0 this was the Ingest
log page). It is grayed until there has been an ingest. Clicking it again brings the same window forward; **Close** or
Escape closes it, and it follows a new ingest while it is open.

![The Ingest history window](images/07-log.png)

Every ingest is listed, newest first: **When**, **Source**, **Files**, **Verified**, **Failed** (✖ when any did),
**Originals deleted** and how long it **Took**. Click one to see its rows underneath: each target night, dark set and
bias set, how many verified, its state and its folder, then each **Name fix** (how many lights, the name on them,
where they point, whether they were filed by pointing; for a name the camera cut short, *(the camera cut the name
short)* and whether it was filed under the whole name), from 1.4.0 each run of **Lights saved as flats** (how many
frames, the target, and whether they were filed as lights or kept as flats), any frame **Left on the source** because it was cut short
there, and from 1.2.0 each **Original kept** when the originals were deleted, with the reason (⚠ when the computer would not delete it or it was no longer on the source, no mark when
its library copy had been moved or the delete was stopped; a ✖ only on entries from 1.1.0 to 1.4.0, whose delete read
each file again, when a copy or original read differently), and whether that delete was stopped before the end (with how
many originals it did not reach: they are still on the source). A scan that found only cut-short frames is listed too (once, however often you scan it), so they are on
record. **Open this folder** opens the
first folder that ingest filled. The history file is rewritten whole or not at all when **Originals deleted** is
filled in, so a crash or a full disk at that moment can never empty it (1.1.0).

The check results (fixes, flats, darks) are in each night folder's `ingest_log.txt` as *check:* lines. If you
kept a new dark set out, or it did not verify, the dark check is done again before the log is written, so it says
what your library really has.

Each folder that got frames also has an **ingest_log.txt**: when, from where, which SHOBS-DATA, how many verified, and
every file by name. It is appended to, never rewritten.

## The Settings page

- **Library folder**: where your frames go (chapter 3). Changing it affects only the next ingest; nothing already in
  the old library is moved.
- **Night folder names**: the style for new night folders, and how every page names a night (chapter 3).
- **Local time at the telescope: UTC … hours** (1.1.0): empty (the usual) dates each night by the longitude in the
  frames. Type the site's standard-time UTC offset (*+13*, *-9.5*, *+5.75*; -12 to +14 in quarter hours) only where
  the date at the telescope is a day off that, near the date line, or when the capture program writes no longitude
  (chapter 3). It dates your own frames only: frames whose longitude is more than 3 hours of solar time from it
  (a MicroObservatory night, a friend's frames) keep their own longitude's night. A change takes effect at the next
  scan, and the Catalog reads the library again.
- **Flats** (not shown on the first-run Welcome page): *Flats go with lights within N focuser steps of their focus*
  (FOCUSPOS), as well as at their camera angle; 250 unless you change it. A whole number from 1 to 1,000,000 (*1,250*
  is fine). A change takes effect at the next scan. See *Choosing the flat focus window* below.
- **Quality check** (not shown on the first-run Welcome page): the limits the quality check uses (chapter 11). A
  change takes effect the next time you press **Run checks** or **Check again**; nights already checked keep their
  verdict until you check them again.

![The Settings page](images/07-settings.png)

  | Setting | Default | What it does |
  |---|---|---|
  | A frame is cloud-hit when its stars lose … mag | 0.5 | Against the night's clearest frames (0.5 mag is about 37% of the light). 0.05 to 5. |
  | Night is Marginal when cloud-hit frames pass … % | 20 | Below this, with nothing else wrong: Worth reducing. Whole number, 1 to 99. |
  | Night is Not worth reducing when cloud-hit frames pass … % | 80 | Must be bigger than the Marginal share. Whole number, 2 to 100. |
  | … or when usable frames are fewer than … frames | 3 | Usable: not cloud-hit, has stars, target on the frame, under the linear limit. 3 from 1.1.0 (it was 20, which called every short clear run not worth reducing): a 20 saved by an earlier version is put back to 3 once; a number you type later is kept. |
  | Note a gap between frames longer than … min | 10 | A plain note; a gap where the field turns is named the meridian flip. |
  | Note frames whose stars grow by more than … % | 30 | Star size against the night's typical. |
  | Note stars stretched more than … × round | 1.5 | Skipped when the stars are defocused donuts. |
  | Night is Marginal when the field drifts more than … px | 250 | 1.4.2. Stars near the edge may leave the frame. A meridian flip or a recenter is not drift. Whole number, 10 to 5,000. |
  | Linear limit for the target's peak | from the SHOBS-FLUX camera profile | Or **typed:** a number of ADU. With no FLUX profile for the frames' camera, the typed number is used; with none typed, the target's peak is listed but not judged. |

  **Restore QC defaults** puts the table's defaults back in the boxes and empties the typed linear limit (press
  **Save** to keep them). It is grayed when the boxes already hold the defaults (*These are the defaults.*).
- **Save** is grayed until something has changed (*Nothing has changed.*), while a job runs, while the flat focus
  window is not a whole number (*The flat focus window must be a whole number of steps, 1 or more.*), and while a
  quality-check box can't be used (*Each quality-check box needs a number.* · *The % boxes, frames and minutes need
  whole numbers.* · *The Marginal share box must be 1 to 99.* (and the like for each box) · *The Not worth reducing share
  must be bigger than the Marginal share.* · *The typed linear limit must be a whole number of ADU, 100 or more.* · *Type the linear
  limit (ADU), or choose the SHOBS-FLUX camera profile.*), and while the UTC offset box holds something else than an
  offset (*The UTC offset must be a number of hours from -12 to +14 (quarter hours: +5.75), or empty.*).

### Choosing the flat focus window

Flats correct dust, and dust shows up as donuts. A donut is the telescope's exit pupil seen through the speck, so its
size is about **the speck's height above the sensor ÷ the f-ratio**. Where the stars come to focus does not come into
it.

- **Dust that moves with the camera** (the camera's window, a filter in the camera or right in front of it): when
  you focus by moving the camera, as a focuser on the draw tube does, the speck stays the same height above the
  sensor, so its donuts look the same at any focus. For this dust the window hardly matters.
- **Dust on optics that stay put** (a field flattener or reducer on the telescope side of the focuser): focusing
  changes that surface's distance to the sensor, so the donuts grow or shrink with focus. A good window is the focus
  travel that changes them by about a tenth:

> window (steps) ≈ 0.10 × (distance from that surface to the sensor, in mm) × (focuser steps per mm)

The f-ratio drops out. Use the fixed surface **nearest** the sensor, since its donuts change the most. For example, a
reducer 55 mm in front of the sensor, with a focuser of 13,000 steps over 50 mm (260 steps per mm): 0.10 × 55 × 260 ≈
1,430 steps.

With nothing fixed in the light path (a camera window only, as at Shiloh Hill today), 250, the default, is simply on
the safe side: it keeps apart flat sets shot at a very different focus, which can also mean a different vignetting if
the focuser moves a mirror instead of the camera. A smaller window is always the safe side.

---

Previous: [6. Deleting the originals](06-originals.md) · Next: [8. The busy bar, buttons and messages](08-messages.md)
