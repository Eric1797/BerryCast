"""The web server on port 80: JSON API, the control UI, and the status report."""

import datetime as dt
import glob
import gzip
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer

from PIL import Image

from .aircraft import PL, plane_stats
from .cast import CAST, CAST_BG, cast_active, cast_image, cast_random, cast_text
from .cec import KEYS, TV, cec_running, cec_send
from .config import CONF, CTRL, LOCK, PHOTOS, PHOTO_RE, PREVIEW, UI, isint, load_cfg, mtime, update_cfg
from .framebuffer import fb_geometry
from .frames import deck_jpeg
from .gsync import G, GPOOL, g_connect, g_job, g_off, g_on, g_sync, gload
from .network import NET, add_device, del_device, discover
from .photos import DECK_ORDER, add_photo, del_photo, photo_list, photo_meta, set_meta
from .standby import SB, remote, wake
from .tasks import load, save
from .tvschedule import shutting_down
from .weather import WX, WX_EVT, geocode, wx_now


def status():
    rd = lambda p: open(p).read() if os.path.exists(p) else ""
    mem = dict(re.findall(r"(\w+):\s+(\d+) kB", rd("/proc/meminfo")))
    try:
        thr = int(subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
                  .stdout.split("=")[1], 16)
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        thr = 0
    return {
        "temp": round(int(rd("/sys/class/thermal/thermal_zone0/temp") or 0) / 1000, 1),
        "uptime": int(float((rd("/proc/uptime") or "0").split()[0])),
        "mem_free_mb": int(mem.get("MemAvailable", 0)) // 1024, "mem_total_mb": int(mem.get("MemTotal", 0)) // 1024,
        "throttled": thr, "scene": PREVIEW["scene"], "hold": CTRL["hold"], "photos": len(photo_list()),
        "cast": {"kind": CAST["kind"], "left": int(CAST["until"] - time.time())} if cast_active() else None,
        "standby": {"on": SB["on"], "why": SB["why"]}, "tv": TV["state"],
        "google": {"ready": bool(gload().get("key")), "on": g_on(), "last": int(G["last"]), "err": G["err"]},
        "cec": cec_running(), "fb": "x".join(map(str, fb_geometry()[:2])),
    }


ICONFONT = next(iter(glob.glob("/usr/share/fonts/woff/material-design-icons-iconfont/MaterialIcons-Regular.woff2")), None)

SEC_HEADERS = (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
               ("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"))

UI_CACHE = {"mtime": 0.0, "page": None}


def ui_page():
    """(plain, gzipped) page, re-read only when ui.html changes: saves disk reads and about 75% of the transfer."""
    m = mtime(UI)
    if UI_CACHE["mtime"] != m:
        with open(UI, "rb") as f:
            raw = f.read()
        UI_CACHE.update(mtime=m, page=(raw, gzip.compress(raw, 6)))
    return UI_CACHE["page"]


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # the default backlog of 5 drops connections when a page opens many images at once
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    timeout = 20  # a stalled or slow-loris client frees its thread after 20 s
    def reply(self, code, body, ctype="application/json", cache=None, headers=()):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache or "no-store")
        for k, v in SEC_HEADERS + tuple(headers):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        m = re.fullmatch(r"/(photos|thumbs)/([0-9a-f]{11,16}\.jpg)", p)
        if p == "/":
            page = ui_page()
            gz = "gzip" in self.headers.get("Accept-Encoding", "")
            self.reply(200, page[1] if gz else page[0], "text/html; charset=utf-8", "no-cache",
                       (("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding")) if gz else (("Vary", "Accept-Encoding"),))
        elif p == "/api/tasks":
            self.reply(200, load())
        elif p == "/api/config":
            self.reply(200, load_cfg())
        elif p == "/api/photos":
            meta = photo_meta()
            self.reply(200, [{"name": n, "hide": meta.get(n, {}).get("hide", False),
                              "secs": meta.get(n, {}).get("secs")} for n in photo_list()])
        elif p == "/api/status":
            self.reply(200, status())
        elif p == "/api/weather":
            cfg = load_cfg()
            self.reply(200, {"data": wx_now(cfg), "err": WX["err"], "age": int(time.time() - WX["ts"]) if WX["ts"] else None})
        elif p == "/api/geocode":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("q", [""])[0].strip()
            if not 2 <= len(q) <= 60:
                return self.reply(400, {"error": "query 2-60 characters"})
            try:
                self.reply(200, geocode(q))
            except (OSError, ValueError, KeyError):
                self.reply(502, {"error": "search failed"})
        elif p == "/api/net":
            self.reply(200, NET)
        elif p == "/api/planes":
            PL["wanted"] = time.time()
            self.reply(200, {"ts": PL["ts"], "err": PL["err"], "radius": load_cfg()["planes"]["radius"],
                             "stats": plane_stats(PL["ac"]),
                             "ac": sorted(PL["ac"], key=lambda a: a["dst"] if a["dst"] is not None else 9e9)[:40]})
        elif (m2 := re.fullmatch(r"/deck/(\w+)\.jpg", p)) and m2[1] in DECK_ORDER:
            if m2[1] == "planes":
                PL["wanted"] = time.time()
            self.reply(200, deck_jpeg(m2[1]), "image/jpeg")
        elif p == "/fonts/mi.woff2" and ICONFONT:
            with open(ICONFONT, "rb") as f:
                self.reply(200, f.read(), "font/woff2", "max-age=31536000")
        elif p == "/preview.jpg" and PREVIEW["img"] is not None:
            buf = io.BytesIO()
            PREVIEW["img"].save(buf, "JPEG", quality=88)
            self.reply(200, buf.getvalue(), "image/jpeg")
        elif m:
            path = PHOTOS + ("/thumbs/" if m[1] == "thumbs" else "/") + m[2]
            try:
                with open(path, "rb") as f:
                    self.reply(200, f.read(), "image/jpeg", "max-age=86400")
            except OSError:
                self.reply(404, {})
        else:
            self.reply(404, {})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            p = self.path
            # A custom header makes browsers preflight (and refuse) cross-site requests: no other website can
            # POST here through a visitor's browser (CSRF), e.g. to point Google sync at its own script.
            if self.headers.get("X-Decks") != "1":
                return self.reply(403, {"error": "missing X-Decks header"})
            if not 0 <= n <= 8_000_000:
                return self.reply(413, {"error": "too big"})
            if p == "/api/photo":
                if n > 8_000_000:
                    return self.reply(413, {"error": "too big"})
                return self.reply(200, {"name": add_photo(self.rfile.read(n))})
            if p.startswith("/api/cast_image"):  # raw image body, ?secs=N
                if n > 8_000_000:
                    return self.reply(413, {"error": "too big"})
                cast_image(self.rfile.read(n), int(urllib.parse.parse_qs(urllib.parse.urlparse(p).query).get("secs", ["20"])[0]))
                return self.reply(200, {})
            if n > 1_000_000:
                return self.reply(413, {"error": "too big"})
            body = json.loads(self.rfile.read(n) or b"{}")
            if p == "/api/cast":
                if body["kind"] == "text":
                    cast_text(body["text"], body.get("bg", CAST_BG[0]), body["secs"])
                elif body["kind"] == "random":
                    cast_random(body["secs"])
                else:
                    raise ValueError("kind")
                return self.reply(200, {})
            if p == "/api/cast_stop":
                CAST["until"] = 0.0
                return self.reply(200, {})
            if p == "/api/wake":
                if not isint(body["mins"], 1, 240):
                    raise ValueError("mins")
                wake(body["mins"] * 60)
                return self.reply(200, {})
            if p == "/api/remote":
                if body["key"] not in KEYS:
                    raise ValueError("unknown key")
                return self.reply(200 if remote(body["key"]) else 500, {})
            if p == "/api/power":
                if body["action"] not in ("poweroff", "reboot"):
                    raise ValueError("power")
                threading.Timer(1, subprocess.run, [["systemctl", body["action"]]]).start()  # after the reply goes out
                return self.reply(200, {})
            if p == "/api/shutdown":  # called by the service's ExecStop, localhost only
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self.reply(403, {})
                if load_cfg()["tv"]["off_at_shutdown"] and shutting_down():
                    print("shutdown: sending TV standby", file=sys.stderr, flush=True)
                    cec_send("standby 0")
                    time.sleep(2)  # let the CEC frame go out before the system stops us
                return self.reply(200, {})
            if p == "/api/config":
                update_cfg(body)
                WX_EVT.set()  # location or on/off may have changed
                return self.reply(200, {})
            if p == "/api/weather_refresh":
                WX["force"] = True
                WX_EVT.set()
                return self.reply(200, {})
            if p == "/api/config_reset":
                if os.path.exists(CONF):
                    os.remove(CONF)
                return self.reply(200, {})
            if p == "/api/net_add":
                add_device(body["name"], body["host"])
                return self.reply(200, {})
            if p == "/api/net_del":
                del_device(str(body["id"]))
                return self.reply(200, {})
            if p == "/api/net_discover":
                return self.reply(200, discover())
            if p == "/api/photo_delete":
                del_photo(body["name"])
                return self.reply(200, {})
            if p == "/api/photo_meta":
                set_meta(body["name"], {k: body[k] for k in ("hide", "secs") if k in body})
                return self.reply(200, {})
            if p == "/api/control":
                a = body["action"]
                if a in ("next", "prev"):
                    CTRL["hold"], CTRL["cmd"] = None, a
                elif a == "pause":
                    CTRL["hold"] = PREVIEW["scene"]
                elif a == "resume":
                    CTRL["hold"] = None
                elif a == "show" and (body["name"] in DECK_ORDER or PHOTO_RE.fullmatch(body["name"])):
                    CTRL["hold"] = body["name"]
                else:
                    raise ValueError("bad control")
                return self.reply(200, {})
            if p == "/api/g_url":
                g_connect(str(body["url"]).strip())
                return self.reply(200, {})
            if p == "/api/g_off":
                g_off()
                return self.reply(200, {})
            if p == "/api/g_sync":
                g_sync()
                return self.reply(200, {})
            with LOCK:
                tasks, jobs = load(), []
                if p == "/api/add":
                    text = str(body["text"]).strip()[:120]
                    dt.date.fromisoformat(body["date"])
                    if not text:
                        raise ValueError("empty")
                    t = {"id": uuid.uuid4().hex[:8], "text": text, "date": body["date"], "done": False}
                    tasks.append(t)
                    jobs = [("add", t["id"], text, t["date"])]
                elif p == "/api/toggle":
                    for t in tasks:
                        if t["id"] == body["id"]:
                            t["done"] = not t["done"]
                            jobs = [("done", t["id"], t["done"])]
                elif p in ("/api/delete", "/api/clear"):
                    gone = [t for t in tasks if (t["id"] == body["id"] if p == "/api/delete" else t["done"])]
                    jobs = [("del", t["id"]) for t in gone]
                    tasks = [t for t in tasks if t not in gone]
                else:
                    return self.reply(404, {})
                save(tasks)
            if jobs and g_on():
                GPOOL.submit(g_job, jobs)
            self.reply(200, {})
        except (ValueError, KeyError, TypeError, OSError, Image.DecompressionBombError):
            self.reply(400, {"error": "bad request"})

    def log_message(self, *a):
        pass
