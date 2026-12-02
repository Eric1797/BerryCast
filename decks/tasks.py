"""The task list: reading and writing tasks.json and ordering tasks for display."""

import datetime as dt
import json

from .config import DATA, write_json


def load():
    try:
        with open(DATA) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save(tasks):
    cutoff = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    write_json(DATA, [t for t in tasks if not (t["done"] and t["date"] < cutoff)])


def order(ts):
    return sorted(ts, key=lambda t: (t["done"], t["date"]))
