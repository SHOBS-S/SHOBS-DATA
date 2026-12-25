# 12. The Sky map

The **Sky map** page (page 4 in the sidebar, new in 1.3.0) shows where every night in your library pointed, on a chart
of the whole sky. It is drawn from the frames' own headers: nothing is looked up and nothing is written to your
library. It reads the same library as the Catalog, so it shows the same nights (chapter 10) and follows the same **Find
a star** and **Work** choices.

![The Sky map: the whole sky, a dot for each target](images/12-sky-whole.png)

## What you see

- **The whole sky** as an oval, with RA 0h down the middle and **east to the left**, as the sky looks when you face
  it (not as a map of the Earth). The celestial equator runs across the middle, north is up, and RA increases to the
  left: 2h, 4h … 10h on the left half, 22h, 20h … 14h on the right, with 12h at both ends of the oval.
- **The chart**: stars to about magnitude 6 on the whole sky, the constellation figures and their names, the Milky
  Way's glow, and an RA and Dec grid. **Constellation lines** and **Milky Way** above the map turn those off.
- **Your targets.** On the whole sky the field of a 14″ RC is far smaller than a pixel, so each target is a **dot**:
  one dot for each target at each place it was shot (nights whose centers are within 1° of each other share a dot),
  bigger for more nights. Zoom in and each night becomes its **true-size field**: a rectangle the size and at the angle
  the camera saw. The change happens by itself, target by target, once a field is big enough to see (about 7 pixels
  across).

![Zoomed in on Cassiopeia: each night is a true-size field](images/12-sky-mid.png)

## Where each field comes from

Each night is placed by its **first light frame**, read once when the library is read (the same read as the Catalog;
later reads only open folders that changed).

- **Placed by plate solve** (a solid outline): the frame carries a plate solution (WCS). The field's center and its
  four corners come from the solution itself, distortion terms (SIP) included. The center is the middle of the frame,
  not the solution's reference point (CRVAL): on ASIAIR frames that point is often several arcminutes from the middle.
- **No solve: mount position** (a dashed outline): the frame has no plate solution, so it is placed where the mount
  said it pointed (RA and DEC in the header; MicroObservatory writes its target's position). The ASIAIR writes the
  mount's position **of the date** with no EQUINOX in the header; SHOBS-DATA brings it back to J2000 first, which
  moves it about 10′ to 20′ for nights shot now. N.I.N.A., MicroObservatory and Las Cumbres Observatory write J2000
  and are used as written. The size comes from the frame's pixel count, pixel size and focal length (the pixel size the
  ASIAIR writes already includes the binning), or from the program's own arcseconds-per-pixel value when it writes one
  (MicroObservatory). On ASIAIR frames the angle comes from ROTATOR, where the ASIAIR writes its solved image angle,
  so its unsolved frames still sit at the right angle. Other programs' frames (N.I.N.A. writes its rotator's own
  angle there, which is not the same thing) are drawn square to RA and Dec.
- **A night whose header gives no size** (no pixel size or focal length) is placed but has no field: zoomed in, it is a
  small dashed square at its place, beside its target's other nights.

A mount position is only as good as the mount's pointing: on John's library, precessed ASIAIR positions land within
1′ to 3′ of the plate solve, and MicroObservatory's target positions can be 15′ from where the frame really is.

**Nothing is flagged.** A field is drawn where it was, even when it is far from its target's other nights (a night
shot at the wrong place simply shows there, as its own dot). The map has no warnings.

**Nights with no position.** A night whose frames carry neither a plate solution nor RA and DEC cannot be placed.
Under the map, *3 nights with no position in the headers.* says how many, and **List them…** names them with their
folders. They are still in the Catalog and the Quality check as usual.

The same frames filed under two names (a night kept under each of a star's names, like *GSC 03308-00462* and
*2MASS J02481220+5052548*) are **one field**, and a star's spellings (*HD219134*, *HD 219134*) are one target.

## Moving around

| To | Do |
|---|---|
| Zoom in on a place | Turn the mouse wheel over it, or press **+** (twice as close each time) |
| Zoom out | Turn the wheel the other way, or press **−** |
| Move | Drag the map (once zoomed in; the whole sky stays put) |
| Go back to the whole sky | **Whole sky** (grayed when the whole sky is already showing) |
| Fit one target's nights in the view | Select it, then **Fit to target**, or double-click it |

Under the map, the line says how wide the view is (*About 23° across · north up, east to the left*). Zoomed in, the
grid is numbered along the bottom (RA) and the left edge (Dec).

![Zoomed in on HD 219134: 46 nights, its nights listed at the right](images/12-sky-zoom.png)

## Finding and coloring

- **Find a star** shows only the targets whose name, folder or note matches (as on the Catalog page).
- **Work** shows one kind of work: Exoplanet, Variables, Discovery or Unsorted.
- **Nights**: All, Last 30 days, Last 90 days, This year or Last year.
- **Color by Work** (blue Exoplanet, orange Variables, purple Discovery, green Other) or **Age** (yellow: a night in
  the last 30 days, orange: the last 12 months, gray: older). The key at the lower right says which.

## The panel on the right

With nothing selected, **In view** lists every target in the view and its number of nights, most nights first; the
status strip says the same (*Sky map: 8 targets, 56 nights in view.*). Click a target in the list to select it.

Click a target on the map (or in the list) to select it. The panel then shows:

- its **names**, how many **nights** at this place and their dates, the **frames** in them, the **field** size, the
  **camera** and how the fields were **placed** (plate solve, mount position, or some of each), and its center;
- its **nights**, newest first. Click the box in **Show** to hide a night's field on the map (click again to show
  it); a hidden night stays hidden until you show it again or read the library again.
- **Open night** opens the night picked in the list on its Catalog page (chapter 10); double-clicking a night does the
  same. **Open in Catalog** opens the Catalog with the target's name in Find a star.
- **Back to the list** goes back to In view.

Hovering over a target shows its names, nights and dates.

## Fainter stars: fetched once

Zoomed in close (a view about 30° across or less), the map shows stars down to magnitude 11.5: about 1.35 million stars
from the Tycho-2 and Gaia catalogs (AT-HYG, chapter 14), 13.5 MB. They are **not** in the program's zip. The first time
you zoom in that far, SHOBS-DATA fetches them once from the SHOBS-DATA releases on GitHub; the busy bar shows the
download (*Fetching the faint-star catalog: 6.2 of 13.5 MB…*). The file is checked (its size and SHA-256) and kept in
the SHOBS data folder (`.shobs\sky\sky_deep.bin`), so it is fetched only once for the PC, kept through updates, and
there for the other SHOBS programs.

Until it has arrived, or with no internet, the map shows the stars to magnitude 8 that come with the program, and a
line under the map says so (*Stars to magnitude 8 shown here: fainter stars come from a one-time download that needs
the internet.*). **Fetch it now** tries again.

---

Previous: [11. The quality check](11-quality-check.md) · Next: [13. With SHOBS-P, SHOBS-SCHED and SHOBS-FLUX](13-with-shobs-p-and-flux.md)
