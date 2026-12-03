"""The Work guess for a new target: Exoplanet, Variables or Discovery (John, 30 Nov 2026: a first guess the user can
change before copying).

  1. a planet-style name (WASP-12 b, TOI-2046 b, HAT-P-32b, HD 219134 b, KELT-16 b…) → Exoplanet
  2. a star VSX knows (AAVSO's Variable Star Index) → Variables
  3. anything else → Discovery
A target already in the library keeps its folder (and so its Work); that match is made in ingest.py, before this.
Answers are cached per name in ~/.shobs/data_work_cache.json; a lookup that fails (no network, a busy service) is not
cached and the guess falls through to Discovery, which the user can change."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

import settings

WORKS = ("Exoplanet", "Variables", "Discovery")

# survey/catalog prefixes that name planets, then a number, then the planet letter (with or without a space)
_PLANET_PREFIX = re.compile(
    r"^(wasp|hat-?p|hats|toi|kelt|tres|xo|qatar|corot|k2|kepler|koi|ngts|wts|kps|mascara|kelt|wendelstein|gj|lhs|ltt|"
    r"hd|hip|tic|tyc|gpx|hip|epic|ogle|pots|harps|bd|toi|tois)[\s\-_]*[\d.\-+]+\s*[b-h]$", re.I)
_LETTER = re.compile(r"[\d)]\s*[b-h]$", re.I)


# planet-survey names that only ever name planet hosts, even without the planet's letter (MicroObservatory frames say
# OBJECT = 'WASP-43', the star): the general catalogs (HD, HIP, TYC, GJ, BD…) are left out, they name any star
_HOST_PREFIX = re.compile(r"^(wasp|hat-?p|hats|toi|kelt|tres|xo|qatar|corot|k2|kepler|koi|ngts|wts|kps|mascara)"
                          r"[\s\-_]*\d+[\d.]*$", re.I)


def looks_like_host(name: str) -> bool:
    return bool(_HOST_PREFIX.match((name or "").strip()))


def looks_like_planet(name: str) -> bool:
    n = (name or "").strip()
    if not n:
        return False
    return bool(_PLANET_PREFIX.match(n)) or bool(re.search(r"\d\s+[b-h]$", n))


def _cache() -> dict:
    try:
        with open(settings.work_cache_path(), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _remember(name: str, work: str) -> None:
    c = _cache()
    c[name.strip().lower()] = work
    try:
        settings.write_json(settings.work_cache_path(), c)
    except OSError:
        pass


VSX_URL = "https://www.aavso.org/vsx/index.php?view=api.object&format=json&ident="


def in_vsx(name: str, timeout: float = 6.0) -> bool | None:
    """True when VSX knows this star, False when it answers that it doesn't, None when it can't be asked."""
    try:
        req = urllib.request.Request(VSX_URL + urllib.parse.quote(name), headers={"User-Agent": settings.WRITTEN_BY})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(200000).decode("utf-8", "replace")
        got = json.loads(body)
    except Exception as exc:                 # no network, a Cloudflare page, a busy service: no answer
        settings.log(f"VSX lookup for {name!r} gave no answer: {exc!r}")
        return None
    obj = got.get("VSXObject") if isinstance(got, dict) else None
    return bool(obj) and bool(obj.get("Name") or obj.get("AUID"))


def guess_work(name: str, ask_vsx=in_vsx) -> tuple[str, str]:
    """(work, why) for a target name not yet in the library."""
    n = (name or "").strip()
    if not n:
        return "Discovery", "no OBJECT name in the frames"
    if looks_like_planet(n):
        return "Exoplanet", "planet-style name"
    if looks_like_host(n):
        return "Exoplanet", "a planet survey's star"
    cached = _cache().get(n.lower())
    if cached in WORKS:
        return cached, "known from an earlier lookup"
    ans = ask_vsx(n)
    if ans is True:
        _remember(n, "Variables")
        return "Variables", "a VSX star"
    if ans is False:
        _remember(n, "Discovery")
        return "Discovery", "not a planet, not in VSX"
    return "Discovery", "VSX did not answer, so this is only a guess"
