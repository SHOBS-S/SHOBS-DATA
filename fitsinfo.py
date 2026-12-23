"""Reading FITS headers quickly (pure Python: the header blocks only), and what a frame is.

read_header(path) reads 2880-byte blocks up to the END card and returns the cards as a dict (keys upper case, values
as Python str / int / float / bool). It raises BadFits when the file is not FITS or has no END card (a truncated or
damaged file). data_bytes(header) is the size the primary data must have, from BITPIX and NAXISn."""
from __future__ import annotations

import gzip
import zlib
import os
import re
from datetime import datetime, timedelta, timezone

BLOCK = 2880
MAX_HEADER_BLOCKS = 200          # 576,000 bytes of header: far past any camera's


class BadFits(Exception):
    pass


class CutShort(BadFits):
    """The header has no END card: the file stops before its header does (cut short or damaged)."""


def _value(raw: str):
    raw = raw.strip()
    if not raw:
        return None
    if raw.startswith("'"):
        # a string: up to the closing quote ('' inside is one quote)
        out, i = [], 1
        while i < len(raw):
            c = raw[i]
            if c == "'":
                if i + 1 < len(raw) and raw[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                break
            out.append(c)
            i += 1
        return "".join(out).rstrip()
    v = raw.split("/", 1)[0].strip()
    if v == "T":
        return True
    if v == "F":
        return False
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v.replace("D", "E"))
    except ValueError:
        return v


def parse_header_bytes(data: bytes) -> tuple[dict, int]:
    """The cards of a FITS header held in data, and the header's length in bytes (whole blocks)."""
    if not data.startswith(b"SIMPLE  ="):
        raise BadFits("not a FITS file (no SIMPLE card)")
    cards: dict = {}
    last = None                                       # the key a CONTINUE card would extend (a long string)
    for b in range(min(len(data) // BLOCK, MAX_HEADER_BLOCKS)):
        block = data[b * BLOCK:(b + 1) * BLOCK]
        for i in range(0, BLOCK, 80):
            card = block[i:i + 80].decode("ascii", "replace")
            key = card[:8].strip().upper()
            if key == "END":
                return cards, (b + 1) * BLOCK
            if key == "CONTINUE" and card[8:10] != "= " and last and isinstance(cards.get(last), str) \
                    and cards[last].endswith("&"):
                more = _value(card[8:])
                cards[last] = cards[last][:-1] + (more if isinstance(more, str) else "")
                continue
            last = None
            if card[8:10] == "= " and key and key not in cards:
                cards[key] = _value(card[10:])
                last = key
            elif key == "HISTORY":
                cards["HISTORY"] = (cards.get("HISTORY") or "") + card[8:].strip() + "\n"
    raise CutShort("no END card in the header (the file is cut short or damaged)")


def read_header(path: str) -> dict:
    return read_header_info(path)[0]


GZ_EXT = (".fit.gz", ".fits.gz", ".fts.gz")      # MicroObservatory delivers its frames gzipped (.FITS.gz)


def is_gz(path: str) -> bool:
    return path.lower().endswith(GZ_EXT)


def open_frame(path: str):
    """A frame's bytes as they are in FITS: a .FITS.gz is read through gzip (its FITS bytes, unpacked)."""
    return gzip.open(path, "rb") if is_gz(path) else open(path, "rb")


_DTYPES = {8: ">u1", 16: ">i2", 32: ">i4", 64: ">i8", -32: ">f4", -64: ">f8"}


def picture_stats(path: str, step: int = 4) -> dict | None:
    """1.4.0 (#7): what a frame's picture looks like, from every step-th pixel of every step-th row (fast: the file is
    memory-mapped, not read whole): {"median", "noise" (1.4826 × MAD), "top" (the 99.99th percentile), "full" (the
    data's full scale, None for floating-point data)}. None when it can't be told (a .gz, no 2-D image, unreadable)."""
    if is_gz(path):
        return None
    try:
        import numpy as np
        h, hlen = read_header_info(path)
        bitpix = int(h.get("BITPIX") or 0)
        nx, ny = int(h.get("NAXIS1") or 0), int(h.get("NAXIS2") or 0)
        if int(h.get("NAXIS") or 0) < 2 or nx < 2 or ny < 2 or bitpix not in _DTYPES:
            return None
        if hlen + nx * ny * abs(bitpix) // 8 > os.path.getsize(path):
            return None
        m = np.memmap(path, dtype=_DTYPES[bitpix], mode="r", offset=hlen, shape=(ny, nx))
        try:
            s = np.asarray(m[::step, ::step], dtype=np.float64)
        finally:
            del m
        bscale, bzero = num(h, "BSCALE"), num(h, "BZERO")
        s = s * (bscale if bscale is not None else 1.0) + (bzero or 0.0)
        s = s[np.isfinite(s)]
        if s.size < 100:
            return None
        med = float(np.median(s))
        noise = float(np.median(np.abs(s - med)) * 1.4826)
        top = float(np.percentile(s, 99.99))
        if bitpix > 0:
            lo = -(2 ** (bitpix - 1)) if bitpix > 8 else 0
            hi = (2 ** bitpix - 1) if bitpix == 8 else 2 ** (bitpix - 1) - 1
            full = (hi - lo) * (bscale if bscale is not None else 1.0) if (bzero or 0.0) else hi * (bscale or 1.0)
        else:
            full = None
        return {"median": med, "noise": noise, "top": top, "full": full}
    except (OSError, ValueError, BadFits):
        return None


def picture_level(path: str, rows: int = 256) -> tuple[float, float] | None:
    """1.4.1: how bright a dark or bias frame is: (level, step) in the header's own units, from a band of rows across the
    middle (one short read, not the whole file). The level is a mean without the hot pixels, so a 12-bit camera's
    coarse values (16, 32, 48 ...) still give a fine level; step is the size of one of the camera's own counts. None when
    it can't be told (a .gz, floating-point data, no 2-D image, unreadable)."""
    if is_gz(path):
        return None
    try:
        import numpy as np
        h, hlen = read_header_info(path)
        bitpix = int(h.get("BITPIX") or 0)
        nx, ny = int(h.get("NAXIS1") or 0), int(h.get("NAXIS2") or 0)
        if int(h.get("NAXIS") or 0) < 2 or nx < 2 or ny < 2 or bitpix not in (8, 16, 32):
            return None
        n = min(ny, rows)
        size = abs(bitpix) // 8
        with open(path, "rb") as fh:
            fh.seek(hlen + (ny - n) // 2 * nx * size)
            raw = fh.read(n * nx * size)
        if len(raw) < n * nx * size:
            return None
        v = np.frombuffer(raw, dtype=_DTYPES[bitpix]).astype(np.int64)
        if v.size < 100:
            return None
        few = np.unique(v[::max(1, v.size // 20000)])
        step = float(np.gcd.reduce(np.diff(few))) if few.size > 1 else 1.0
        med = float(np.median(v))
        mad = float(np.median(np.abs(v - med))) * 1.4826
        good = v[np.abs(v - med) <= max(5.0 * mad, 3.0 * step)]
        bscale, bzero = num(h, "BSCALE"), num(h, "BZERO")
        k = bscale if bscale is not None else 1.0
        return float(good.mean()) * k + (bzero or 0.0), step * abs(k)
    except (OSError, ValueError, BadFits):
        return None


def gz_size(path: str) -> int:
    """The unpacked size of a .gz file from its trailer (ISIZE: the size modulo 4 GiB, far past any MOBS frame)."""
    with open(path, "rb") as fh:
        fh.seek(-4, os.SEEK_END)
        return int.from_bytes(fh.read(4), "little")


def gz_length(path: str) -> int:
    """The unpacked length of a .gz file counted by reading it through (for when the trailer can't be trusted: a
    file of several gzip members, or zero padding after the end). A damaged stream counts what came out of it."""
    n = 0
    try:
        with gzip.open(path, "rb") as fh:
            while True:
                b = fh.read(1 << 20)
                if not b:
                    break
                n += len(b)
    except (EOFError, OSError, zlib.error):
        pass
    return n


def read_header_info(path: str) -> tuple[dict, int]:
    """(the header's cards, the header's length in bytes)."""
    try:
        with open_frame(path) as fh:
            return _read_header_from(fh)
    except (EOFError, gzip.BadGzipFile, OSError) as exc:
        if is_gz(path):
            raise BadFits(f"the .gz file can't be unpacked ({exc.__class__.__name__})") from None
        raise


def _read_header_from(fh) -> tuple[dict, int]:
    data = b""
    while True:
        chunk = fh.read(BLOCK * 4)
        if not chunk:
            break
        data += chunk
        if b"END     " in data or len(data) >= BLOCK * MAX_HEADER_BLOCKS:
            try:
                return parse_header_bytes(data)
            except BadFits:
                if len(data) >= BLOCK * MAX_HEADER_BLOCKS:
                    raise
    return parse_header_bytes(data)


def data_bytes(h: dict) -> int:
    """Bytes of primary data the header promises (not counting the padding to a whole block)."""
    try:
        n = int(h.get("NAXIS") or 0)
        if n <= 0:
            return 0
        count = 1
        for i in range(1, n + 1):
            count *= int(h.get(f"NAXIS{i}") or 0)
        bitpix = int(h.get("BITPIX") or 0)
    except (TypeError, ValueError):
        raise BadFits("the header's NAXIS or BITPIX is not a number") from None
    if bitpix not in (8, 16, 32, 64, -32, -64) or count < 0:
        raise BadFits(f"the header's BITPIX ({bitpix}) or NAXIS is not a FITS value")
    return abs(bitpix) // 8 * count


# ---- what a frame is ---------------------------------------------------------------------------------------------
KINDS = ("light", "flat", "darkflat", "dark", "bias")


def frame_kind(h: dict, name: str = "") -> str | None:
    """light / flat / darkflat / dark / bias from IMAGETYP (or the file name's prefix when there is none)."""
    t = str(h.get("IMAGETYP") or h.get("FRAMETYP") or h.get("FRAME") or "").strip().lower()
    if not t and is_mobs(h, name):                    # MicroObservatory writes no frame type: its darks are named
        dark = "dark" in os.path.basename(name).lower() or "dark" in str(h.get("OBJECT") or "").lower() \
            or str(h.get("FILTER") or "").strip().lower() == "opaque"   # Dark-C-…, shot through the Opaque filter
        return "dark" if dark else "light"
    if not t:
        t = os.path.basename(name).lower()
    if "flat" in t:
        return "darkflat" if "dark" in t else "flat"
    if "bias" in t or "offset" in t or "zero" in t:
        return "bias"
    if "dark" in t:
        return "dark"
    if "light" in t or "science" in t or "object" in t:
        return "light"
    return None


def num(h: dict, *keys):
    """The first of keys that holds a plain number."""
    for k in keys:
        v = h.get(k)
        if v is None or isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(str(v).strip())
        except ValueError:
            continue
    return None


def sexagesimal(text) -> float | None:
    """'-81 56 24' or '-81:56:24' → -81.94 (the units of the first field); None if it is not that."""
    parts = str(text or "").strip().replace(":", " ").split()
    if not 2 <= len(parts) <= 3:
        return None
    try:
        sign = -1.0 if parts[0].startswith("-") else 1.0
        vals = [abs(float(parts[0]))] + [float(x) for x in parts[1:]]
    except ValueError:
        return None
    return sign * (vals[0] + vals[1] / 60 + (vals[2] / 3600 if len(vals) > 2 else 0))


def is_mobs(h: dict, name: str = "") -> bool:
    """A MicroObservatory frame (Harvard-Smithsonian's robotic telescopes, as Exoplanet Watch delivers them)."""
    words = " ".join(str(h.get(k) or "") for k in ("CREATOR", "ORIGIN", "REFERENC", "OBSERVAT")).lower()
    return "microobservatory" in words or os.path.basename(name).upper().startswith("MOBS_")


def longitude(h: dict, name: str = "") -> float | None:
    """The site longitude in degrees (east positive): SITELONG / LONG-OBS / OBSGEO-L, as a number or 'dd mm ss'.
    MicroObservatory's LONGITUD is west-positive (110.88 at Whipple, Arizona), so it is turned round; one already
    written negative is taken as east-positive (both MOBS sites are west), and 'dd mm ss' is read too."""
    if is_mobs(h, name):
        v = num(h, "LONGITUD")
        if v is None and h.get("LONGITUD") is not None:
            v = sexagesimal(h.get("LONGITUD"))
        if v is not None and 0 < v < 180:
            return -v
        if v is not None and -180 < v < 0:
            return v
    for k in ("SITELONG", "LONG-OBS", "OBSGEO-L"):
        v = num(h, k)
        if v is None and h.get(k) is not None:
            v = sexagesimal(h.get(k))
        if v is not None:
            if v == 0 and _unset_latitude(h):         # 1.1.0 (DATA-10c): 0, 0 is "not set", not the Gulf of Guinea
                return None
            return v
    return None


def _unset_latitude(h: dict) -> bool:
    for k in ("SITELAT", "LAT-OBS", "OBSGEO-B"):
        v = num(h, k)
        if v is None and h.get(k) is not None:
            v = sexagesimal(h.get(k))
        if v is not None:
            return v == 0
    return False


_OFFSET = re.compile(r"(?<=\d)\s?([+-])(\d\d)(?::?(\d\d))?$")   # '-0700', '-07:00', '-07', ' -0700'


def _parse_when(v: str) -> datetime | None:
    v = v.strip().replace("Z", "")
    shift = timedelta(0)
    m = _OFFSET.search(v) if len(v) > 16 and re.search(r"[T ]\d\d:\d\d", v) else None
    if m:                                             # '+00:00', or a local time with its offset: MicroObservatory
        sign = 1 if m.group(1) == "+" else -1         # writes '2020-02-07T00:48:39.949-0700' (local time, LT)
        hh, mm = int(m.group(2)), int(m.group(3) or 0)
        if hh > 14 or mm > 59:                        # no real offset: the time can't be trusted
            return None
        shift = sign * timedelta(hours=hh, minutes=mm)
        v = v[:m.start()]
    if "T" not in v and " " in v:
        v = v.replace(" ", "T", 1)
    if "." in v:
        head, frac = v.split(".", 1)
        v = head + "." + (frac + "000000")[:6]
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(v, fmt).replace(tzinfo=timezone.utc) - shift
        except ValueError:
            continue
    return None


def date_obs_info(h: dict) -> tuple[datetime | None, bool]:
    """(DATE-OBS as an aware UTC datetime, date_only). An old-style date-only DATE-OBS takes its time from TIME-OBS /
    UT / UTSTART when one of those reads as hh:mm[:ss]; when none does, the date alone (date_only True)."""
    v = str(h.get("DATE-OBS") or h.get("DATE_OBS") or "").strip()
    if not v:
        return None, False
    if len(v) == 10:
        for k in ("TIME-OBS", "UT", "UTSTART"):
            t = str(h.get(k) or "").strip()
            if t and ":" in t:
                got = _parse_when(f"{v}T{t}")
                if got is not None:
                    return got, False
        d = _parse_when(v)
        return d, d is not None
    return _parse_when(v), False


def date_obs(h: dict) -> datetime | None:
    """DATE-OBS as an aware UTC datetime (FITS DATE-OBS is UTC), or None."""
    return date_obs_info(h)[0]


def ra_dec(h: dict) -> tuple[float | None, float | None]:
    """Pointing in degrees: the plate solution's centre (CRVAL) when there is one, else RA/DEC (degrees, or
    sexagesimal 'hh mm ss' / 'dd mm ss' strings, as some programs write OBJCTRA/OBJCTDEC)."""
    ra, dec = num(h, "CRVAL1"), num(h, "CRVAL2")
    if ra is not None and dec is not None and str(h.get("CTYPE1", "")).upper().startswith("RA"):
        return ra % 360.0, dec
    ra, dec = num(h, "RA"), num(h, "DEC")
    if ra is not None and dec is not None:
        return ra % 360.0, dec
    if isinstance(h.get("RA"), str) and isinstance(h.get("DEC"), str):     # 'hh mm ss' (hours) and 'dd mm ss'
        r, d = sexagesimal(h["RA"]), sexagesimal(h["DEC"])
        if r is not None and d is not None:
            return (15.0 * r) % 360.0, d
    sra, sdec = h.get("OBJCTRA"), h.get("OBJCTDEC")
    if isinstance(sra, str) and isinstance(sdec, str):
        try:
            p = [float(x) for x in sra.replace(":", " ").split()]
            q = sdec.replace(":", " ").split()
            sign = -1.0 if q[0].startswith("-") else 1.0
            qd = [abs(float(q[0]))] + [float(x) for x in q[1:]]
            ra = 15.0 * (p[0] + (p[1] if len(p) > 1 else 0) / 60 + (p[2] if len(p) > 2 else 0) / 3600)
            dec = sign * (qd[0] + (qd[1] if len(qd) > 1 else 0) / 60 + (qd[2] if len(qd) > 2 else 0) / 3600)
            return ra % 360.0, dec
        except (ValueError, IndexError):
            pass
    return None, None


CAL_STRONG = ("imagecalibration", "dark subtract", "dark-subtract", "darksubtract", "dark correct", "bias correct",
              "flat correct", "flat-correct", "flat field", "flat-field", "flatfield", "flat divid", "bias subtract",
              "bias-subtract", "master dark", "master flat", "master bias", "ccdproc", "calibration frames applied")
CAL_WEAK = ("calibrated with", "calibrated using", "calibrated by")
NOT_CAL = ("uncalibrat", "not calibrat", "non-calibrat", "not been calibrat", "not yet calibrat")
OTHER_CAL = ("astrometr", "photometric", "wcs", "plate solv", "zero point", "zeropoint", "flux", "mount")


def precalibrated(h: dict) -> str:
    """Why a frame looks already calibrated (dark/flat applied or a master), or "" for a raw frame. In HISTORY a
    calibration program's own words count (ImageCalibration, "dark subtracted", "flat fielded", AstroImageJ's
    "Dark corrected with", "master dark"…), even beside a WCS note; "calibrated with / using / by" counts only when
    the line is not about an astrometric, photometric, flux or mount calibration; a bare "calibrated",
    "uncalibrated" and "not (yet / been) calibrated" never count."""
    if str(h.get("CALSTAT") or "").strip():
        return f"CALSTAT '{str(h.get('CALSTAT')).strip()}' in the header"
    t = str(h.get("IMAGETYP") or h.get("FRAMETYP") or "").lower()
    if "master" in t or ("calibrated" in t and "uncalibrated" not in t):
        return f"IMAGETYP '{h.get('IMAGETYP') or h.get('FRAMETYP')}'"
    for line in str(h.get("HISTORY") or "").lower().splitlines():
        if any(w in line for w in NOT_CAL):
            continue
        if any(w in line for w in CAL_STRONG):
            return "a calibration HISTORY line in the header"
        if any(w in line for w in CAL_WEAK) and not any(re.search(r"\b" + re.escape(w), line) for w in OTHER_CAL):
            return "a calibration HISTORY line in the header"
    return ""


def header_cards(data: bytes) -> list[str]:
    """The header's cards in order, up to END (END and blank cards left out)."""
    _h, hlen = parse_header_bytes(data)
    out = []
    for i in range(0, hlen, 80):
        c = data[i:i + 80].decode("ascii", "replace")
        if c[:8].strip().upper() == "END":
            break
        if c.strip():
            out.append(c)
    return out


# ---- rewriting a header card (the library copy only; never the original) ---------------------------------------
def _card(key: str, value: str, comment: str = "") -> bytes:
    """One 80-character card holding a string value."""
    v = value.encode("ascii", "replace").decode("ascii")[:66]
    while len(v.replace("'", "''")) > 66:             # cut whole characters until the doubled quotes fit the card
        v = v[:-1]
    v = v.replace("'", "''")
    sval = "'" + v.ljust(8) + "'"
    text = f"{key.upper():<8}= {sval:<20}"
    if comment and len(text) + 3 < 80:
        text += " / " + comment
    return text[:80].ljust(80).encode("ascii", "replace")


def card_holds(value: str) -> bool:
    """True when a string card can hold value whole (ASCII, and short enough with its quotes doubled)."""
    try:
        value.encode("ascii")
    except UnicodeEncodeError:
        return False
    return len(value.replace("'", "''")) <= 60


def set_type(data: bytes, new_type: str, old_type: str, obj: str = "") -> bytes:
    """1.4.0 (#7): data (a whole FITS file) with IMAGETYP set to new_type, the type as shot kept as ORIGTYPE (an
    ORIGTYPE already there is left as it is: it holds the first type), and OBJECT added as obj when the header has no
    OBJECT (the ASIAIR writes none in Flat mode). The pixel data is not touched: it follows the header unchanged (one
    more 2880-byte header block when the last one is full)."""
    head, hlen = parse_header_bytes(data)
    hdr = bytearray(data[:hlen])
    end_at = None
    typ_at = obj_at = None
    for i in range(0, hlen, 80):
        key = hdr[i:i + 8].decode("ascii", "replace").strip().upper()
        if key == "END":
            end_at = i
            break
        if key == "IMAGETYP" and typ_at is None and hdr[i + 8:i + 10] == b"= ":
            typ_at = i
        if key == "OBJECT" and obj_at is None and hdr[i + 8:i + 10] == b"= ":
            obj_at = i
    if end_at is None:
        raise BadFits("no END card in the header")
    new_card = _card("IMAGETYP", new_type, "set by SHOBS-DATA: lights saved as flats")
    add = []
    if typ_at is not None:
        hdr[typ_at:typ_at + 80] = new_card
    else:
        add.append(new_card)
    if "ORIGTYPE" not in head:
        add.append(_card("ORIGTYPE", old_type, "IMAGETYP as shot"))
    if obj and not str(head.get("OBJECT") or "").strip():       # none, or a blank card (Fable 140-4): filled in
        obj_card = _card("OBJECT", obj, "set by SHOBS-DATA from the pointing")
        if obj_at is not None:
            hdr[obj_at:obj_at + 80] = obj_card
        else:
            add.append(obj_card)
    if add:
        tail = b"".join(add) + b"END".ljust(80)
        body = bytes(hdr[:end_at]) + tail
        size = -(-len(body) // BLOCK) * BLOCK
        hdr = bytearray(body.ljust(size, b" "))
    return bytes(hdr) + data[hlen:]


def set_object(data: bytes, new: str, old: str) -> bytes:
    """data (a whole FITS file) with OBJECT set to new and the old name kept as ORIGOBJ (an ORIGOBJ already there is
    left as it is: it holds the first name). The pixel data is not touched: it follows the header unchanged (one more
    2880-byte header block when the last one is full)."""
    head, hlen = parse_header_bytes(data)
    hdr = bytearray(data[:hlen])
    end_at = None
    obj_at = None
    has_orig = "ORIGOBJ" in head
    for i in range(0, hlen, 80):
        key = hdr[i:i + 8].decode("ascii", "replace").strip().upper()
        if key == "END":
            end_at = i
            break
        if key == "OBJECT" and obj_at is None and hdr[i + 8:i + 10] == b"= ":
            obj_at = i
    if end_at is None:
        raise BadFits("no END card in the header")
    new_card = _card("OBJECT", new, "fixed by SHOBS-DATA from the pointing")
    add = []
    if obj_at is not None:
        hdr[obj_at:obj_at + 80] = new_card
        j = obj_at + 80                               # a long OBJECT's CONTINUE cards belong to the old name
        while j < end_at and hdr[j:j + 8].decode("ascii", "replace").strip().upper() == "CONTINUE":
            hdr[j:j + 80] = b" " * 80
            j += 80
    else:
        add.append(new_card)
    if not has_orig:
        add.append(_card("ORIGOBJ", old, "OBJECT as shot"))
    if add:
        tail = b"".join(add) + b"END".ljust(80)
        body = bytes(hdr[:end_at]) + tail
        size = -(-len(body) // BLOCK) * BLOCK
        hdr = bytearray(body.ljust(size, b" "))
    return bytes(hdr) + data[hlen:]
