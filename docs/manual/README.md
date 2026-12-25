# SHOBS-DATA User's Manual (version 1.4.2)

**Shiloh Hill Observatory Data Ingest and Library (SHOBS-DATA)**
*Brings each night's frames into your library, every copy proven against its original.*

> 1.4.2 edition, December 2026: Las Cumbres Observatory (LCO) frames come in like any other (chapter 4, *A Las Cumbres
> Observatory run*), the Quality check watches for a drifting field and no longer judges stars through cloud (chapter 11),
> and the dark check tells cameras apart (chapter 4, *Darks*). 1.4.1 gave: deleting the originals takes seconds (nothing is read again first; chapter 6 says what
> is checked, and when), the Quality check page says when the library is still being read (chapter 11), and nights in an *MC* or *MM* camera
> folder are listed under their star (chapter 10). Darks that light got into are found by their level (chapter 4,
> *Light in the darks*). 1.4.0 gave:
> lights the camera saved as flats (the ASIAIR left in Flat mode) are found and filed
> as lights, flat sets split by exposure, and **Name fixes…** is now **Fixes…** (chapter 4, *The checks*). 1.3.0 gave
> the **Sky map** page (chapter 12), where every night pointed on a chart of the whole sky. 1.2.0 gave the originals deleted in the background, names the camera cut short filed under the
> whole name, and clearer Quality check labels (chapter 1 lists them). 1.1.0 gave the four-app review's fixes (safer
> darks, bias and originals; the Quality check grouped by night or target; plain verdict words; night names everywhere
> and a site clock; the shared setup and start files), SHOBS-SCHED finding a night's lights in your library, and a
> glossary. 1.0.1 gave the citation SHOBS-DATA's Zenodo DOI (chapter 14). 1.0.0 was the first release. Six milestones:
> M6 (SHOBS-P and SHOBS-FLUX read your library and the quality check), M5 (the quality check of a night's frames
> before you reduce them), M4 (the ledger of where each night's results went), M3 (the catalog of every night in your
> library), M2 (fixing what the capture got wrong) and M1 (verified ingest). Written for SHOBS-DATA 1.4.2 and checked
> against the program. Each chapter is its own file in this folder; this page is the table of contents.

## Part 1: Getting started

1. **[What SHOBS-DATA is](01-what-it-is.md)**: what it does today and what comes later, the library it builds, how
   it works beside SHOBS-P, SHOBS-SCHED and SHOBS-FLUX.
2. **[Installing and starting](02-installing.md)**: Python, **Create shortcuts.bat**, the self-test, the Mac and Linux
   start files.
3. **[The first run: your library](03-first-run.md)**: choosing the library folder, the night-folder names, what the
   library looks like.

## Part 2: Ingesting

4. **[Ingesting a night](04-ingest.md)**: the source, the table, where each frame goes and why, changing a target's
   **Work**, the **Checks** (lights filed by where they point and **Fixes…**, flats by focus, the dark check),
   **Copy and verify**, what "verified" means.
5. **[Darks and bias: replacing a set](05-darks-and-bias.md)**: the Darks and Bias folders, the question before a new
   set replaces an old one, the Recycle Bin.
6. **[Deleting the originals](06-originals.md)**: the question after a verified ingest, what is and is not deleted.
7. **[Ingest history and Settings](07-log-and-settings.md)**: every ingest listed, the log in each night folder, the
   Settings page.

## Part 3: Reference

8. **[The busy bar, buttons and messages](08-messages.md)**: the busy bar, grayed buttons and their reasons, every
   message and what to do about it.
9. **[Troubleshooting](09-troubleshooting.md)**: the self-test log, `data.log`, a frame that will not verify, a target
   that went to the wrong folder, starting afresh.

## Part 4: Your library

10. **[The Catalog](10-catalogue.md)**: every night in your library, grouped by night or by target, finding a star,
    a night's own page, night notes, the series that hold each night, links that show where each file is, and the
    **ledger**: where each night's results went and what is still pending.
11. **[The quality check](11-quality-check.md)**: checking a night's frames before you reduce them: clouds, the sky,
    star size and shape, the target and gaps; the verdicts; what each check does; checking a folder outside the
    library.
12. **[The Sky map](12-sky-map.md)**: where every night pointed, on a chart of the whole sky: a dot for each target,
    each night's true-size field when you zoom in (placed by plate solve or by the mount), finding and coloring, a
    target's nights, the faint stars fetched once.
13. **[With SHOBS-P, SHOBS-SCHED and SHOBS-FLUX](13-with-shobs-p-and-flux.md)**: what the other programs read from
    SHOBS-DATA (the library folder, each night's quality check, a target's night for SHOBS-SCHED), what they do with
    it, and what stays the same without SHOBS-DATA.

## Part 5: About

14. **[Credits, citing and new versions](14-credits-and-new-versions.md)**: the Credits and sources page, how to cite
    SHOBS-DATA, and the new-version check.
15. **[Words used in this manual](15-glossary.md)**: the words SHOBS-DATA uses, in one place.
