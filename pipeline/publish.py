"""Publish a reviewed week: drop any papers you name, then move it into the archive.

Usage: python pipeline/publish.py [--week 2026-W50] [--remove "3, 7, 12"]
With no week, the latest preview is published. With nothing waiting, the site is only rebuilt.
"""
import argparse
import re
import sys

from common import PENDING, PUBLISHED, load, number_items, pending_weeks, save, set_output

ap = argparse.ArgumentParser()
ap.add_argument("--week", default="")
ap.add_argument("--remove", default="")
args = ap.parse_args()

waiting = pending_weeks()
week = args.week.strip() or (waiting[-1] if waiting else "")
if not week:
    print("No preview is waiting; the site will just be rebuilt.", file=sys.stderr)
    set_output(week="")
    sys.exit(0)
if week not in waiting:
    sys.exit(f"No preview called {week}. Waiting: {', '.join(waiting) or 'none'}.")

issue = load(PENDING / f"{week}.json")
drop = {int(x) for x in re.findall(r"\d+", args.remove)}
unknown = drop - {i["n"] for i in issue["items"]}
if unknown:
    sys.exit(f"These numbers are not in {week}: {sorted(unknown)}. Nothing was published.")
issue["items"] = number_items([i for i in issue["items"] if i["n"] not in drop])
issue["counts"]["selected"] = len(issue["items"])
issue.pop("checks", None)
for it in issue["items"]:
    it.pop("unchecked", None)
save(PUBLISHED / f"{week}.json", issue)
(PENDING / f"{week}.json").unlink()
print(f"Published {week} with {len(issue['items'])} papers"
      + (f" (dropped {sorted(drop)})" if drop else ""), file=sys.stderr)
set_output(week=week)
