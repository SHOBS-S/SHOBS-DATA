# 7. Ingest history and Settings

## Ingest history

**Ingest history…** on the Ingest page opens every ingest in its own window (until version 0.4.0 this was the Ingest
log page). It is greyed until there has been an ingest. Clicking it again brings the same window forward; **Close** or
Escape closes it, and it follows a new ingest while it is open.

Every ingest is listed, newest first: **When**, **Source**, **Files**, **Verified**, **Failed** (✖ when any did),
**Originals deleted** and how long it **Took**. Click one to see its rows underneath: each target night, dark set and
bias set, how many verified, its state and its folder, then each **Name fix** (how many lights, the name on them,
where they point, whether they were filed by pointing) and any frame **Left on the source** because it was cut short
there. A scan that found only cut-short frames is listed too (once, however often you scan it), so they are on
record. **Open this folder** opens the
first folder that ingest filled.

The check results (name fixes, flats, darks) are in each night folder's `ingest_log.txt` as *check:* lines. If you
kept a new dark set out, or it did not verify, the dark check is done again before the log is written, so it says
what your library really has.

Each folder that got frames also has an **ingest_log.txt**: when, from where, which SHOBS-DATA, how many verified, and
every file by name. It is appended to, never rewritten.

## The Settings page

- **Library folder**: where your frames go (chapter 3). Changing it affects only the next ingest; nothing already in
  the old library is moved.
- **Night folder names**: the style for new night folders (chapter 3).
- **Flats** (not shown on the first-run Welcome page): *Flats go with lights within N focuser steps of their focus*
  (FOCUSPOS), as well as at their camera angle; 250 unless you change it. A whole number from 1 to 1,000,000 (*1,250*
  is fine). A change takes effect at the next scan. See *Choosing the flat focus window* below.
- **Save** is greyed until something has changed (*Nothing has changed.*), while a job runs, and while the flat focus
  window is not a whole number (*The flat focus window must be a whole number of steps, 1 or more.*).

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
