"""Shared paths, settings and date helpers for the weekly pipeline."""
import datetime as dt
import json
import os
import pathlib
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
DATA = ROOT / "data"
DOCS = ROOT / "docs"
CANDIDATES = DATA / "candidates"
PENDING = DATA / "pending"
PUBLISHED = DOCS / "issues"


def load(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def save(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def week_id(start):
    """ISO week label of the Monday that opens the window, e.g. 2026-W49."""
    year, week, _ = start.isocalendar()
    return f"{year}-W{week:02d}"


def window(start_text=""):
    """The Monday-to-Sunday window to cover: the week given, or last week."""
    if start_text:
        start = dt.date.fromisoformat(start_text.strip())
        start -= dt.timedelta(days=start.weekday())
    else:
        today = dt.datetime.now(ZoneInfo(CONFIG["site"]["timezone"])).date()
        start = today - dt.timedelta(days=today.weekday() + 7)
    return start, start + dt.timedelta(days=6), week_id(start)


def published_weeks():
    return sorted(p.stem for p in PUBLISHED.glob("*.json"))


def pending_weeks():
    return sorted(p.stem for p in PENDING.glob("*.json"))


def seen_dois():
    """DOIs already in a published or pending issue, so nothing appears twice."""
    seen = set()
    for f in list(PUBLISHED.glob("*.json")) + list(PENDING.glob("*.json")):
        seen |= {i["doi"].lower() for i in load(f)["items"]}
    return seen


def number_items(items):
    """Highlights first, then sections in their configured order; numbered from 1."""
    order = {s["id"]: k for k, s in enumerate(CONFIG["sections"])}
    hl = [i for i in items if i["s"] == "highlights"]
    rest = sorted((i for i in items if i["s"] != "highlights"), key=lambda i: order.get(i["s"], 99))
    out = hl + rest
    for n, it in enumerate(out, 1):
        it["n"] = n
    return out


def set_output(**kv):
    """Pass values to later workflow steps (prints them when run by hand)."""
    lines = "".join(f"{k}={v}\n" for k, v in kv.items())
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(lines)
    print(lines, end="")
