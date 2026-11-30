# 7. The Ingest log and Settings

## The Ingest log page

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
- **Flats**: *Flats go with lights within N focuser steps* (FOCUSPOS) of their focus, as well as at their camera
  angle; 250 unless you change it. A whole number, 1 or more. A change takes effect at the next scan.

### Choosing the flat focus window

Flats correct dust, and dust shows up as donuts: the shadow of a speck on a surface in front of the sensor (a camera
window, a filter, a field flattener or reducer). A donut's size is that surface's distance from where the light comes
to focus, divided by the f-ratio. Focusing moves the focus point by a small distance compared with how far the dusty
surface sits from the sensor, so the donuts change only a little with focus; how much is set by the ratio of the two
distances, and **the f-ratio drops out**.

A good window is the focus travel that changes the donuts by about **a tenth**:

> window (steps) ≈ 0.10 × (distance from the nearest dusty surface to the sensor, in mm) × (focuser steps per mm)

Use the surface **nearest** the sensor, since its donuts change the most. For example, a camera window 10 mm above the
sensor, with a focuser of 13,000 steps over 50 mm (260 steps per mm): 0.10 × 10 × 260 ≈ 260, so 250. A filter or
reducer farther up the light path changes its donuts less, so the camera window still decides. If the focuser moves
the mirror instead of the camera, vignetting can change with focus too: a smaller window is the safe side.
- **Save** is greyed until something has changed (*Nothing has changed.*) and while a job runs.

---

Previous: [6. Deleting the originals](06-originals.md) · Next: [8. The busy bar, buttons and messages](08-messages.md)
