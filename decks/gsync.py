"""Google Tasks sync through the user's own Apps Script web app (no OAuth). Google is the source of truth."""

import concurrent.futures
import datetime as dt
import json
import os
import re
import time
import urllib.parse
import urllib.request

from .config import BASE, LOCK, write_json
from .standby import SB
from .tasks import load, save


# google.json holds {url, key}; kept out of config.json, which the API serves. Google stays the source of truth.
GFILE = BASE + "/google.json"

G = {"last": 0.0, "err": ""}


def gload():
    try:
        with open(GFILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def gsave(g):
    write_json(GFILE, g)
    os.chmod(GFILE, 0o600)


def g_on():
    return bool(gload().get("url"))


def g_api(**q):
    g = gload()
    url = g["url"] + "?" + urllib.parse.urlencode({"key": g["key"], **q})
    with urllib.request.urlopen(url, timeout=25) as r:  # follows Apps Script's redirect
        out = json.load(r)
    if isinstance(out, dict) and out.get("error"):
        raise ValueError(str(out["error"])[:80])
    return out


def g_connect(url):
    if not re.fullmatch(r"https://script\.google\.com/macros/s/[\w-]+/exec", url):
        raise ValueError("bad url")
    g = gload()
    if not g.get("key"):
        raise ValueError("no key")
    gsave({**g, "url": url})
    try:
        with LOCK:  # first sync: keep unfinished local tasks by uploading them, then mirror Google
            for t in load():
                if not t["done"]:
                    g_api(a="add", title=t["text"], due=t["date"])
        g_sync()
    except (OSError, ValueError):
        gsave(g)  # leave disconnected if the script does not answer
        raise


def g_off():
    g = gload()
    g.pop("url", None)
    gsave(g)


def g_pull():
    today = dt.date.today().isoformat()
    tasks = [{"id": t["id"], "text": t["title"].strip()[:120], "date": (t.get("due") or today)[:10],
              "done": t.get("status") == "completed"} for t in g_api(a="list") if t.get("title", "").strip()]
    with LOCK:
        save(tasks)
    G["last"], G["err"] = time.time(), ""


def g_loop():
    while True:
        time.sleep(60)
        if g_on() and not SB["on"]:
            try:
                g_sync()
            except (OSError, ValueError, KeyError) as e:
                G["err"] = str(e)[:80]


GPOOL = concurrent.futures.ThreadPoolExecutor(max_workers=1)  # one worker keeps Google writes and pulls in order
GMAP = {}  # local temporary id -> Google id, for tasks added and then changed before Google answered


def g_job(jobs):
    """Replay local changes on Google in the background; the web page never waits for Apps Script (~4 s a call)."""
    try:
        for j in jobs:
            if j[0] == "add":
                gid = g_api(a="add", title=j[2], due=j[3])["id"]
                GMAP[j[1]] = gid
                with LOCK:
                    ts = load()
                    for t in ts:
                        if t["id"] == j[1]:
                            t["id"] = gid
                    save(ts)
            elif j[0] == "done":
                g_api(a="done", id=GMAP.get(j[1], j[1]), v="1" if j[2] else "0")
            else:
                g_api(a="del", id=GMAP.get(j[1], j[1]))
    except (OSError, ValueError, KeyError) as e:
        G["err"] = str(e)[:80]  # the next pull restores Google's version


def g_sync():
    GPOOL.submit(g_pull).result()
