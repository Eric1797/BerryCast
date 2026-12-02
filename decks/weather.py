"""Weather from Open-Meteo (free, no key; only the latitude and longitude are sent)."""

import json
import threading
import time
import urllib.parse
import urllib.request

from .config import BASE, load_cfg, write_json
from .standby import SB


WX = {"data": None, "ts": 0, "loc": None, "err": None, "force": False}
WX_EVT = threading.Event()
WX_CACHE = BASE + "/weather.json"


def fetch_weather(lat, lon):
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
           "&current=temperature_2m,apparent_temperature,weather_code,is_day,wind_speed_10m,relative_humidity_2m"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,sunshine_duration,"
           "wind_speed_10m_max&past_days=3&forecast_days=4&timezone=auto")
    with urllib.request.urlopen(url, timeout=15) as r:
        j = json.load(r)
    c, d = j["current"], j["daily"]
    return {"temp": c["temperature_2m"], "feels": c["apparent_temperature"], "code": c["weather_code"],
            "day": c["is_day"], "wind": c["wind_speed_10m"], "hum": c["relative_humidity_2m"],
            "days": [{"date": d["time"][i], "code": d["weather_code"][i], "hi": d["temperature_2m_max"][i],
                      "lo": d["temperature_2m_min"][i], "rain": d["precipitation_sum"][i] or 0,
                      "sun": (d["sunshine_duration"][i] or 0) / 3600, "wind": d["wind_speed_10m_max"][i] or 0}
                     for i in range(len(d["time"]))]}


def geocode(q):
    url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(
        {"name": q, "count": 6, "language": "en", "format": "json"})
    with urllib.request.urlopen(url, timeout=10) as r:
        j = json.load(r)
    return [{"name": x["name"], "admin": x.get("admin1", ""), "country": x.get("country", ""),
             "lat": x["latitude"], "lon": x["longitude"]} for x in j.get("results", [])]


def wx_now(cfg):
    """Weather to show: only if enabled, for the configured place, and not older than 3 hours."""
    w = cfg["weather"]
    same = WX["loc"] == (round(w["lat"], 4), round(w["lon"], 4))
    return WX["data"] if w["enabled"] and WX["data"] and same and time.time() - WX["ts"] < 3 * 3600 else None


def weather_loop():
    try:
        with open(WX_CACHE) as f:  # show the last known weather right after a reboot
            c = json.load(f)
        WX.update(data=c["data"], ts=c["ts"], loc=tuple(c["loc"]))
        if "rain" not in WX["data"]["days"][0]:
            WX["ts"] = 0  # cache from before the weather deck existed: refetch now
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        pass
    retry_at = 0
    while True:
        w = load_cfg()["weather"]
        loc = (round(w["lat"], 4), round(w["lon"], 4))
        if w["enabled"] and not SB["on"] and time.time() >= retry_at and (WX["force"] or loc != WX["loc"] or time.time() - WX["ts"] > 900):
            try:
                WX.update(data=fetch_weather(*loc), ts=time.time(), loc=loc, err=None, force=False)
                write_json(WX_CACHE, {"data": WX["data"], "ts": WX["ts"], "loc": loc})
            except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
                WX.update(err=f"{type(e).__name__}: {e}"[:100], force=False)
                retry_at = time.time() + 120
        WX_EVT.wait(20)
        WX_EVT.clear()
