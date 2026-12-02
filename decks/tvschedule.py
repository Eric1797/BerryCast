"""TV on/off schedule, turning the TV on at startup, and the shutdown check."""

import datetime as dt
import re
import subprocess
import time

from .config import load_cfg
from .standby import remote


def scheduled_state(now, tv):
    """'on' or 'off' per the most recent scheduled event in the last week; None if there is none."""
    best = None
    for back in range(8):
        day = (now - dt.timedelta(days=back)).date()
        if day.weekday() not in tv["days"]:
            continue
        for typ in ("on", "off"):
            h, m = map(int, tv[typ].split(":"))
            t = dt.datetime.combine(day, dt.time(h, m))
            if t <= now and (best is None or t > best[0]):
                best = (t, typ)
    return best and best[1]


def scheduler():
    last = None
    while True:
        now = dt.datetime.now().replace(second=0, microsecond=0)
        if now != last:
            last = now
            tv = load_cfg()["tv"]
            if tv["schedule"] and now.weekday() in tv["days"]:
                stamp = now.strftime("%H:%M")
                if stamp == tv["on"]:
                    remote("on")
                elif stamp == tv["off"]:
                    remote("off")
        time.sleep(5)


def startup_tv():
    tv = load_cfg()["tv"]
    off_now = tv["schedule"] and scheduled_state(dt.datetime.now(), tv) == "off"
    if tv["on_at_boot"] and not off_now:
        remote("on")


def shutting_down():
    try:
        out = subprocess.run(["systemctl", "list-jobs", "--no-legend"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(re.search(r"(poweroff|reboot|halt|shutdown)\.target", out))
