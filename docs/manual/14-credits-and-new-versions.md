# 14. Credits, citing and new versions

## Credits and sources

The **Credits and sources** button at the bottom of the sidebar opens a page listing every service, SHOBS app and
library SHOBS-DATA uses, with the citation each asks for (the sister apps are under **SHOBS apps**, as in the other
three programs). **Sky map data** (1.3.0) names the sources of the Sky map's chart (chapter 12): AT-HYG (the stars,
from the Tycho-2, Hipparcos and Gaia catalogs, under the CC BY-SA 4.0 license) and d3-celestial (the constellation
figures, BSD license); the Milky Way's glow is made by SHOBS-DATA from AT-HYG's star counts. Their licenses are in
full in `skydata\README.md` in the program folder. **Save credits as text…** writes the whole page to a text file;
**Back** returns to the page you were on.

![The Credits and sources page](images/13-credits.png)

## How to cite SHOBS-DATA

The page shows the citation for the version you have, for example:

*Armbrust, J. W., and Shiloh Hill Observatory, SHOBS-DATA: Shiloh Hill Observatory Data Ingest and Library, version
1.3.0, Zenodo, doi:10.5281/zenodo.24841136 (all versions)*

That DOI is Zenodo's *concept* DOI: it stands for every version of SHOBS-DATA and always opens the newest, so it is the
one to cite. Each release also has its own DOI on its Zenodo page (1.0.0's is 10.5281/zenodo.24841137) if you need
to name the exact version you used. `CITATION.cff` in the program folder has the same details for citation tools.

## New versions

At start, a few seconds after the window opens, SHOBS-DATA asks GitHub whether a newer release is out, at most once a
day. Nothing about you is sent, and it never downloads or installs anything. When there is one, a link on the right of
the status strip says so, for example **SHOBS-DATA 1.3.0 is available — click for details** (with room on the strip,
it names the release's main new feature instead). When the release lists what it brings, clicking the link opens a
**New version** window with that list and **Open release page**; otherwise it opens the release page itself, where
the zip and this manual are. Install it the way you installed this one: your library and settings are kept.

With no internet, or if GitHub does not answer, nothing is shown. To stop the check, untick **Check for new versions
at start** on the Credits and sources page.

---

Previous: [13. With SHOBS-P, SHOBS-SCHED and SHOBS-FLUX](13-with-shobs-p-and-flux.md) · Next: [15. Words used in this manual](15-glossary.md)
