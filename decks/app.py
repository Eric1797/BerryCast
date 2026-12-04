"""Startup and the display loop: starts the background threads, then paints frames forever."""

import datetime as dt
import os
import sys
import threading
import time

from .aircraft import PL, planes_loop
from .basemap import map_loop
from .cast import CAST, cast_active, cast_badge, castpi_ready
from .cec import tv_poll
from .config import CONF, CTRL, DATA, PREVIEW, RENDER_LOCK, load_cfg, mtime, night_active
from .framebuffer import blit, fb_geometry, graphics_mode, to_bytes, transition
from .frames import make_frame
from .gsync import g_loop
from .network import NET, net_loop
from .photos import DECK_ORDER, photo_list, scene_at, slides
from .standby import SB, SB_SAVED, standby_enter, standby_exit, standby_why
from .tasks import load
from .tvschedule import scheduler, startup_tv
from .weather import WX, weather_loop, wx_now
from .web import Handler, Server


def main():
    threading.Thread(target=lambda: Server(("", 80), Handler).serve_forever(), daemon=True).start()
    threading.Thread(target=scheduler, daemon=True).start()
    threading.Thread(target=startup_tv, daemon=True).start()
    if os.path.exists(SB_SAVED):  # the service was restarted while asleep: undo that sleep first
        standby_exit()
    for loop in (weather_loop, net_loop, planes_loop, map_loop, tv_poll, g_loop):
        threading.Thread(target=loop, daemon=True).start()
    graphics_mode()
    last = last_scene = prev_canvas = frame = None
    painted = 0
    while True:
        now = dt.datetime.now()
        cfg = load_cfg()
        SB["why"] = why = standby_why(cfg, now)
        if why and not SB["on"]:
            try:
                blit(bytes(fb_geometry()[2] * fb_geometry()[1]))  # black screen before the signal is switched off
            except OSError:
                pass
            standby_enter(cfg["standby"]["hdmi_off"], why)
            print("standby: asleep,", why, file=sys.stderr, flush=True)
        elif not why and SB["on"]:
            standby_exit()
            last = prev_canvas = None  # redraw from scratch, no transition from a stale picture
            painted = 0
            print("standby: awake", file=sys.stderr, flush=True)
        if SB["on"]:
            time.sleep(3)  # nothing to draw: this loop is almost free while asleep
            continue
        sl = slides(cfg)
        ts = time.time() + CTRL["shift"]
        scene, s0, s1 = scene_at(cfg, sl, ts)
        cmd, CTRL["cmd"] = CTRL["cmd"], None
        if cmd:  # next/prev jump on the slideshow timeline
            CTRL["shift"] += (s1 - ts + 0.01) if cmd == "next" else (scene_at(cfg, sl, s0 - 0.01)[1] - ts)
            scene = scene_at(cfg, sl, time.time() + CTRL["shift"])[0]
        hold = CTRL["hold"]
        if hold and hold not in DECK_ORDER and hold not in photo_list():
            CTRL["hold"] = hold = None  # held photo was deleted
        scene = hold or scene
        if cast_active():
            scene = "cast"
            if CAST["kind"] == "photo" and CAST["name"] not in photo_list():
                CAST["until"] = 0.0
                scene = hold or scene_at(cfg, sl, ts)[0]
        night = night_active(now, cfg["night"])
        wx = wx_now(cfg)
        minute = now.strftime("%H%M%d") if scene in DECK_ORDER or cfg["photo_clock"] else ""
        fresh = (WX["ts"] if wx else 0, NET["ts"] if scene == "network" else 0, PL["ts"] if scene == "planes" else 0,
                 CAST["until"] if scene == "cast" else 0)
        castable = castpi_ready() and scene != "cast"
        key = (scene, minute, mtime(DATA), mtime(CONF), tuple(sl), night, fresh, castable)
        if key != last:
            last, painted = key, 0
            tasks = load()
            try:
                with RENDER_LOCK:
                    canvas, stride = make_frame(tasks, cfg, scene, now, night, wx)
            except Exception as e:  # e.g. a photo that vanished mid-render
                print("render failed:", scene, e, file=sys.stderr, flush=True)
                scene = "board"
                with RENDER_LOCK:
                    canvas, stride = make_frame(tasks, cfg, scene, now, night, wx)
            if castable:
                canvas = cast_badge(canvas)
            if prev_canvas is not None and scene != last_scene and cfg["transition"] != "none":
                try:
                    transition(prev_canvas, canvas, cfg, stride)
                except OSError:
                    pass
            last_scene, prev_canvas = scene, canvas
            frame = to_bytes(canvas, stride)
            small = canvas.copy()
            small.thumbnail((720, 480))
            PREVIEW.update(img=small, scene=scene)
        if time.time() - painted > 10:  # repaint over any stray console text
            try:
                blit(frame)
            except OSError:
                pass  # fb not ready yet, retry in 10s
            painted = time.time()
        time.sleep(0.5)
