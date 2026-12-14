# Sky map data (SHOBS-DATA 1.3.0)

These files are the Sky map's offline chart. They are made by `tools/build_sky_data.py` from the two sources below
and are **data, not code**: they are under their own licenses, not SHOBS-DATA's GPL.

| File | What it holds | Made from | License |
|---|---|---|---|
| `sky_stars.bin.gz` | 42,138 stars to magnitude 8.0 (RA, Dec J2000; V or VT magnitude), packed | AT-HYG v4.0 | CC BY-SA 4.0 |
| `sky_milkyway.bin.gz` | the Milky Way's glow: density of stars of magnitude 9 to 11.5 on a 0.5° grid, smoothed and log-scaled (made here) | AT-HYG v4.0 | CC BY-SA 4.0 |
| `sky_lines.json` | the 88 constellations' stick figures and name positions | d3-celestial | BSD-3-Clause |
| `sky_deep.bin` (not here: downloaded once per PC into `~/.shobs/sky/`) | 1,350,463 stars from magnitude 8.0 to 11.5 in 2° cells | AT-HYG v4.0 | CC BY-SA 4.0 |

## AT-HYG v4.0 (Augmented Tycho-HYG)

David Nash (astronexus), https://codeberg.org/astronexus/athyg, licensed under the Creative Commons
Attribution-ShareAlike 4.0 International License (https://creativecommons.org/licenses/by-sa/4.0/). AT-HYG combines
the Tycho-2 and Hipparcos catalogues (ESA 1997, The Hipparcos and Tycho Catalogues, ESA SP-1200), Gaia Data Release 3,
the Yale Bright Star Catalog and the Gliese-Jahreiss catalog. This work has made use of data from the European Space
Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis
Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the DPAC has been provided by
national institutions, in particular the institutions participating in the Gaia Multilateral Agreement.

**Changes made here:** only the position (RA, Dec), and magnitude of each star are kept; RA is converted from hours to
degrees; stars are split at magnitude 8.0 and cut at 11.5, packed into a binary format, and the faint set is sorted into
2° sky cells. The Milky Way glow is new work derived from the star counts. These derived files are shared under the
same license, CC BY-SA 4.0.

## d3-celestial constellation lines

Copyright (c) 2015, Olaf Frohn. All rights reserved. https://github.com/ofrohn/d3-celestial (constellation figures
after the IAU's). Converted here to RA 0..360° and kept as plain point lists.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following
   disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following
   disclaimer in the documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote
   products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
