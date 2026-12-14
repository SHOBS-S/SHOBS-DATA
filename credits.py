"""SHOBS-DATA credits: the copyright line, how to cite SHOBS-DATA, and every service and library it uses (the Credits
and sources page; same layout as SHOBS-P's, SHOBS-SCHED's and SHOBS-FLUX's). 1.0.0 (John, 3 Dec 2026)."""
from __future__ import annotations

COPYRIGHT = "© 2026 Shiloh Hill Observatory"
LICENSE_LINE = ("SHOBS-DATA is free software under the GNU General Public License, version 3 or later; it comes "
                "with NO WARRANTY. See the LICENSE file.")

# SHOBS-DATA's Zenodo concept DOI (all versions; resolves to the newest). 1.0.1: Zenodo archived 1.0.0 on 4 Dec 2026
# (that version's own DOI is 10.5281/zenodo.24841137). Without a DOI the citation names the repository.
# The ASCL id once ASCL lists it.
CITATION_DOI = "10.5281/zenodo.24841136"
ASCL_ID = ""
REPO_URL = "https://github.com/SHOBS-S/SHOBS-DATA"


def citation_text(version: str) -> str:
    # 1.0.1: same form as SHOBS-P's and SHOBS-FLUX's citations ("Zenodo, doi:… (all versions)")
    where = ", ".join(x for x in (f"Zenodo, doi:{CITATION_DOI} (all versions)" if CITATION_DOI else "",
                                  f"ascl:{ASCL_ID}" if ASCL_ID else "") if x) or REPO_URL
    return (f"Armbrust, J. W., and Shiloh Hill Observatory, SHOBS-DATA: Shiloh Hill Observatory Data Ingest and "
            f"Library, version {version}, {where}")


# (section, [(name, used for, citation / acknowledgement, web address)])
CREDITS = [
    ("Services", [
        ("SIMBAD (through CDS Sesame)", "The quality check's target position (with proper motion) when the target's "
         "name carries no coordinates; each answer is remembered.",
         "Wenger, M. et al. 2000, A&AS 143, 9. This research has made use of the SIMBAD database, operated at CDS, "
         "Strasbourg, France.", "https://simbad.cds.unistra.fr"),
        ("AAVSO VSX", "Whether a new target is a known variable star (its first guess of the Work folder).",
         "Watson, C. L. et al. 2006, SASS 25, 47.", "https://www.aavso.org/vsx"),
    ]),
    ("SHOBS apps", [   # 1.1.0 (Fable review X-19): the section name all four apps use
        ("SHOBS-P", "The library layout (target / night / Lights, Flats, Output) and the night-folder convention "
         "SHOBS-DATA files frames into; SHOBS-P reads each night's quality check.",
         "Armbrust, J. W., and Shiloh Hill Observatory, SHOBS-P: Shiloh Hill Observatory Photometry, Zenodo, "
         "doi:10.5281/zenodo.23417063 (all versions).", "https://github.com/SHOBS-S/SHOBS-P"),
        ("SHOBS-FLUX", "The camera profile whose linear limit the quality check uses (when there is one).",
         "Armbrust, J. W., and Shiloh Hill Observatory, SHOBS-FLUX: Shiloh Hill Observatory Optical System "
         "Characterization, Zenodo, doi:10.5281/zenodo.24115980 (all versions).", "https://github.com/SHOBS-S/SHOBS-FLUX"),
    ]),
    ("Sky map data", [   # 1.3.0: the Sky map's offline chart (skydata/README.md has the licenses in full)
        ("AT-HYG v4.0 (Augmented Tycho-HYG)", "The Sky map's stars (to magnitude 8 in the program, to 11.5 in the "
         "faint-star catalog fetched once per PC) and its Milky Way glow, which SHOBS-DATA makes from the star "
         "counts. Under CC BY-SA 4.0; the derived files are shared under the same license.",
         "Nash, D., AT-HYG (astronexus), CC BY-SA 4.0, from Tycho-2 and Hipparcos (ESA 1997, ESA SP-1200) and Gaia "
         "DR3. This work has made use of data from the European Space Agency (ESA) mission Gaia, processed by the "
         "Gaia Data Processing and Analysis Consortium (DPAC).", "https://codeberg.org/astronexus/athyg"),
        ("d3-celestial", "The constellation figures (after the IAU's) and name positions on the Sky map.",
         "Frohn, O., d3-celestial, Copyright (c) 2015, BSD-3-Clause license.",
         "https://github.com/ofrohn/d3-celestial"),
    ]),
    ("Libraries", [
        ("Astropy", "Reading FITS headers and pixel data, and the frames' plate solutions (WCS).",
         "Astropy Collaboration 2013, A&A 558, A33; 2018, AJ 156, 123; 2022, ApJ 935, 167.", "https://www.astropy.org"),
        ("NumPy", "Every pixel calculation.", "Harris, C. R. et al. 2020, Nature 585, 357.", "https://numpy.org"),
        ("SciPy", "Finding and measuring the stars in the quality check.",
         "Virtanen, P. et al. 2020, Nature Methods 17, 261.", "https://scipy.org"),
        ("Python and Tkinter", "The program and its window.", "Python Software Foundation.", "https://www.python.org"),
    ]),
]


def credits_text() -> str:
    out = []
    for section, rows in CREDITS:
        out.append(section.upper())
        out.append("")
        for name, used, cite, url in rows:
            out.append(name)
            out.append(f"  Used for: {used}")
            out.append(f"  Cite: {cite}")
            if url:
                out.append(f"  {url}")
            out.append("")
    return "\n".join(out).rstrip() + "\n"
