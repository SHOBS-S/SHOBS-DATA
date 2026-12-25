# 13. With SHOBS-P, SHOBS-SCHED and SHOBS-FLUX

SHOBS-DATA works on its own, and so do SHOBS-P, SHOBS-SCHED and SHOBS-FLUX: none of them needs the others. When you use
SHOBS-DATA beside SHOBS-P (2.4.0 or later), SHOBS-SCHED (1.5.0 or later) or SHOBS-FLUX (1.2.0 or later), they read
from it: your library folder, a night's quality check, and (SHOBS-SCHED) where a target's night is in your library.
They only read: nothing they do changes SHOBS-DATA's files, your library or a frame.

## Your library folder

The library you chose on the Welcome page (chapter 3; **Settings** to change it) is kept in `data_settings.json` in the
SHOBS data folder (`.shobs` in your user folder), where the other programs look for it.

- **SHOBS-P**: the **Browse** buttons on the Input page, **Master file…**, **Load series…**, **Add series…** and the
  report pickers open in your library when their box is empty or names no folder that is there.
- **SHOBS-FLUX**: the Check image, bench, darks and Sky folder pickers open in your library when FLUX has no folder of
  its own to start from.

If the library is on a drive that is not plugged in, the pickers simply open where they always did.

## A night's lights, for SHOBS-SCHED

When you mark a block **Done** or **Partial** in SHOBS-SCHED (1.5.0), it fills the block's **Lights** folder for you
from your library: the target's night folder (found by the target's name or any of its aliases, spelled as SHOBS-DATA
matches names, chapter 4) for the night the block was planned on, and in it the **Lights** folder. Your own night
folder is preferred to a MicroObservatory one of the same night (`4Dec26` before `4Dec26 MOBS`). Every night-folder
style is understood, the ones named by hand too (chapter 3). With no library, or no such night, SHOBS-SCHED asks as it
always did. It looks right under the target's folder only: for a night in a camera folder (*MC* or *MM*, chapter 10) it
asks too. A Las Cumbres Observatory run of that night (the *LCO* folder) is never filled in: it is not your own telescope's.

## A night's quality check

When you run **Run checks** on the Quality check page (chapter 11), the result is written as `night_quality.json` in
the night folder (for a folder outside your library, in the SHOBS data folder's `data_quality` folder). The other
programs find it from the night's **Lights** folder.

**SHOBS-P** shows the verdict under the Frames box on its Input page as soon as its Lights row points at that night,
for example *SHOBS-DATA quality check (3 Dec 16:20): marginal. Cloud came and went…* (a plain note,
no ⚠ or ✖, as in FLUX). When the check marks frames cloud-hit, a button offers **Leave out the 108 cloud-hit frames**:

- nothing is left out until you press it, so a reduction gives the same answer as without SHOBS-DATA;
- the frames it leaves out become rejected frames, exactly as if rejected in SHOBS-P's Blink, so Blink can bring any of
  them back, and **Put the … cloud-hit frames back** returns them;
- SHOBS-P's run settings record which check it saw and how many frames were left out.

**SHOBS-FLUX** adds the verdict to the line under a **Folder of lights** on its Sky page, as a plain note. FLUX still
judges the night itself, in its clear (photometric) stretches; no frame is left out because of SHOBS-DATA.

A frame counts as checked only when its folder, name and size all match the frame the check looked at, so a frame
copied in later with a repeated name, or a frame in another folder of the night with the same name, is never taken
for a checked one. From 1.4.2 this works for a Las Cumbres Observatory run too (`.fits.fz` frames in **Lights**, or in the `raw`
folder of a run you filed by hand), once SHOBS-P and SHOBS-FLUX carry link version 1.3.0. The night's lights may sit in a folder named Lights, Light or Science (or one such as **Lights
post-flip**), or one or two folders inside it.

A results file that can't be used is named as such and never acted on: a damaged file, one written by a newer
SHOBS-DATA than the program reading it, or one where none of the folder's frames is one the check looked at (a capture
folder used again for another night
keeps the old result: when none of the folder's frames is one the check looked at, the old result is not used).
Frames added to a night after its check are not judged; SHOBS-P says how many.

The verdict's words are the same in all three programs (1.1.0): *worth reducing*, *marginal*, *not worth reducing*.

## For the curious: the link file

The reading is done by one small file, `shobs_data_link.py`, which every SHOBS program carries. All the files the four
programs share (this one, the camera-profile file, the new-version check and the setup and start files) now come from
one master, and each program's `shared_manifest.json` lists the exact copy it was built with; the self-test's last
section checks them (chapter 2). SHOBS-DATA 1.4.2 carries link version 1.3.0 (Las Cumbres Observatory runs; build kit 1.0.5 for the rest). Version 1.2.1 gave: plain verdict words, and more
night-folder and target names understood (1.2.1: fixes for MicroObservatory folder names with underscores, planet
names followed by punctuation, and survey transient names such as ASASSN). A program built with an older copy (SHOBS-FLUX 1.2.0 carries 1.0.0)
works the same with SHOBS-DATA 1.2.0: it calls only what its own copy has, and the results file is unchanged
(format 1).

---

Previous: [12. The Sky map](12-sky-map.md) · Next: [14. Credits, citing and new versions](14-credits-and-new-versions.md)
