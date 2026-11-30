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
- **Save** is greyed until something has changed (*Nothing has changed.*) and while a job runs.

---

Previous: [6. Deleting the originals](06-originals.md) · Next: [8. The busy bar, buttons and messages](08-messages.md)
