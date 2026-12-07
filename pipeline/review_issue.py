"""Write the body of the GitHub issue that asks for this week's review.

Usage: python pipeline/review_issue.py WEEK PAGE_URL > review.md
"""
import os
import sys

from common import CONFIG, PENDING, load

WEEK, URL = sys.argv[1], sys.argv[2].rstrip("/") + "/"
issue = load(PENDING / f"{WEEK}.json")
names = {s["id"]: s["name"] for s in CONFIG["sections"]}
owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
checks = issue.get("checks", {})

out = [f"@{owner}" if owner else "",
       f"**{WEEK}** ({issue['window_start']} to {issue['window_end']}) is ready for review: "
       f"{issue['counts']['selected']} papers picked from {issue['counts']['candidates']} candidates.",
       "",
       f"**Preview:** {URL}preview/{WEEK}/",
       "",
       "**To publish:** open the **Actions** tab, choose **Publish an issue**, press **Run workflow**. "
       "Leave the box empty to publish everything, or type the numbers of papers to drop, e.g. `3, 7, 12`. "
       "This issue closes itself once the week is live.",
       "",
       "| # | Section | Paper | Source |", "|---|---|---|---|"]
for it in issue["items"]:
    sec = names.get(it.get("c", it["s"]), it["s"])
    if it["s"] == "highlights":
        sec = f"Highlight, {sec}"
    flag = " (preprint)" if it["k"] == "preprint" else ""
    radar = " · radar" if it.get("kw") else ""
    title = it["t"].replace("|", "/")
    out.append(f"| {it['n']} | {sec}{radar} | [{title}](https://doi.org/{it['doi']}) | {it['v']}{flag} |")
out += ["", f"DOI check: {checks.get('verified', 0)} verified against Crossref"
        + (f", {checks['unchecked']} could not be checked" if checks.get("unchecked") else "") + "."]
for d in checks.get("dropped", []):
    out.append(f"- Dropped before review: {d['title']} ({d['reason']})")
print("\n".join(out))
