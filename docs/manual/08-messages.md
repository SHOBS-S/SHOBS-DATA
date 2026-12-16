# 8. The busy bar, buttons and messages

## The busy bar

Whenever SHOBS-DATA is working on something that takes more than a moment, a **green** bar moves back and forth at the
**lower left of the window**, on the navy status strip, with words saying what it is doing. It is the same busy bar as
in SHOBS-P, SHOBS-SCHED and SHOBS-FLUX. When a count is known, the words carry it; the bar itself never fills up.
When two jobs run at once (from 1.2.0, the delete of the originals beside a check or a library read), both jobs'
words show, oldest first, one under the other, each after a bullet (•), and they never take more than about half
the strip (also after you make the window smaller), so the status
line beside them stays readable.

| Job | The words say, for example |
|---|---|
| Reading a source | *Scanning E:\…*, *Reading headers: 120 of 506…*, *Reading the library: target 12 of 41…*, *Guessing the kind of work for BL Cam…*, *Comparing the darks with the library: 12 of 50…* |
| Copying | *Copying and verifying: file 453 of 506 (TOI-2046 b, 29Nov26)…*, *Replacing the old darks set in W:\Darks\120 Sec…* |
| Deleting the originals | *Checking each copy again and deleting the originals: 120 of 506…* |
| Merging cut-name folders | *Merging the folders: file 12 of 40…* |
| Sky map (1.3.0) | *Fetching the faint-star catalog (13.5 MB, once for this PC)…*, then *Fetching the faint-star catalog: 6.2 of 13.5 MB…* (chapter 12) |
| Quality check | *Checking 2Dec26 · HD219134: listing its frames…*, *…: frame 61 of 210…*, *…: matching the stars across the night…*, *…: saving the results…* (with *(1 of 3)* when several nights are checked) · *Reading the quality results: 1 of 120…* (when the page opens) · *Looking for light frames in …* (Add a folder…) |

## Buttons

Every button goes **darker and looks pushed in** while you press it, so you can see the click landed. A button that
cannot do anything right now is **grayed**; hover over it for the reason. SHOBS-DATA never lets you press a button
only to tell you off afterwards.

| Grayed button | Reasons (on hover) |
|---|---|
| Ingest, Quality check, Catalog (sidebar) | *Choose your library first (Settings).* |
| Ingest history… (Ingest) | *No ingests yet: every Copy and verify is listed here.* |
| The other pages (sidebar), while a job runs | *Wait for the running job to finish.* (not while the Catalog reads the library: you can move between pages then; the page that started the job can always be gone back to) · 1.2.0: not while the originals are deleted either (that runs in the background), and the Ingest page stays in reach then, so its Cancel can stop the delete |
| Browse…, Zip…, Scan, Copy and verify, Save (Settings), Merge cut-name folders…, while the originals are deleted | *Wait: the originals are still being deleted (the busy bar shows how far).* (1.2.0: the delete runs in the background; Cancel on the Ingest page stops it between files) |
| Scan | *Choose your library first (Settings).* · *Looking at the library…* · *The library … cannot be reached (is its drive plugged in?). Scan once it is there: …* · *Pick the source first (Browse…).* · *That source folder is not there (is the drive or camera plugged in?).* · *That zip is not there.* · *That folder is inside the library (Variables). Pick the SSD or capture folder.* · *That is the library itself. Pick the SSD or capture folder.* · *That is the ASIAIR's own … folder, which it needs: SHOBS-DATA never copies or deletes it. …* |
| Copy and verify | *Pick the source first…* · *There is nothing to copy from this source.* · *Every row is unticked: tick the rows to copy.* · *The scan was called off: press Scan to read the source again.* · *Not enough room in the library: it needs … and … is free.* · *The library … cannot be reached.* · *Looking at the library…* · *Done. Scan again to copy more.* |
| Open the library | *Choose your library first (Settings).* · *Looking for the library…* · *The library folder is not there (Settings).* |
| Cancel | *Nothing is running.* · *Nothing of this page's is running.* (another page's job, such as the Catalog's library read: it is not Ingest's to stop; a scan, a copy, a merge and the delete of the originals are Ingest's own) |
| Merge cut-name folders… (shown under the notes only when the scan found a cut-name folder beside its whole name's) | *No folder of a cut name beside its whole name's in this scan.* · *Done. Scan again first: the library changed with the copy.* · *Wait for the running job to finish.* |
| Fixes… | *No fixes in this scan: every light points where its OBJECT name says, and no flat looks like a light.* · *Done. Scan again to see the next source's fixes.* · *Wait for the running job to finish.* |
| Use this library / Save | *Pick the library folder first.* · *That folder does not exist…* · *Nothing has changed.* · *The flat focus window must be a whole number of steps, 1 or more.* · *The UTC offset must be a number of hours from -12 to +14 (quarter hours: +5.75), or empty.* · the quality-check box reasons (chapter 7) |
| Restore QC defaults (Settings) | *These are the defaults.* |
| Run checks (Quality check) | *Tick the nights to check first.* · *The ticked nights are checked already: select them and press Check again.* · *The ticked nights are hidden: set Show to All nights.* · *Its results file was written by a newer SHOBS-DATA (or another program), so it is left as it is.* · *Its Lights folder is not there any more (is the drive connected?).* · *Wait for the running job to finish.* |
| Check again (Quality check) | *Select the nights to check again.* · *Not checked yet: tick them and press Run checks.* · *Its results file was written by a newer SHOBS-DATA (or another program), so it is left as it is.* · *Its Lights folder is not there any more (is the drive connected?).* · *Wait for the running job to finish.* |
| Take off the list (Quality check) | *Select a folder you added (one marked not in the library).* · *Wait for the running job to finish.* |
| Check again (Quality check), while a drive is asked | *Looking for that folder…* |
| Stop (Quality check) | *Nothing is being checked.* |
| Add a folder… (Quality check) | *Wait for the running job to finish.* |
| Open this folder (Ingest history) | *Select an ingest above.* · *Looking for its folders…* · *Select an ingest above. (None of its folders is there any more.)* |
| Read the library again (Catalog) | *Choose your library first (Settings).* · *Wait for the running job to finish.* |
| Export CSV… (Catalog) | *Nothing to export: no nights shown.* |
| Open night (Catalog) | *Select a night in the list (a row under a heading).* |
| Show its folder (Catalog) | *Select a night in the list (or, grouped by target, a star's heading).* |
| Save note (a night's page) | *The note is saved (type to change it).* |
| Rename … to … (a night's page) | *Nothing to rename: no results folder of this night is spelled Ouput.* · *There is already a folder named Output beside it.* · *Ouput is not there any more (read the library again).* · *Wait for the running job to finish.* |
| Mark pending as sent… (Catalog) | *Select a night (or a heading, for all its nights).* · *Nothing pending here: every result is marked sent or not planned (or there are none).* · *Nothing pending that can be marked: the ledger file of … can't be read (see its page).* · *Wait for the running job to finish.* |
| Mark sent… (a night's ledger) | *Select one or more rows in the ledger.* · *The night's ledger file can't be read, so it is left as it is: … Fix or rename it, then read the library again.* |
| Not planned, Pending again (a night's ledger) | *Select one or more rows in the ledger.* · *It is not planned already.* / *They are pending already.* (and the like) · the ledger-file reason above |
| Add a row… (a night's ledger) | the ledger-file reason above |
| Remove row (a night's ledger) | *Select a row you added (or one whose file is gone).* · *A result still in Output can't be removed (it would only come back): mark it Not planned instead.* · the ledger-file reason above |
| Mark sent / Add the row (the ledger's window) | *Give the row a name (what was sent, e.g. Times of maximum).* · *'…' is not a date: type it like 2Dec26 or 2026-12-02, or leave it empty.* · *That date is still to come: type the day it was sent.* |
| Any of them | *Wait for the running job to finish.* · *Looking for that folder…* (for a second or two after you type a path: SHOBS-DATA looks at drives away from the window so a sleeping drive never freezes it) |

## Messages

✔ means done, ⚠ means look at this, ✖ means something did not work and needs you. Plain lines are just information.

| Message | What it means, and what to do |
|---|---|
| *Ready: 2 targets, 1 dark set and 1 bias set found. Check the table, then press Copy and verify.* | The scan worked. Check the **Goes to** folders and each new target's **Work**. With M2 it may add *⚠ 2 to look at (notes below).* and *Fixes: 12 frames.* |
| *Preview and live-stack folders are not copied: Preview.* | Information only. |
| *The ASIAIR's own folders are left alone (not copied, never deleted): the guide camera's dark library (GuidingDarkLibrary).* | Information only: the ASIAIR needs its guide-camera darks, so SHOBS-DATA never touches them. |
| *N files in unticked rows stay on the source, untouched; scan again to copy them later.* | You unticked rows (chapter 4, *Choosing the rows to copy*). |
| *No FITS frames to copy in E:\  (ASISSD).* | The source holds no frames to bring in (only Preview or Live ones, or nothing). |
| *… is new to the library: Variables (a VSX star). Click its Work to change it.* | A new target and its Work guess (chapter 4). |
| *Catalog: 95 nights, 120 target-nights (98 reduced). Library read 2 s ago.* | The Catalog's count. With a filter on: *showing …*. |
| ⚠ *In a folder named Ouput, not Output: …* (Catalog) | The night's results folder is misspelled. Open the night and use **Rename Ouput to Output…**, or leave it: the results are still listed. |
| ⚠ *'tuesday' is not a date: type it like 1Dec26 or 2026-12-01.* | A Nights from / to box. The list ignores that box until it is a date. |
| *Their headers say IMAGETYP 'Flat'; their names and folder say Light, so they are listed as lights.* (a night's page) | Information: the capture wrote the wrong frame type. |
| ⚠ *These lights run from the night of 19Oct26 to the night of 24Oct26: more than one night in one folder…* (a night's page) | Move each night's frames into its own night folder, then **Read the library again**. |
| ✖ *W:\ is not there (is the drive connected?).* (Catalog) | Connect or wake the drive, then **Read the library again**. |
| *Save the note?* (leaving a night) | The note was changed but not saved. **Save note** (Enter) keeps it; **Don't save** drops the change. |
| *Showing … in the file manager.* / ⚠ *… is not there any more: read the library again.* | A link was clicked. If the file or folder was moved since the library was read, read it again. |
| ✖ *Could not read the library: …* / ✖ *Could not save the note in …* / ✖ *Could not rename …* | The drive did not answer or a file is locked. Details are in `data.log` (chapter 9). |
| *VSX did not answer, so this is only a guess* | No internet or VSX was busy: the target went to Discovery. Change its Work if that is wrong. |
| ⚠ *N FITS files could not be read and will not be copied* | Damaged files in the source (not FITS at all). They stay in the source. |
| ⚠ *N FITS files with no frame type (IMAGETYP) are not copied* | The capture program did not say what they are. They stay in the source. |
| *N frames share a file name with another frame going to the same folder, or with a different file already there: both are kept, the new one as "name (2).fit".* | Two capture runs numbered from 0001, or the night came in from two sources: the new one is saved as *name (2).fit*. |
| *Calling off the scan…* · *Scan called off.* | **Cancel** during a scan. Scan again when you are ready. |
| *Checked 2 nights. 2Dec26 · HD219134: Marginal, …* (Quality check) | The check finished; the verdicts are in the list. With *Left out (its Lights folder is not there): …* when a ticked night's folder was missing. |
| *Stopped after 1 of 3 nights: …* / *Stopped after 0 of 3 nights: nothing was saved.* (Quality check; with *Stopped after …* in front of a ✖ line when a night also could not be checked) | **Stop** was pressed. Nights finished before Stop keep their results. |
| ✖ *1 night not checked: 2Dec26 · HD219134: its Lights folder is not there (nothing was saved).* | The drive is not connected, or the folder moved. Any earlier result stays as it was. |
| ✖ *1 night not checked: …: 120 of 210 frames could not be read (nothing was saved).* · *…: no light frames were found (nothing was saved).* | The frames are damaged, or the drive dropped out while reading. Any earlier result stays as it was. |
| ✖ *1 night not checked: …: SciPy is not installed in SHOBS-DATA's Python, and the check needs it: run 'Run self-test.bat' in the program's folder, which installs what is missing (nothing was saved).* | SHOBS-DATA's Python was set up for an earlier version. Run **Run self-test.bat** in the SHOBS-DATA folder once; it adds what is missing. |
| ✖ *1 night not checked: …: the results could not be saved: …* | The night folder could not be written (a read-only drive, say): make it writable and check the night again. |
| ✖ *N nights not checked: …. Every night not checked is listed in the window that opened.* (Quality check) | More than one night could not be checked: the **Nights not checked** window lists each with its reason. Nothing was saved for them; any earlier result stays as it was. |
| *Take it off the list?* / *Take them off the list?* (Take off the list, for added folders with a saved result) | **Take off, keep the result** (adding the folder again brings the verdict back), **Take off and delete the result**, or **Cancel** (Escape). The folder itself is never touched. |
| *Not checked (its results file can't be read)* / *(… is not one SHOBS-DATA wrote)* / *(… was written by a newer SHOBS-DATA)* / *(… has no verdict)* (the Quality list) | A damaged results file of SHOBS-DATA's own (can't be read, no verdict) is replaced when the night is checked. One a newer SHOBS-DATA or another program wrote is left as it is: update SHOBS-DATA, or move that file away. |
| *Reading…* (the Quality column, while the results are read) · *Reading its results…* · *Pick a night on the left.* · *No nights with lights in the library yet (or the library is still being read).* · *Not checked yet: tick it and press Run checks.* · *Not checked yet: tick it and press Run checks. (Its results file can't be read: it is replaced when the night is checked.)* · *Not checked here: its results file was written by a newer SHOBS-DATA, so it is left as it is.* · *Not enough dated frames to plot.* (the Quality page's right side) | Information only. |
| Notes on a checked night: *The light stepped down … at the meridian flip …* · *Before the meridian flip … the light was … fainter than after it: …* · *The field was recentered … and the light stepped down …* · *Before the field was recentered … the light was … fainter than after it: …* · (with a ⚠, because they need you: *⚠ The target is off the frame on N frames.* · *⚠ The target is at or over the linear limit on N frames.*; chapter 11) · *N frames with no plate solution (WCS): not judged for clouds.* · *N frames with stars but none of the night's (another field, or few stars in its filter): not judged for clouds.* · *N frames with no exposure time (EXPTIME): not judged for clouds.* · *N frames in a filter with too few frames at that pointing to judge: not judged for clouds.* · *N frames shot on one side of the meridian flip, too few there to judge: not judged for clouds.* · *N frames shot at a pointing of their own (before or after a recenter), too few there to judge: not judged for clouds.* (1.2.0: a one-filter night; each short group is named for what it is, both in one note when a night has both, with *(in 2 places)* when there are several) · *The frames span more than two days: is more than one night in this folder?* · *Stars grew on …* · *Stretched stars on …* · (frames with no plate solution:) *The target may sit near or past the frames' edge: …* · *The target may be off the frames: …* · *With no plate solution (WCS) in the frames, the target's place on them can't be checked: …* · *N files could not be read: …* | Plain notes: worth knowing, not a reason to skip the night (chapter 11); the two ⚠ notes need you: check the pointing, or shorten the exposure next time. |
| *Checked already: select it and press Check again to check it again.* · *Those nights are checked already: select them and press Check again.* · *Their results files were written by a newer SHOBS-DATA (or another program), so they are left as they are.* (a checked night's box, Quality check) | A checked night's box does not tick: select it and press **Check again** (chapter 11). A night whose results file a newer SHOBS-DATA wrote is left as it is. |
| *No night under this heading is waiting to be checked.* (a heading's box, Quality check) | Every night under it is checked already (or its results are still being read): select them and press **Check again**. |
| Target brightness: *SHOBS-FLUX has no camera profile for …* · *the SHOBS-FLUX profile for … was written by a newer SHOBS-FLUX (the file is fine: update SHOBS-DATA to read it)* · *… could not be read (damaged: open it in SHOBS-FLUX)* · *… has no linear limit yet* (a night's checks) | Where the linear limit came from, or why there is none: the target's peak is then listed but not judged (or judged against the number typed in Settings). Update SHOBS-DATA, open the profile in SHOBS-FLUX, or measure the linear limit there. |
| ✖ *The check stopped: …* | Something went wrong reading the frames. Details are in `data.log` (chapter 9). |
| *That folder is in your library: it is in the list already…* (Add a folder…) | Library nights are listed already; read the library again if the night is new. |
| *No light frames in … or its Lights folder.* (Add a folder…) | Pick the night's folder or its Lights folder (a folder of only flats, darks or bias has none). |
| *The library is inside this source: its folders were left out.* | Information only. |
| *…: Its flats are from the night of 14Nov26 (no lights that night).* | Dawn or daytime flats joined the night next to them (chapter 4). |
| ⚠ *N frames with no DATE-OBS go to an Undated night folder.* | The capture program did not write the time. |
| ⚠ *Its flats are at another camera angle than its lights.* | The night's only flats do not match its lights' ROTATOR. Check before using them. |
| ⚠ *This set mixes gains / temperatures / binnings.* | A dark or bias set that is not one setup (chapter 5). |
| *N lights named for one target but pointing at another are filed by where they point (Fixes… to see or undo).* | Chapter 4, *The checks*. Look at **Fixes…** if you want to file any of them by their name. |
| *…: N lights named … were shot here, more than 1° from the … lights just before (the ASIAIR kept the last target's name), so they are filed with … (OBJECT fixed in the library copy, the old name kept as ORIGOBJ).* | The same, on the target's row. |
| *…: N lights named … (the camera cut the name short) are filed with …; OBJECT set to the whole name in the library copies, the cut name kept as ORIGOBJ.* · *N lights with a name the camera cut short are filed under the whole name (Fixes… to see or undo).* | 1.2.0: the ASIAIR cut a long name short at 20 characters (chapter 4, *The checks*). Untick it in **Fixes…** to keep the cut name. |
| *N frames labeled Flat look like lights of … (1.6 h of dark sky with stars, 0.75 s): filed as lights (Fixes… to see or undo).* · *…: N frames labeled Flat are filed as lights of … (the camera was left in Flat mode); IMAGETYP set to Light in the library copies, the type as shot kept as ORIGTYPE; the file name Flat_… made Light_…; OBJECT set to ….* | 1.4.0: the ASIAIR was left in Flat mode and every sign says these are lights (chapter 4, *Lights saved as flats*). Untick the run in **Fixes…** to keep them as flats. |
| ⚠ *N frames labeled Flat may be lights of … (…), but not every sign agrees, so they stay flats: Fixes… to file them as lights.* · ⚠ *…, but its picture can't confirm it, so they stay flats: …* | 1.4.0: some signs say lights, some do not (a short run), or the picture is all that is missing (dark but no stars: clouds; or it could not be read). Look at the signs in **Fixes…** and tick the run if they are lights. |
| *N frames labeled Flat look like lights of … (…), but stay flats as unticked in Fixes….* | 1.4.0: you unticked the run. Nothing to do. |
| *… at RA … Dec … (no known target there)* | 1.4.0: lights saved as flats point at no target in your library or the source; the run is filed as one new target named by where it starts (*RA 120.00 Dec +20.00*). Change its Work if you like, and rename the folder by hand later. |
| ⚠ *Your library has a folder named with a name the camera cut short, …, beside the folder of the whole name, …. Merge cut-name folders… moves its nights into the whole name's folder, …* · ⚠ *N lights now filed under the whole name are already in … under the cut name … (from an earlier ingest, …). Merge cut-name folders… moves that folder's nights into the whole name's folder (scan again after it), or remove the copies by hand.* | 1.2.0: a night filed under the cut name before 1.2.0 (chapter 4, *A leftover cut-name folder*). Press **Merge cut-name folders…**, then scan again. |
| *Merge the cut-name folders?* | **Merge** moves every file from the cut-name folder into the whole name's folder; **Cancel** (Escape) changes nothing. A file of the same name already there is never overwritten. |
| ✔ *Merged: N files moved into the whole name's folder. Scan again.* · ⚠ *Merged: N files moved; K files stayed in the cut-name folder (K: a file of that name was already there; …: a file stands where its night folder would go; …: the folders are on different drives; …: it could not be moved). Scan again.* · ⚠ *Merging stopped: … (…: stopped before it was reached). Scan again.* · ✖ *Merging stopped: …* | Chapter 4. The **Not moved** window lists each file that stayed, with the reason. Scan again either way: the library changed. |
| ⚠ *Your library has a folder named with a name the camera cut short, …, beside the folder of the whole name, …, on another drive. SHOBS-DATA moves files only within one drive: move its nights into the whole name's folder by hand.* | 1.2.0 (chapter 4): the button is not offered for it. |
| *N lights with a name the camera cut short are already in the whole name's folder with the name as shot (an earlier ingest with the fix unticked, a merged night, or a CHECKSUM card), so the fix is left off for them and the copy finds them there (Fixes… shows them).* | 1.2.0: a source scanned again after an ingest with the fix unticked, a merge or a CHECKSUM card (chapter 4); they are a grayed row in **Fixes…**. Nothing to do. |
| *N lights with a name the camera cut short are already in the whole name's folder under the whole name (an earlier ingest with the fix on), so the fix stays on for them and the copy finds them there (Fixes… shows them).* | 1.2.0: you unticked the fix for lights the library already has under the whole name (chapter 4); they are a grayed, ticked row in **Fixes…**. Nothing to do. |
| *N lights filed by their pointing are already in the library with the target they were shot at (an earlier ingest with the fix on), so the fix stays on for them and the copy finds them there (Fixes… shows them).* | 1.2.0: you unticked the fix for lights carried onto another target's run that the library already has with that target (chapter 4); they are a grayed, ticked row in **Fixes…**, so the same exposures are not filed again under the old name. Nothing to do. |
| ⚠ *N lights now filed under the whole name are already in … under the cut name … (from an earlier ingest, the same exposures: …). Compare them and remove those copies by hand.* | 1.2.0: the same, where no merge is offered (the cut-name folder holds only those copies, or is on another drive). |
| ⚠ *Your library's folder of a name the camera cut short, …, holds only files that are already in the folder of the whole name, … (the same night under both names). Compare them and remove the cut-name folder's copies by hand.* | 1.2.0: nothing is left for a merge to move (chapter 4); the button is not offered for it. |
| ⚠ *Your library's folder of a name the camera cut short, …, cannot be merged whole into the folder of the whole name, …: a file stands where a folder would go (…). Move or rename that file, then scan again.* | 1.2.0: a file (not a folder) in the whole name's folder has a night's name, so that night cannot be moved there (chapter 4). The cut-name folder holds that night's only copy: keep it. |
| ⚠ *N lights named … at the start of the night were shot …° from where … is shot later that night (or your library has it), with no known target there: …* | Chapter 4, *The checks*: the night's first lights may carry the last session's name. Check them before reducing. |
| *The zip was unpacked into SHOBS-DATA's working folder to be read; the zip itself is never changed or deleted.* | A MicroObservatory zip (chapter 4). After the copy the status line adds *The zip is kept as it is.* |
| ✖ *The zip could not be unpacked (…).* | The zip is damaged or not a zip: download it again. With *not enough room to unpack it in …*: free space on that drive (the zip needs about its own size again). |
| *N frames are the same exposure as another file of the same name beside them (e.g. X.FITS and X.FITS.gz), so only one copy goes in: …* | A delivery partly unpacked already. Nothing to do. |
| *Its N MicroObservatory darks go with this night (its Darks folder), not to your library's Darks.* · *✔ The 60 s lights calibrate with the N MicroObservatory darks delivered with them.* | A MOBS night keeps its own darks (chapter 4). |
| ⚠ *No MicroObservatory darks came with the 60 s lights, and your own darks are from another camera. Ask for the night's darks before reducing it.* | The delivery had no darks folder. |
| *…: N lights named … were shot here, the night's first lights, still under the last session's name; your library has … elsewhere, so they are filed with …* | The night started under the last session's name on a target your library knows (chapter 4). |
| ⚠ *N lights named … were shot more than 1° (up to …°) from where … was shot before (or your library has it), within the hour, with no known target there: …* | A carried name, or a second field or mosaic: they stay under their name. Check them, and move them by hand if they are another target. |
| ⚠ *N lights named … were shot at …'s place, …° from where … is otherwise; nothing showed which name is right, …* | Look at those lights: if they are the other target, move them by hand. |
| *… (OBJECT left as shot: a CHECKSUM card, or a name a header card cannot hold whole; SHOBS-P will show the old name for it).* | Filed by pointing, but copied byte for byte. Type the right Star ID in SHOBS-P when you reduce it (chapter 4). |
| ⚠ *N lights now filed by their pointing are already in … under … (from an earlier ingest, the same exposures: …). …* | An earlier ingest (0.1.0, or with the fix unticked) put them under the wrong name. That copy is left as it is: remove it by hand so that target's reduction does not use the wrong frames. |
| ✖ *The source could not be read again, so the fixes are as they were: …* | You changed **Fixes…** but the source is not there now (the drive unplugged?). Plug it back in and untick again. |
| ⚠ *N files are cut short on the source itself, so no copy can be whole: …* | The capture did not finish writing them. They stay on the source and are listed in Ingest history (on the Ingest page; *Left on the source*). |
| ⚠ *Done: N files copied and verified (…); M files cut short on the source could not be copied (see below).* | Everything else is in the library and proven; the cut-short ones never could be. |
| ⚠ *Nothing to calibrate the 180 s lights right: …* | No darks at that gain and offset, or none to scale and no bias. Shoot or ingest a matching set before reducing the night. |
| *The 120 s lights are at -5 °C; the library 120 s darks are at -10 °C.* | Information: the darks are a few degrees off. |
| ⚠ *Its flats are at another focus than its lights (more than 250 steps).* | The night's only flats at that angle were shot at another focus: check before using them. |
| *Flats of 29Nov26: … at focus 3,000 and … at focus 3,600; each set went with the lights within 250 steps of its focus.* | One night's flats were split by focus. |
| *No lights that night, and N flats at focus … are more than 250 steps from … (its lights are at …). Kept in Unsorted.* | Dawn flats kept in Unsorted, not given to the wrong target. |
| *The flats of … at focus … are more than 250 steps from these lights, so they were not used (kept in Unsorted).* | The same, on the target's row. |
| *Its lights have no exposure time in the header (EXPTIME), so the darks could not be checked.* | Information: check the darks yourself. |
| *No flats for this night in this source.* | Information: bring the night's flats in with another source, or reduce without. |
| *Already calibrated (…), so not filed as raw frames: kept in Unsorted.* | Pre-calibrated frames (chapter 4). |
| ✔ *Done: all N files copied and verified (…).* | Everything is in the library and proven. |
| ✖ *N files did not verify; M did.* | The first twelve failed ones are listed under the table with the reason; **Failed files…** lists every one. Their originals stay. |
| ✖ *… and N more: Failed files… lists every one.* | More than twelve files failed: press **Failed files…** for the whole list. |
| ✖ *name: pixel data cut short (… of … bytes)* | The original itself is cut short (or the copy was): look at the original. |
| ✖ *name: a different file with this name is already there (left as it is)* | The file appeared after the scan (one there at the scan gives the new frame *name (2).fit*). Nothing was overwritten: scan again. |
| ✖ *The library changed since the scan (…): nothing was copied. Press Scan again so the plan matches what the library holds now.* | A target folder, a dark or bias set, or the library drive itself changed between Scan and Copy and verify (chapter 4). Nothing was copied: press **Scan** again. |
| *…: replaced 51 frames shot 6 Oct 2026, with SHOBS-P masters. The old set is in the Recycle Bin (unless Windows asked to delete it for good and you said Yes).* | Chapter 5. Or *… (now in …\_Replaced <date-time>).* where there is no Recycle Bin, or *…: replaced the old set (already gone).* when it had been removed by hand, or *… Part of the old set is in …\_Replaced <date-time>; the rest is in the Recycle Bin (…).* when the Recycle Bin took only part of it. |
| ✖ *N files verified (…), but a set was not moved in: see below.* | A dark or bias set's replacement stopped; the note below says where each part is. |
| ✖ *Copying stopped: N files verified (…). See below.* | Something unexpected stopped the run; the note below and `data.log` say what. The files verified so far are in the library. |
| ✖ *… old item(s) could not be moved, so the new set waits in …* | The old set could not be moved aside; the new set is in the `_staging_SHOBS-DATA` folder inside it. |
| ✖ *… changed since the scan; nothing replaced* | A file in the Darks or Bias folder changed after the scan: scan again. |
| *Called off: N files copied and verified before the stop; nothing half-copied was left.* | **Cancel** stopped it; the frames already done are in the library. |
| *Deleting the originals in the background: each copy and its original are read again first. The other pages can be used meanwhile.* · *Stopping the delete after the current file (the rest of the originals stay)…* | 1.2.0: chapter 6. |
| ✔ *Deleted N originals from the source.* · *Stopped: N originals deleted, K kept.* | Chapter 6. The outcome also stays in the Ingest page's notes (*Deleting the originals (ended …): …*), with **Kept originals…** listing any original kept and why. |
| ⚠ *Deleted M originals from the source. N originals were no longer on the source (unplugged?), so they were not deleted here.* | The card or drive went away part way (chapter 6). Plug it back in: the rest of the originals are still on it. |
| ✖ *Deleting stopped by an error after N originals deleted: …. The rest are still on the source. …* | Something unexpected; details are in `data.log`. Ingest history keeps the count. |
| *Deleted M originals from the source. N originals kept on the source: their library copies were moved or changed after the copy was proven, so SHOBS-DATA would not delete them.* | A copy was moved or changed after copying (by hand, say): SHOBS-DATA keeps the original. Nothing is lost. |
| ⚠ *Deleted M originals from the source. N originals could not be deleted (…); they are still on the source.* | The computer would not delete them (in use, or read-only): they are still there. Delete them by hand if you want the room. |
| ✖ *Deleted M originals from the source. N originals kept: they or their copies read differently the second time (…). The library copy may be bad: …* | Chapter 6: a copy or its original gave another checksum when read again just before deleting. Delete those library copies, check the drive, card reader and cable, and ingest the originals again. |
| **Replace with a smaller set?** · **Replace a set shot at other settings?** · **Replace these sets?** | A new dark or bias set has fewer frames than the library's, or was shot at another gain, offset, binning or temperature (chapter 5). A set at least as big, at the same settings, replaces the old one without asking. |
| ✖ *Something went wrong: … Details are in …data.log.* | A fault in SHOBS-DATA: please send `data.log` (chapter 9). |
| ✖ *Could not write the ledger in …: …* | Marking a ledger row (or adding or removing one) failed: the drive is read-only, unplugged, or the folder is not yours to write. Nothing was changed; fix that and try again. |
| ✖ *Marked N results sent; not written for …* | Mark pending as sent… wrote every night it could; the night named (and, when there are more, every one in the **Not marked sent** window that opens) was not changed: its drive refused, or its ledger file can't be read (*… can't be read, so nothing was written*). |
| ⚠ *ledger file unreadable* (Sent column) · ⚠ *night_ledger.json could not be read …* · ⚠ *night_ledger.json is not a ledger this version of SHOBS-DATA understands …* · ⚠ *night_ledger.json: row 2 has the status 'Sent' …* · *… names both a file and a row id* · *… has a key '_extra' SHOBS-DATA can't use* (and the like, naming the row) · ⚠ *the night folder … can't be reached* (a night's page) | The night's ledger file is damaged, from a newer SHOBS-DATA, holds a row it can't understand, or its drive went away. It is never written over: open it in Notepad to fix the row named, or rename it to start the night's ledger afresh, then **Read the library again**. |
| ⚠ *The night's ledger file can't be read, so nothing was written: …* | The file was damaged after the library was read. Nothing was changed; the ledger buttons are now grayed. Fix it as above. |
| ⚠ *… with a ledger file that can't be read* (Catalog status strip) | How many nights shown have such a file; they are not counted as pending. |
| ⚠ *Its ledger could not follow the new name (…): its rows still name Ouput.* | After **Rename Ouput to Output** the ledger could not be updated (it can't be read, or the drive refused). Its sent rows show as *gone*; fix the ledger file, or mark the rows again. |
| *Marked N results sent (…). 1 night left alone: its ledger file can't be read.* (*N nights … their ledger files …*) | Mark pending as sent… skipped the nights whose ledger can't be read. |

---

Previous: [7. Ingest history and Settings](07-log-and-settings.md) · Next: [9. Troubleshooting](09-troubleshooting.md)
