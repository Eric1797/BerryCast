"""Live aircraft near Kuwait from the adsb.lol community feed (free, no key)."""

import json
import time
import urllib.request

from .config import load_cfg
from .standby import SB


KW = (29.3375, 47.9689)  # Kuwait International Airport
PL = {"ts": 0, "ac": [], "err": None, "wanted": 0}


def fetch_planes(lat, lon, radius):
    req = urllib.request.Request(f"https://api.adsb.lol/v2/point/{lat:.4f}/{lon:.4f}/{radius}",
                                 headers={"User-Agent": "decks-tv-board/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        j = json.load(r)
    out = []
    for a in j.get("ac", []):
        if "lat" in a and "lon" in a:
            alt = a.get("alt_baro")
            out.append({"call": (a.get("flight") or "").strip() or a.get("hex", "?"), "type": a.get("t") or "",
                        "alt": alt if isinstance(alt, (int, float)) else None, "ground": alt == "ground",
                        "gs": a.get("gs"), "track": a.get("track"), "lat": a["lat"], "lon": a["lon"], "dst": a.get("dst")})
    return out


def plane_stats(ac):
    air = [a for a in ac if not a["ground"]]
    pick = lambda pool, key, f: f((a for a in pool if a[key] is not None), key=lambda a: a[key], default=None)
    return {"total": len(ac), "air": len(air), "ground": len(ac) - len(air), "highest": pick(air, "alt", max),
            "fastest": pick(air, "gs", max), "nearest": pick(air, "dst", min)}


def planes_loop():
    while True:
        cfg = load_cfg()
        if not SB["on"] and (cfg["decks"]["planes"]["show"] or time.time() - PL["wanted"] < 600):  # only poll when in use
            try:
                PL.update(ac=fetch_planes(*KW, cfg["planes"]["radius"]), ts=time.time(), err=None)
            except (OSError, ValueError, KeyError, TypeError) as e:
                PL["err"] = f"{type(e).__name__}: {e}"[:100]
        time.sleep(45)
