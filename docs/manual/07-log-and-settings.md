# 7. The Ingest log and Settings

## The Ingest log page

Every ingest is listed, newest first: **When**, **Source**, **Files**, **Verified**, **Failed** (✖ when any did),
**Originals deleted** and how long it **Took**. Click one to see its rows underneath: each target night, dark set and
bias set, how many verified, its state and its folder. **Open this folder** opens the first folder that ingest filled.

Each folder that got frames also has an **ingest_log.txt**: when, from where, which SHOBS-DATA, how many verified, and
every file by name. It is appended to, never rewritten.

## The Settings page

- **Library folder**: where your frames go (chapter 3). Changing it affects only the next ingest; nothing already in
  the old library is moved.
- **Night folder names**: the style for new night folders (chapter 3).
- **Save** is greyed until something has changed (*Nothing has changed.*) and while a job runs.

---

Previous: [6. Deleting the originals](06-originals.md) · Next: [8. The busy bar, buttons and messages](08-messages.md)
