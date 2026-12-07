"""Check every DOI in a pending issue against Crossref before anyone sees it.

Usage: python pipeline/verify.py WEEK
Papers whose DOI points elsewhere, or that have been retracted, are dropped.
If Crossref cannot be reached, the paper stays and is marked unchecked.
"""
import difflib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from common import PENDING, load, number_items, save

WEEK = sys.argv[1]
REPO = os.environ.get("GITHUB_REPOSITORY", "the-weekly-culture")
UA = {"User-Agent": f"the-weekly-culture/1.0 (https://github.com/{REPO})"}
GONE = {"retraction", "withdrawal", "removal"}


def norm(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split())


def check(doi, title):
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                msg = json.loads(r.read())["message"]
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "not found"
            time.sleep(5 * (attempt + 1))
        except Exception:
            time.sleep(5 * (attempt + 1))
    else:
        return "unchecked"
    found = " ".join(msg.get("title") or [])
    if difflib.SequenceMatcher(None, norm(title)[:120], norm(found)[:120]).ratio() < 0.6:
        return f"points to another paper ({found[:70]})"
    if any((u.get("type") or "").lower() in GONE for u in msg.get("updated-by", [])):
        return "retracted or withdrawn"
    return "ok"


if __name__ == "__main__":
    path = PENDING / f"{WEEK}.json"
    issue = load(path)
    keep, dropped, unchecked = [], [], 0
    for it in issue["items"]:
        verdict = check(it["doi"], it["t"])
        if verdict == "ok":
            keep.append(it)
        elif verdict == "unchecked":
            it["unchecked"] = True
            unchecked += 1
            keep.append(it)
        else:
            dropped.append({"doi": it["doi"], "title": it["t"], "reason": verdict})
        time.sleep(0.2)
    issue["items"] = number_items(keep)
    issue["counts"]["selected"] = len(keep)
    issue["checks"] = {"verified": len(keep) - unchecked, "unchecked": unchecked, "dropped": dropped}
    save(path, issue)
    print(f"{WEEK}: {len(keep) - unchecked} verified, {unchecked} unchecked, {len(dropped)} dropped",
          file=sys.stderr)
