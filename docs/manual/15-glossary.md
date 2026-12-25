# 15. Words used in this manual

The words SHOBS-DATA uses, in one place (1.1.0; 1.3.0 added the Sky map's; 1.4.0 the fixes'). Where the other SHOBS programs use the same word, it means the same
thing there.

**Bias** — Frames of zero (or the shortest) exposure that record the camera's electronic offset. Kept in the library's
**Bias** folder, one set for every night (chapter 5).

**Busy bar** — The green bar that moves back and forth at the lower left, on the status strip, while SHOBS-DATA works
on something that takes more than a moment (chapter 8). The same in every SHOBS program.

**Catalog** — The page that lists every night in your library, grouped by night or by target (chapter 10). Before
1.1.0 it was spelled *Catalogue*.

**Cloud-hit** — A frame that lost the Settings amount of starlight (0.5 mag by default) or more against the night's
clearest frames, or that has too few stars of its own (chapter 11).

**Dark set** — The dark frames of one exposure, kept in the library's **Darks** folder for that exposure (e.g.
`Darks\120 Sec`). One set per folder; a new set replaces the old one after the questions in chapter 5.

**Faint-star catalog** — The Sky map's stars from magnitude 8 to 11.5 (1.35 million, 13.5 MB), fetched once for
the PC the first time you zoom in close and kept in the SHOBS data folder (`.shobs\sky`) (chapter 12).

**Field** — The patch of sky one frame shows; on the Sky map, each night's field is drawn at its true size and
angle (chapter 12).

**Field drift** — The stars moving slowly across the chip during a night, measured by the Quality check in pixels
(chapter 11; 1.4.2).

**Fixes…** — The Ingest page's window of the scan's fixes, each with its tick: lights filed under another name than
the one they were shot with, and lights the camera saved as flats (chapter 4, *The checks*). **Name fixes…** before
1.4.0.

**Flat mode** — The ASIAIR's capture mode for flats. Left on for a night of lights, it saves every frame as a flat
(IMAGETYP *Flat*, `Flat_…` file names) with no OBJECT, no site and no plate solve; SHOBS-DATA finds such a run and
files it as lights (chapter 4, *Lights saved as flats*).

**FWHM** — Full width at half maximum: the star size SHOBS-FLUX and SHOBS-P give. About 2 × **HFR** for the same
stars.

**Grayed** — A button that cannot do anything right now; hover over it for the reason (chapter 8).

**HFR** — Half-flux radius: the radius that holds half a star's light. The quality check's star size, in arcseconds
(or pixels when the plate scale is unknown). About half the **FWHM** SHOBS-FLUX and SHOBS-P give (chapter 11).

**Ingest** — Bringing a night's frames from a source into the library, every copy proven against its original
(chapter 4). **Ingest history** lists every one (chapter 7).

**J2000** — The standard frame for star positions (the equator and equinox of 1 Jan 2000). The ASIAIR writes the
mount's position for the date instead; the Sky map brings it back to J2000 (chapter 12).

**Ledger** — The record of where each night's results went and what is still pending, kept in the night folder as
`night_ledger.json` (chapter 10).

**LCO run** — One night's frames of a target from one telescope of Las Cumbres Observatory (LCO), kept with its own bias,
darks and flats in the target's **LCO** folder (chapter 4; 1.4.2).

**Library** — The folder SHOBS-DATA copies every night into, laid out as SHOBS-P expects (chapter 3).

**Lights folder** — A night's folder of light frames: *Lights*, *Light* or *Science* (or one such as *Lights
post-flip*), or the night folder itself when the frames sit loose in it (chapter 10).

**Linear limit** — The highest raw value (ADU) at which the camera still answers in proportion to the light. From the
SHOBS-FLUX camera profile, or a number you type in Settings; the quality check compares the target's peak with it.

**Meridian flip** — The mount turning the telescope over as the target crosses the meridian. The field turns half a
turn; the quality check names the gap and the step in light it causes (chapter 11).

**MOBS night** — A night of MicroObservatory frames (from Exoplanet Watch), kept in a `<night> MOBS` night folder with
the darks delivered with it (chapter 4).

**Night** — The local date at the start of the night, noon to noon: frames from 04:00 on 30 Nov belong to the night of
29 Nov. From the site longitude in the frames, or the site clock set in Settings (chapter 3).

**Night folder** — The folder holding one target's night: `29Nov26`, `29-30Nov26` or `2026-11-29` by the style you
choose, with **Lights**, **Flats** and **Output** in it.

**ORIGOBJ, ORIGTYPE** — Header cards SHOBS-DATA adds to a fixed frame's library copy, holding the OBJECT name and the
IMAGETYP (frame type) exactly as shot. The original on the source never gets them (chapter 4).

**Original** — A frame on the source (the SSD, the camera's storage, a capture folder). Never changed; deleted only
when you say so, after its copy is proven twice (chapter 6).

**Pending** — A result in a night's Output that is not marked sent (or not planned) in its ledger.

**Plate solve** — Matching a frame's stars to a catalog to find exactly where it points; the answer (the WCS) is
written into the frame's header. The Sky map places a solved frame by it, drawn solid (chapter 12).

**SHOBS data folder** — The folder `.shobs` in your user folder (on Windows `C:\Users\<you>\.shobs`, on a Mac and on
Linux `~/.shobs`), shared by the SHOBS programs: SHOBS-DATA's settings and remembered answers, SHOBS-FLUX's camera
profiles, SHOBS-P's on-sky logs (chapter 2).

**SHOBS-DATA quality check** — SHOBS-DATA's verdict on a night's lights (worth reducing, marginal, not worth reducing),
with the cloud-hit frames listed, kept in `night_quality.json` in the night folder (chapters 11 and 12).

**SHOBS-FLUX camera profile** — SHOBS-FLUX's measured values for one camera at one gain setting, offset and binning;
SHOBS-DATA reads its linear limit (chapter 11).

**Site clock** — **Local time at the telescope** on the Settings page: a UTC offset that dates every night by the
site's own clock instead of its longitude, for sites near the date line (chapter 3). Frames from more than 3 hours of
solar time away keep their own longitude's night.

**Sky map** — Page 4: where every night pointed, on a chart of the whole sky (chapter 12).

**Source** — Where an ingest reads frames from: the ASIAIR's SSD, the camera's own storage, any capture folder, or a
MicroObservatory zip (chapter 4).

**Status strip** — The navy strip along the bottom of the window. Its **status line** is the words on it, saying what
just happened; the busy bar sits at its left.

**Target** — The star or object a night's lights show; its folder holds one folder per night.

**Verdict** — The quality check's answer for a night: worth reducing, marginal or not worth reducing (chapter 11).

**Verified** — A copy proven identical to its original: size, SHA-256 checksum read back, header to its END card,
pixel data decoded (chapter 4, *What "verified" means*).

**Work** — The kind of work a target belongs to, and the library folder it goes in: **Exoplanet**, **Variables** or
**Discovery** (or **Unsorted** for frames with no target).

**Zero point** — Not used by SHOBS-DATA. (SHOBS-P uses it for the offset from instrumental to catalog magnitudes;
SHOBS-SCHED and SHOBS-FLUX for the magnitude that gives 1 e⁻/s.)

---

Previous: [14. Credits, citing and new versions](14-credits-and-new-versions.md) · Back to the [contents](README.md)
