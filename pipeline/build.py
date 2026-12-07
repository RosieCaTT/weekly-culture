"""Render the site into docs/: the latest issue, every past issue and any previews.

Usage: python pipeline/build.py
"""
import datetime as dt
import json
import shutil
from zoneinfo import ZoneInfo

from common import CONFIG, DOCS, PENDING, PUBLISHED, ROOT, load, pending_weeks, published_weeks, week_id

TEMPLATE = (ROOT / "site" / "template.html").read_text(encoding="utf-8")
NAME = CONFIG["site"]["name"]


def archive_entry(week, issue):
    """What a small plate in the archive needs: dates, size and colony colours."""
    return {"week": week, "start": issue["window_start"], "end": issue["window_end"], "n": len(issue["items"]),
            "cols": [[i.get("c", i["s"]), 1 if i["s"] == "highlights" else 0] for i in issue["items"]]}


def next_issue():
    """The week now under way, which the next Monday run will cover."""
    today = dt.datetime.now(ZoneInfo(CONFIG["site"]["timezone"])).date()
    start = today - dt.timedelta(days=today.weekday())
    return {"week": week_id(start), "start": start.isoformat(),
            "end": (start + dt.timedelta(days=6)).isoformat(),
            "builds": (start + dt.timedelta(days=7)).isoformat()}


def render(issue, archive, root, kind, nxt):
    data = {"site": CONFIG["site"], "about": CONFIG["about"], "sections": CONFIG["sections"],
            "radar": CONFIG["radar"], "curation": CONFIG["curation"], "issue": issue,
            "archive": archive, "root": root, "kind": kind, "next": nxt}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    head = '<meta name="robots" content="noindex">' if kind == "preview" else ""
    title = {"latest": NAME, "archive": f"{NAME} {issue['issue']}", "preview": f"Preview {issue['issue']}"}[kind]
    html = TEMPLATE.replace("__HEAD__", head).replace("__TITLE__", title)
    return html.replace('{"DATA_PLACEHOLDER":true}', blob)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    weeks = published_weeks()
    issues = {w: load(PUBLISHED / f"{w}.json") for w in weeks}
    archive = [archive_entry(w, issues[w]) for w in reversed(weeks)]
    nxt = next_issue()
    if weeks:
        write(DOCS / "index.html", render(issues[weeks[-1]], archive, "./", "latest", nxt))
    else:
        write(DOCS / "index.html", f"<!DOCTYPE html><title>{NAME}</title><p>The first issue is on its way.</p>")
    for w in weeks:
        write(DOCS / "issues" / w / "index.html", render(issues[w], archive, "../../", "archive", nxt))
    waiting = pending_weeks()
    for w in waiting:
        write(DOCS / "preview" / w / "index.html",
              render(load(PENDING / f"{w}.json"), archive, "../../", "preview", nxt))
    for old in (DOCS / "preview").glob("*") if (DOCS / "preview").exists() else []:
        if old.name not in waiting:
            shutil.rmtree(old)
    write(DOCS / ".nojekyll", "")
    write(DOCS / "robots.txt", "User-agent: *\nDisallow: /preview/\n")
    print(f"Built {len(weeks)} issue(s), {len(waiting)} preview(s).")
