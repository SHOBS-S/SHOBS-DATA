# 11. The quality check

The **Quality check** page looks at every light frame of the nights you pick, **before** you reduce them, and tells
you whether each night is worth the time:

- **Worth reducing**: clear enough, nothing else wrong.
- **Marginal**: usable, but cloud came and went (or the target was off the frame or too bright on some frames, or the field
  drifted across the chip). Expect larger error bars than on a clear night.
- **Not worth reducing**: cloud most of the run, too few usable frames, or no stars on any frame.

The verdict is a plain word in its own color (green, orange, red), the same words SHOBS-P and SHOBS-FLUX show
(1.1.0; it used to carry ✔, ⚠ and ✖, and the worst was called *Don't bother*). Clouds are not a fault: nothing went
wrong and nothing needs you. A ⚠ is kept for what does need you, in the night's notes: the target off the frame, or
over the linear limit.

It runs **only when you press Run checks**. Ingest never starts it on its own, since you may not want it every night.

It never touches a frame. Frames are only read: nothing is moved, renamed, changed or deleted, failed frames included.
Each checked night gets one small file in its night folder, **night_quality.json**. SHOBS-P and SHOBS-FLUX read it
(it lists the cloud-hit frames, for instance: chapter 13). Without it they work as they always have.

A night in an *MC* or *MM* camera folder (chapter 10) that was checked there before 1.4.1 may have been looked up under
the name *MC* when its frames carry no OBJECT, or one SIMBAD does not know: use **Check again** for it.

The Catalog shows nothing about quality. Verdicts are seen only on this page.

## Checking nights

1. Open **Quality check** in the sidebar. The list holds every night in your library that has lights, with its
   verdict, or *Not checked*. The first time you open it, the Catalog or the Sky map after
   SHOBS-DATA starts (and after **Refresh**), the library is read: the right side says *Reading the library…* and the green busy bar runs on the
   status strip; the list fills when the read ends, and the right side then says *Pick a night on the left.* (1.4.1).
   Only a library with no nights with lights says *No nights with lights in the library yet.*; when **Show** hides
   every night it says so (*No nights to show with Show set to Checked: change Show to see the others.*), and a read
   that failed says so (*The library could not be read: …*; the status strip says why, chapter 8). **Show** narrows it to *Not checked* or *Checked* nights.
   **Group by** (1.1.0) puts the nights under a heading, as on the Catalog: **Night** (the default: a heading per
   night, newest first, each target shot that night under it, *2Dec26 · 2 targets*) or **Target** (a heading per
   target, A to Z, each of its nights under it, *HD219134 · 5 nights*, or *1 night, 3 runs* when several telescopes shot it). A Las Cumbres Observatory run names its telescope (*HD219134 · LCO Tenerife
   sq32*, 1.4.2). Folders you added sit under *Added folders
   (not in the library)* at the end. A heading's **Quality** column says how many of its nights are checked
   (*1 of 2 checked*; *Reading…* until their results are read). The choice is remembered. **Show** still applies under each heading.
   A night's **Lights** (or *Science*) folder holds lights by where it is, so every frame in it is checked. A night
   filed by hand with its frames loose in the night folder is read the careful way, as an added folder is: frames
   whose header or name says dark, flat or bias are left out (1.1.0; they used to be counted as cloud-hit lights).

   ![The library being read](images/11-quality-reading.png)

2. **Tick** the nights to check: click a night's box, or select rows (Ctrl or Shift for several) and press Space.
   **Ctrl+A** selects every row. To tick every night the list shows that is not checked yet, click the **☐ Check**
   heading (it turns to ☑ when they are all ticked); click it again to untick them all. Nights that **Show** hides
   are left as they are, and a checked night's box never ticks (the status line says to use **Check again** for it).
   **A heading's own box** ticks every night under it that is not checked yet, or unticks them all when they are
   (Space on a selected heading does the same). Selecting a heading shows how its nights stand on the right
   (*2 nights: 1 worth reducing, 1 not checked.*; *2 still being read* until their results are read).

   ![Grouped by Target, a target's heading selected](images/11-quality-target.png)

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
**Check again**. **Run checks** is grayed when nothing ticked is still unchecked, and says so when you hover over it.

On a narrow window (a 1366 × 768 laptop) **Add a folder…** and **Take off the list** sit on a line of their own under
Show, so the list leaves the right side its room.

**Add a folder…** checks a folder that is not in your library: a tester's night, or data someone sent you. Pick the
night's folder (its **Lights** folder is used when it has one). Only light frames are checked: flats, darks and bias
in the same folder are left out (by their header, and by a name that starts *Dark*, *Flat*, *Bias*, *Offset*,
*Zero* or *Master…*), and so are hidden files (such as the `._` copies a Mac leaves on a USB drive). It
shows in the list as *(not in the library)*. Nothing is ever written into that folder: its results file is kept in
SHOBS-DATA's own folder (`~/.shobs/data_quality`) instead. **Take off the list** takes a selected added folder off
again; the folder itself is not touched. When it has a saved result, you are asked first: **Take off, keep the
result** (adding the folder again brings the verdict back) or **Take off and delete the result** (Cancel or Escape
changes nothing).

**When a night can't be checked, nothing is saved.** If its Lights folder is not there (a drive not connected, say),
or more than half its frames can't be read, the night is *not checked*, the status line says why (with more than one
such night, a **Nights not checked** window lists each with its reason), and any earlier result stays as it was. **Run checks** and **Check again** are grayed for a night whose Lights folder is not there
(*Its Lights folder is not there any more (is the drive connected?).*). Whether a folder is there is asked away from
the window, so a sleeping drive never freezes it (*Looking for that folder…* for a moment). A results file written by a **newer SHOBS-DATA** (or one another
program put there under the same name) is never written over: the night shows *Not checked (its results file was
written by a newer SHOBS-DATA)*, and Run checks and Check again are grayed for it with that reason. A damaged results
file of SHOBS-DATA's own is simply replaced when the night is checked.

## A night's details

The right side shows the selected night:

![A checked night: 2Dec26 · HD219134, Marginal](images/11-quality.png)

- **The verdict and one sentence**: for example, *Cloud came and went: 108 of 210 frames lost 0.5 mag or more of
  starlight (mostly 19:25–19:44, 20:17–20:29, 20:33–20:48). Worth reducing; expect larger error bars than on a clear
  night.* The other sentences:

  | Sentence | Verdict |
  |---|---|
  | *Clear all run. Worth reducing.* · *Mostly clear: N of M frames lost 0.5 mag or more of starlight.* | Worth reducing |
  | *Cloud came and went: …* (above) | Marginal |
  | *Of M frames, the target is off the frame on N (and at or over the linear limit on N). Worth reducing with care.* | Marginal |
  | *Clouds judged on only N of M frames (see the notes). Look at the frames before reducing.* | Marginal |
  | *Clouds could not be judged (too few stars matched from frame to frame). Look at the frames before reducing.* | Marginal |
  | *Clear all run, but the field drifted 1,232 px (5.5′) from 21:09. Check that the comp and check stars stay on the frame.* (1.4.2) | Marginal |
  | *Clear all run, but the target may be off the frames. Look at one frame before reducing.* (1.4.2) | Marginal |
  | *Cloud came and went: … (mostly …), and the field drifted … from …* (or *and the target may be off the frames*; any other Marginal sentence says it the same way) (1.4.2) | Marginal |
  | *Cloud most of the run: N of M frames lost 0.5 mag or more of starlight (mostly …). Not worth reducing.* | Not worth reducing |
  | *Only N of M frames are usable (the minimum is 3): N cloud-hit, N with the target off the frame, … Not worth reducing.* | Not worth reducing |
  | *A short run: N frames, fewer than the N usable frames set as the minimum (Settings). Not worth reducing.* (only when you raised the minimum) | Not worth reducing |
  | *No stars on any frame: overcast, or the frames are not of the sky. Not worth reducing.* | Not worth reducing |
- **Five plots on one time axis**:
  - **Starlight lost**, in magnitudes against the night's clearest frames, with the cloud-hit line dashed.
  - **Sky level**, in ADU. On exposures under 5 s the strip says *Not judged*: such short frames show little
    of the sky.
  - **Star size (HFR)**, the half-flux radius, in arcseconds when every frame's pixel scale is known (from its plate
    solution, or from XPIXSZ and FOCALLEN), else in pixels. The strip's range (*2.2 to 4.8″*) runs from the smallest
    to the largest star size of the night, unit and all, as the table's *(all …)* does. SHOBS-FLUX and SHOBS-P give
    star size as **FWHM** (full width at half maximum), which is about **2 × HFR** for the same stars; a line under
    the plots says so (it wraps to the width of the page).
  - **Field position** (1.4.2), how far the field is from where it began, in pixels, with the drift limit dashed. A drift
    past the limit is shaded violet and named in the legend; one under it shows as the rising line alone. The line
    starts again from zero after a meridian flip or a recenter.
  - **Target peak**, the target's brightest raw pixel (a lone hot pixel left out), with the linear limit dashed.

  Cloud-hit frames are shaded orange in every strip; gray spans are gaps with no frames. A frame with too few stars
  to measure gets a short orange mark at the top of the Starlight lost strip. Times are your computer's local time,
  and from 1.2.0 the plots say so (*Times: local (UTC−5)*), beside the legend or on a line of its own when the page
  is narrow; on a night when the clock changed (the end of daylight saving) it names both zones (*UTC−4 to UTC−5*)
  and the hour ticks follow the clock (00:00, 01:00, 01:00, 02:00). On a long span the ticks are every few hours or
  days. The graph is drawn with the clock of the computer you view it on.
- **The checks table**: one line per check (Clouds, Sky level, Target on the frame, Target brightness, Field
  position, Star size, Star shape, Gaps, Frames). Hover over a line to read all of it. Every time in it (the Frames span, the worst cloud-hit
  frame, gaps, the target leaving the frame) is your computer's local time: the Frames line says so
  (*210 lights, 0.75 s, 18:49–20:44 local time (UTC−5)*; *(UTC−4 to UTC−5)* on a night the clock changed), and so
  does the line under the Notes (*Times are local
  (UTC−5). Checked 2026-12-11 01:52:07 UTC by …*: the time of the check itself is in UTC). **Star size** gives the range
  of the middle 90% of frames, so one odd frame does not stretch it, and the whole range when that differs
  (*HFR 2.2–2.9″ on 90% of frames (all 2.2–4.8″)*): the plot's range is the whole one.
- **Notes**: things worth knowing that are not a reason to skip the night (stretched stars on a few frames, stars that
  grew). These are plain notes, apart from two with a ⚠ because they need you: *⚠ The target is off the frame on N
  frames.* (check the pointing before reducing) and *⚠ The target is at or over the linear limit on N frames.* (those
  frames' photometry is not to be trusted: shorten the exposure next time).
- **Results file**: a link that shows you where night_quality.json is.

## What each check does

**Clouds.** Stars are matched from frame to frame through each frame's own plate solution (WCS), so a meridian flip,
a recenter or a slowly turning field do not get in the way. Each star's light, per second of exposure (so a shorter
exposure is not taken for cloud), is compared with its own best over the night, and a frame's **starlight lost** is the
median over its stars. Frames in another filter, gain or binning are compared only among themselves, even when the
filters take turns; a filter with only one to three frames at a pointing is not judged (a plain note says so). Each
frame's light is first put back to airmass 1 with a typical extinction for its filter, in magnitudes per airmass: U
0.50, B 0.30, V 0.20, R and Rc 0.13, I and Ic 0.08, Sloan g′ 0.18, r′ 0.10, i′ 0.06, and 0.20 for TG, CV, L and any
other filter (names such as *Rc*, *Red*, *r'*, *Sloan r*, *Johnson B* or *Bessell R* are understood). So a target sinking in the west is not
taken for cloud. The airmass comes from the header (AIRMASS) or is worked out from the site (SITELAT, SITELONG), the
frame's center and its time; with neither, the frame is compared as it is.

After a **recenter** (the field moved more than 2′) the stars sit on another part of the chip, and uncalibrated frames
lose light towards the edges, so each pointing is compared within itself; only a step of more than 1 mag (more than
the edges ever lose) is counted as cloud. After a **meridian flip with no recenter** the stars sit where they were
(turned half a turn about the center), so the two sides are tied together: a whole side more than 0.75 mag fainter
than the other still shows as cloud. A smaller step at the flip is the telescope, not the sky (on 2Dec26 HD 219134 the
light stepped down 0.48 mag at the flip, and SHOBS-P's clearest frame of the night came right after it), so it is left
out. Either way a plain note says what was found, for example *The light stepped down 0.48 mag at the meridian flip
(19:16): taken as the telescope, not cloud (steps over 0.75 mag count as cloud).* or *The field was recentered at 21:40
and the light stepped down 0.60 mag: cloud that came or went then can't be told from the move (only steps over 1 mag
count as cloud).* When the side **before** is the fainter one the note says so (*Before the meridian flip (19:16) the
light was 0.30 mag fainter than after it: …*). Each pointing is compared with the one just before it, and with
filters taking turns there is one note per flip, naming each filter's step.

A frame is **cloud-hit** when it lost the Settings amount (0.5 mag, about 37% of the light) or more, or when it has
few stars of its own (under 3, or under a quarter of what the measured frames of its filter and exposure typically
have) on a night where other frames could be measured: it lost more than can be measured. A frame that has stars but
none of the night's (another field in the same folder, or a filter that shows few stars) is not cloud: it is left out,
with a plain note. So is a frame with no exposure time (EXPTIME) when the others have one. So are one to three frames
at a pointing of their own, too few to judge there: on a night in one filter these are frames shot on one side of the
meridian flip, or at a pointing of their own before or after a recenter, and the note says which for each group
(*3 frames shot on one side of the meridian flip, too few there to judge: not judged for clouds.* · *2 frames shot at
a pointing of their own (before or after a recenter), too few there to judge: …*; both in one note when a night has
both); with filters taking turns it names the filter (*… in a filter with too few
frames at that pointing to judge …*).

Las Cumbres Observatory's raw frames (`.fits.fz`) are checked like any other (1.4.2), without the strip at their edges that holds no
sky. They carry no plate solution.

When at least half the frames carry a plate solution the night is matched on the sky, and a frame without one is left
out of the cloud check (a plain note says how many). Otherwise the whole night is matched by the frames' shift on the
chip, and a meridian flip is found by the stars matching only when turned half a turn. The night's reference is the
frame with the most stars of the main field (not a few mis-pointed frames that happen to hold more stars). When fewer than 80% of the
frames could be judged for clouds, the night is at best Marginal (*Clouds judged on only N of M frames*).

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
(too faint, or clouded), and its brightness is not judged. Frames with no plate solution (MicroObservatory frames never have one) are not judged; the line then gives how far the headers' pointing is from the target, and when that is near or past the frame's edge (from the plate scale, IM_SCALE, or the pixel size and focal length) it says "see Notes", where a note says to look at a frame before reducing: a delivered night pointed 21′ from WASP-43 in a frame that reaches 22′ from its center. Even when the pointing is close, a note reminds you that it is where the telescope was sent, not proof of where the frames landed. Its **peak** is the brightest raw pixel of the star's own
pixels, leaving out hot pixels: on a star at least about 2.4 pixels wide its brightest pixels are close in value, so a
pixel more than twice as far above the background as the star's third-brightest can't be the star and is passed over
(two hot pixels side by side too). On sharper stars a single color pixel can stand out like that, so the brightest
pixel is used as it is. The peak is compared with the **linear limit**: by default the one in
SHOBS-FLUX's camera profile for the frames' camera, gain, offset and binning, else the number you typed in Settings.
The Target brightness line says where the limit came from, or why there is none: *SHOBS-FLUX has no camera profile
for …*, *… has no linear limit yet*, and from 1.1.0 *the SHOBS-FLUX profile for … was written by a newer SHOBS-FLUX
(the file is fine: update SHOBS-DATA to read it)* or *… could not be read (damaged: open it in SHOBS-FLUX)*.
When SIMBAD does not know the name on the frames but does know the name of the library folder they were filed in
(from 1.2.0: frames shot as *AALMi* in the folder *AA LMi*), the folder's name is used, and the results file names it.
When the target can't be placed (no J-coordinates and no answer from SIMBAD, or frames with no plate solution), these
checks say *Not judged* and why. That is never a fault of the night.

![A MicroObservatory night with no plate solution (WASP-43)](images/11-quality-mobs.png)

**Pointing that wanders** (1.4.2). Some mounts write a position that moves while the telescope holds still: on 19Dec26 the headers
moved 25′ over a run in which the stars moved 0.6′. When the headers' pointing moves over 3′ more than twice what the stars do, it is not used:
*The headers' pointing can't be relied on: it moves 25′ over the run while the stars move 0.6′. Whether the target is on the
frames can't be told from it: look at one before reducing.* When the pointing can be believed and is farther from the target
than the frame reaches, the night is Marginal and the headline says the target may be off the frames.

**Field position** (1.4.2). The same stars are followed from frame to frame, so it needs no plate solution and no list of comp
stars. *Held within 39 px (11″)* is a steady night. A drift over 50 px is given with its size, when it began and ended, and its speed:
*Drifted 1,232 px (5.5′) from 21:09 to 22:11, about 20 px a minute* (20Dec26, when the mount's link failed; every star stayed round,
so nothing else showed it). Past the Settings limit (250 px) the night is Marginal and a note says from when to leave frames out,
since stars near the edge may be gone. A slower creep is ordinary (175 px over 2Dec26) and is only said on this line. A meridian
flip is not drift, nor is one jump between two steady stretches (*a recenter, or a guiding jump*), which gets a plain note
(the line then ends *apart from 1 jump: see Notes*). Three jumps or more share one note (dithering). When they add up to the field walking away, it is a drift: *Drifted 960 px (4.3′) from …, in 16 steps*.
When the field jumps so far that no stars are shared, a note says from when, and what follows is measured on its own. When cloud
leaves under 80% of the frames to measure, the line says so (*judged on 60 of 100 frames*).

**Star size and shape.** The half-flux radius of the brightest unsaturated stars, and their elongation (long ÷ short
axis). Frames whose stars grow past the Settings share are noted (focus drift, dew or seeing). Stretched stars are
noted too (tracking or wind). From 1.4.2 cloud-hit frames are left out of both, as is a shape measured on fewer than three stars or
past 10 × round: under thick cloud it was noise that was measured, not stars. With fewer than three clear frames the Star size line says
*Not judged*; with fewer than three stars on every frame the Star shape line does. When the stars are **donuts** (defocused, with a
dark middle, as on the HD 219134 campaign), the Star size line says *Defocused stars (donuts)* and there is no Star
shape line. When the seeing has filled in the middle, it says *Defocused stars (disks with no dark middle)* (1.4.2), and the shape is
still judged.

**Gaps.** Any wait longer than the Settings gap from the end of one exposure to the start of the next is listed (so
back-to-back 15-minute exposures are not gaps). A gap where the field turns about 180° is
named **the meridian flip**.

**The verdict.**
- **Not worth reducing** when the cloud-hit share is over the *Not worth reducing* share (80%), fewer frames are
  usable than the minimum (3), or no frame has stars at all. A usable frame is not cloud-hit, has stars, has the
  target on it, and is under the linear limit. A short clear run (3 frames for an AAVSO point, 12 long exposures) is
  worth reducing: until 1.1.0 the minimum was 20, which turned every short run away.
- **Marginal** when the cloud-hit share is over the *Marginal* share (20%), the target is off the frame or over the
  linear limit on more than that share, the field drifted past the Settings limit (250 px), the headers point farther from the
  target than the frame reaches, fewer than 80% of the frames could be judged for clouds, or the clouds could
  not be judged at all (too few stars matched from frame to frame).
- **Worth reducing** otherwise.

All the limits are on the **Settings** page (chapter 7).

## What a check takes

Every frame is read in full, so a check takes about as long as reading the night: a minute or two for 200 frames of
an ASI2600MC on a local drive, longer over a network. A frame that can't be read (cut short, damaged) is skipped and
listed under *Frames*. When more than half the frames can't be read, the night is not checked and nothing is saved.

---

Previous: [10. The Catalog](10-catalogue.md) · Next: [12. The Sky map](12-sky-map.md)
