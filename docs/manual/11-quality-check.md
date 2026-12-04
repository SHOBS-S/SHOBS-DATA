# 11. The quality check

The **Quality check** page looks at every light frame of the nights you pick, **before** you reduce them, and tells
you whether each night is worth the time:

- **✔ Worth reducing**: clear enough, nothing else wrong.
- **⚠ Marginal**: usable, but cloud came and went (or the target was off the frame or too bright on some frames).
  Expect larger error bars than on a clear night.
- **✖ Don't bother**: cloud most of the run, too few usable frames, or no stars on any frame.

It runs **only when you press Run checks**. Ingest never starts it on its own, since you may not want it every night.

It never touches a frame. Frames are only read: nothing is moved, renamed, changed or deleted, failed frames included.
Each checked night gets one small file in its night folder, **night_quality.json**. SHOBS-P and SHOBS-FLUX will be able
to read it later (it lists the cloud-hit frames, for instance). Without it they work as they always have.

The Catalogue shows nothing about quality. Verdicts are seen only on this page.

## Checking nights

1. Open **Quality check** in the sidebar. The list holds every night in your library that has lights, newest first,
   with its verdict, or *Not checked*. **Show** narrows it to *Not checked* or *Checked* nights.
2. **Tick** the nights to check: click a night's box, or select rows (Ctrl or Shift for several) and press Space.
   **Ctrl+A** selects every row. To tick every night the list shows that is not checked yet, click the **☐ Check**
   heading (it turns to ☑ when they are all ticked); click it again to untick them all. Nights that **Show** hides
   are left as they are, and a checked night is never ticked (use **Check again** for it).
3. Press **Run checks (N nights)**. It checks the ticked nights that are not checked yet. The busy bar at the lower
   left counts the frames ("Checking 2Dec26 · HD219134: frame 61 of 210…"). **Stop** ends it after the current frame;
   the status line then says *Stopped after N of M nights*. A night stopped part-way is not saved; nights finished
   before Stop keep their results.
4. Each finished night shows its verdict in the list. Click a night to see its details on the right (no night is
   picked for you). Nights checked by **Run checks** or **Check again** stay in the list, the last one selected, even
   when **Show** is set to *Not checked*; **Refresh** (beside Show) lists the nights by Show again and reads the
   library afresh.

![Run checks running](images/11-running.png)

A checked night keeps its verdict. To check it again, after changing a limit in Settings say, select it and press
**Check again**. **Run checks** is greyed when nothing ticked is still unchecked, and says so when you hover over it.

On a narrow window (a 1366 × 768 laptop) **Add a folder…** and **Take off the list** sit on a line of their own under
Show, so the list leaves the right side its room.

**Add a folder…** checks a folder that is not in your library: a tester's night, or data someone sent you. Pick the
night's folder (its **Lights** folder is used when it has one). Only light frames are checked: flats, darks and bias
in the same folder are left out, and so are hidden files (such as the `._` copies a Mac leaves on a USB drive). It
shows in the list as *(not in the library)*. Nothing is ever written into that folder: its results file is kept in
SHOBS-DATA's own folder (`~/.shobs/data_quality`) instead. **Take off the list** takes a selected added folder off
again; the folder itself is not touched. When it has a saved result, you are asked first: **Take off, keep the
result** (adding the folder again brings the verdict back) or **Take off and delete the result** (Cancel or Escape
changes nothing).

**When a night can't be checked, nothing is saved.** If its Lights folder is not there (a drive not connected, say),
or more than half its frames can't be read, the night is *not checked*, the status line says why, and any earlier
result stays as it was. **Run checks** and **Check again** are greyed for a night whose Lights folder is not there
(*Its Lights folder is not there any more (is the drive connected?).*). Whether a folder is there is asked away from
the window, so a sleeping drive never freezes it (*Looking for that folder…* for a moment). A results file written by a **newer SHOBS-DATA** (or one another
program put there under the same name) is never written over: the night shows *Not checked (its results file was
written by a newer SHOBS-DATA)*, and Run checks and Check again are greyed for it with that reason. A damaged results
file of SHOBS-DATA's own is simply replaced when the night is checked.

## A night's details

The right side shows the selected night:

![A checked night: 2Dec26 · HD219134, ⚠ Marginal](images/11-quality.png)

- **The verdict and one sentence**: for example, *Cloud came and went: 108 of 210 frames lost 0.5 mag or more of
  starlight (mostly 19:25–19:44, 20:17–20:29, 20:33–20:48). Worth reducing; expect larger error bars than on a clear
  night.* The other sentences:

  | Sentence | Verdict |
  |---|---|
  | *Clear all run. Worth reducing.* · *Mostly clear: N of M frames lost 0.5 mag or more of starlight.* | ✔ |
  | *Cloud came and went: …* (above) | ⚠ |
  | *Of M frames, the target is off the frame on N (and at or over the linear limit on N). Worth reducing with care.* | ⚠ |
  | *Clouds judged on only N of M frames (see the notes). Look at the frames before reducing.* | ⚠ |
  | *Clouds could not be judged (too few stars matched from frame to frame). Look at the frames before reducing.* | ⚠ |
  | *Cloud most of the run: N of M frames lost 0.5 mag or more of starlight (mostly …). Not worth reducing.* | ✖ |
  | *Only N of M frames are usable (the minimum is 20): N cloud-hit, N with the target off the frame, … Not worth reducing.* | ✖ |
  | *A short run: N frames, fewer than the 20 usable frames a night needs (Settings). Not worth reducing.* | ✖ |
  | *No stars on any frame: overcast, or the frames are not of the sky. Not worth reducing.* | ✖ |
- **Four plots on one time axis**:
  - **Starlight lost**, in magnitudes against the night's clearest frames, with the cloud-hit line dashed.
  - **Sky level**, in ADU. On exposures under 5 s the strip says *Not judged*: such short frames show only the bias
    level, not the sky.
  - **Star size (HFR)**, the half-flux radius, in arcseconds when every frame's pixel scale is known (from its plate
    solution, or from XPIXSZ and FOCALLEN), else in pixels.
  - **Target peak**, the target's brightest raw pixel (a lone hot pixel left out), with the linear limit dashed.

  Cloud-hit frames are shaded orange in every strip; grey spans are gaps with no frames. A frame with too few stars
  to measure gets a short orange mark at the top of the Starlight lost strip. Times are your computer's local time;
  on a long span the ticks are every few hours or days.
- **The checks table**: one line per check (Clouds, Sky level, Target on the frame, Target brightness, Star size, Star
  shape, Gaps, Frames). Hover over a line to read all of it.
- **Notes**: things worth knowing that are not a reason to skip the night (stretched stars on a few frames, stars that
  grew, the target off the frame now and then). These are plain notes; ⚠ and ✖ are only for the night's verdict.
- **Results file**: a link that shows you where night_quality.json is.

## What each check does

**Clouds.** Stars are matched from frame to frame through each frame's own plate solution (WCS), so a meridian flip,
a recentre or a slowly turning field do not get in the way. Each star's light, per second of exposure (so a shorter
exposure is not taken for cloud), is compared with its own best over the night, and a frame's **starlight lost** is the
median over its stars. Frames in another filter, gain or binning are compared only among themselves, even when the
filters take turns; a filter with only one to three frames at a pointing is not judged (a plain note says so). Each
frame's light is first put back to airmass 1 with a typical extinction for its filter, in magnitudes per airmass: U
0.50, B 0.30, V 0.20, R and Rc 0.13, I and Ic 0.08, Sloan g′ 0.18, r′ 0.10, i′ 0.06, and 0.20 for TG, CV, L and any
other filter (names such as *Rc*, *Red*, *r'* or *Sloan r* are understood). So a target sinking in the west is not
taken for cloud. The airmass comes from the header (AIRMASS) or is worked out from the site (SITELAT, SITELONG), the
frame's centre and its time; with neither, the frame is compared as it is.

After a **recentre** (the field moved more than 2′) the stars sit on another part of the chip, and uncalibrated frames
lose light towards the edges, so each pointing is compared within itself; only a step of more than 1 mag (more than
the edges ever lose) is counted as cloud. After a **meridian flip with no recentre** the stars sit where they were
(turned half a turn about the centre), so the two sides are tied together: a whole side more than 0.75 mag fainter
than the other still shows as cloud. A smaller step at the flip is the telescope, not the sky (on 2Dec26 HD 219134 the
light stepped down 0.48 mag at the flip, and SHOBS-P's clearest frame of the night came right after it), so it is left
out. Either way a plain note says what was found, for example *The light stepped down 0.48 mag at the meridian flip
(19:16): taken as the telescope, not cloud (steps over 0.75 mag count as cloud).* or *The field was recentred at 21:40
and the light stepped down 0.60 mag: cloud that came or went then can't be told from the move (only steps over 1 mag
count as cloud).* When the side **before** is the fainter one the note says so (*Before the meridian flip (19:16) the
light was 0.30 mag fainter than after it: …*). Each pointing is compared with the one just before it, and with
filters taking turns there is one note per flip, naming each filter's step.

A frame is **cloud-hit** when it lost the Settings amount (0.5 mag, about 37 % of the light) or more, or when it has
few stars of its own (under 3, or under a quarter of what the measured frames of its filter and exposure typically
have) on a night where other frames could be measured: it lost more than can be measured. A frame that has stars but
none of the night's (another field in the same folder, or a filter that shows few stars) is not cloud: it is left out,
with a plain note. So is a frame with no exposure time (EXPTIME) when the others have one.

When at least half the frames carry a plate solution the night is matched on the sky, and a frame without one is left
out of the cloud check (a plain note says how many). Otherwise the whole night is matched by the frames' shift on the
chip, and a meridian flip is found by the stars matching only when turned half a turn. The night's reference is the
frame with the most stars of the main field (not a few mis-pointed frames that happen to hold more stars). When fewer than 80 % of the
frames could be judged for clouds, the night is at best ⚠ (*Clouds judged on only N of M frames*).

*Checked against SHOBS-P:* on 2Dec26 (HD 219134, thin cirrus all night) the starlight lost follows SHOBS-P 2.3.6's own
comparison star with a scatter of about 0.04 mag, and the 0.5 mag line catches all 62 frames SHOBS-P marked cloudy, plus the thinner
ones around them.

**Sky level.** The background, in ADU. Judged only for exposures of 5 s or more.

**Target on the frame** and **Target brightness.** The target is found from its name: a name with J-coordinates
(*2MASS J02481220+5052548*, *APASS J024812.2+505255*) needs no network. Any other name is looked up once in SIMBAD,
with its proper motion, and remembered (`~/.shobs/data_target_cache.json`). A planet's name looks up its star
(*HD 219134 b* → *HD 219134*, *TOI-3462.01* → *TOI-3462*). A place more than 3° from where the frames point is not
believed (a name SIMBAD knows as something else) and not remembered. The target is the source nearest the place the
frame's plate solution puts it, within 15″; with none that close, the target is on the frame but not found as a star
(too faint, or clouded), and its brightness is not judged. Frames with no plate solution (MicroObservatory frames never have one) are not judged; the line then gives how far the headers' pointing is from the target, and when that is near or past the frame's edge (from the plate scale, IM_SCALE, or the pixel size and focal length) it says "see Notes", where a note says to look at a frame before reducing: a delivered night pointed 21′ from WASP-43 in a frame that reaches 22′ from its centre. Even when the pointing is close, a note reminds you that it is where the telescope was sent, not proof of where the frames landed. Its **peak** is the brightest raw pixel of the star's own
pixels, leaving out hot pixels: on a star at least about 2.4 pixels wide its brightest pixels are close in value, so a
pixel more than twice as far above the background as the star's third-brightest can't be the star and is passed over
(two hot pixels side by side too). On sharper stars a single colour pixel can stand out like that, so the brightest
pixel is used as it is. The peak is compared with the **linear limit**: by default the one in
SHOBS-FLUX's camera profile for the frames' camera, gain, offset and binning, else the number you typed in Settings.
When the target can't be placed (no J-coordinates and no answer from SIMBAD, or frames with no plate solution), these
checks say *Not judged* and why. That is never a fault of the night.

![A MicroObservatory night with no plate solution (WASP-43)](images/11-quality-mobs.png)

**Star size and shape.** The half-flux radius of the brightest unsaturated stars, and their elongation (long ÷ short
axis). Frames whose stars grow past the Settings share are noted (focus drift, dew or seeing). Stretched stars are
noted too (tracking or wind). When the stars are **defocused on purpose** (donuts, as on the HD 219134 campaign), the
shape is not judged.

**Gaps.** Any wait longer than the Settings gap from the end of one exposure to the start of the next is listed (so
back-to-back 15-minute exposures are not gaps). A gap where the field turns about 180° is
named **the meridian flip**.

**The verdict.**
- ✖ when the cloud-hit share is over the *Don't bother* share (80 %), fewer frames are usable than the minimum (20),
  or no frame has stars at all. A usable frame is not cloud-hit, has stars, has the target on it, and is under the
  linear limit.
- ⚠ when the cloud-hit share is over the *Marginal* share (20 %), the target is off the frame or over the linear
  limit on more than that share, fewer than 80 % of the frames could be judged for clouds, or the clouds could not be
  judged at all (too few stars matched from frame to frame).
- ✔ otherwise.

All the limits are on the **Settings** page (chapter 7).

## What a check takes

Every frame is read in full, so a check takes about as long as reading the night: a minute or two for 200 frames of
an ASI2600MC on a local drive, longer over a network. A frame that can't be read (cut short, damaged) is skipped and
listed under *Frames*. When more than half the frames can't be read, the night is not checked and nothing is saved.

---

Previous: [10. The Catalogue](10-catalogue.md) · Back to the [contents](README.md)
