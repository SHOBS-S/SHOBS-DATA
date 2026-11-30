# 8. The busy bar, buttons and messages

## The busy bar

Whenever SHOBS-DATA is working on something that takes more than a moment, a **green** bar moves back and forth at the
**lower left of the window**, on the navy status strip, with words saying what it is doing. It is the same busy bar as
in SHOBS-P, SHOBS-SCHED and SHOBS-FLUX. When a count is known, the words carry it; the bar itself never fills up.

| Job | The words say, for example |
|---|---|
| Reading a source | *Scanning E:\…*, *Reading headers: 120 of 506…*, *Reading the library: target 12 of 41…*, *Guessing the kind of work for BL Cam…* |
| Copying | *Copying and verifying: file 453 of 506 (TOI-2046 b, 29Nov26)…*, *Replacing the old darks set in W:\Darks\120 Sec…* |
| Deleting the originals | *Deleting the originals: 120 of 506…* |

## Buttons

Every button goes **darker and looks pushed in** while you press it, so you can see the click landed. A button that
cannot do anything right now is **greyed**; hover over it for the reason. SHOBS-DATA never lets you press a button
only to tell you off afterwards.

| Greyed button | Reasons (on hover) |
|---|---|
| Ingest, Ingest log (sidebar) | No library yet (first run). |
| Scan | *Choose your library first (Settings).* · *Pick the source first (Browse…).* · *That source folder is not there (is the SSD plugged in?).* |
| Copy and verify | *Pick the source first…* · *There is nothing to copy from this source.* · *Not enough room in the library: it needs … and … is free.* · *The library … cannot be reached.* · *Done. Scan again to copy more.* |
| Cancel | *Nothing is running.* |
| Use this library / Save | *Pick the library folder first.* · *That folder does not exist…* · *Nothing has changed.* |
| Any of them | *Wait for the running job to finish.* |

## Messages

✔ means done, ⚠ means look at this, ✖ means something did not work and needs you. Plain lines are just information.

| Message | What it means, and what to do |
|---|---|
| *Ready: 5 rows found. Check the table, then press Copy and verify.* | The scan worked. Check the **Goes to** folders and each new target's **Work**. |
| *Preview and live-stack folders are not copied: Preview.* | Information only. |
| *… is new to the library: Variables (a VSX star). Click its Work to change it.* | A new target and its Work guess (chapter 4). |
| *VSX did not answer, so this is only a guess* | No internet or VSX was busy: the target went to Discovery. Change its Work if that is wrong. |
| ⚠ *N FITS files could not be read and will not be copied* | Damaged or cut-short files in the source. They stay in the source. |
| ⚠ *N frames have no DATE-OBS, so they go to an Undated night folder.* | The capture program did not write the time. |
| ⚠ *Its flats are at another camera angle than its lights.* | The night's only flats do not match its lights' ROTATOR. Check before using them. |
| ⚠ *This set mixes gains / temperatures / binnings.* | A dark or bias set that is not one setup (chapter 5). |
| ✖ *The source is inside the library.* | Pick the SSD or capture folder instead. |
| ✔ *Done: all N files copied and verified (…).* | Everything is in the library and proven. |
| ✖ *N files did not verify; M did.* | The failed ones are listed under the table with the reason; their originals stay. |
| ✖ *name: pixel data cut short (… of … bytes)* | The original itself is cut short (or the copy was): look at the original. |
| ✖ *name: a different file with this name is already there (left as it is)* | Nothing was overwritten. Look at both files. |
| ✖ *… old set not replaced* | The old dark or bias set could not be moved to the Recycle Bin; the new set waits in the `_staging_SHOBS-DATA` folder inside it. |
| *Called off: N files copied and verified before the stop; nothing half-copied was left.* | **Cancel** stopped it; the frames already done are in the library. |
| ✔ *Deleted the N originals from the source.* | Chapter 6. |
| ✖ *Something went wrong: … Details are in …data.log.* | A fault in SHOBS-DATA: please send `data.log` (chapter 9). |

---

Previous: [7. The Ingest log and Settings](07-log-and-settings.md) · Next: [9. Troubleshooting](09-troubleshooting.md)
