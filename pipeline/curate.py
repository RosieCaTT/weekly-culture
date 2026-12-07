"""Pick, sort and summarise the week's papers with an AI model (OpenAI or Claude, set in config.json).

Usage: python pipeline/curate.py WEEK
       python pipeline/curate.py WEEK --from-issue FILE   (reuse picks from an existing issue; no API call)
Reads data/candidates/WEEK.json, writes data/pending/WEEK.json.
Titles, DOIs and journals always come from the fetched records, never from the model.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

from common import CANDIDATES, CONFIG, PENDING, load, number_items, save

API = "https://api.anthropic.com/v1/messages"
OPENAI_API = "https://api.openai.com/v1/chat/completions"
CUR = CONFIG["curation"]
SECTIONS = CONFIG["sections"]
RADAR = CONFIG["radar"]


def system_prompt():
    secs = "\n".join(f'- "{s["id"]}": {s["name"]}. {s["description"]}' for s in SECTIONS)
    return f"""You edit {CONFIG['site']['name']}, a weekly digest of new research in bioinformatics and
microbial ecology. Its reader is a PhD researcher in environmental microbiology (anaerobic digestion,
Bathyarchaeia, metagenomics and metatranscriptomics) who wants the week's most useful new work.

From the candidate list, choose the {CUR['papers']} most valuable papers and preprints.
Value means new biology, or a genuinely useful method, tool, database or dataset, with evidence beyond a
purely descriptive survey, in microbial ecology, environmental or engineered microbial systems, microbial
evolution and genomics, viruses and mobile DNA, or computational methods for microbial data.
Exclude clinical and human-health work, host infection and pathogenesis, vaccines, antimicrobial drug
development, food fermentation, plant disease without a microbial-ecology angle, and anything not mainly
about microbes or microbial data. Prefer peer-reviewed papers when two are equally strong; include strong
preprints. Reviews only if exceptionally useful.

Place each pick in exactly one section, using every section that has suitable work (aim for 2 to 7 each):
{secs}

Mark exactly {CUR['highlights']} picks as highlights: the most important papers of the week across all
sections. For each highlight add "why": one sentence of at most 35 words on why it matters to the field.

Summaries: in your own words, two sentences, 35 to 70 words in total, British English, plain and specific,
keeping one or two key numbers where they matter. Never copy a sentence or a long phrase from the abstract.
Avoid hype words (groundbreaking, novel, unprecedented); if the authors claim a first, attribute it.

Radar: tag a pick with any of these keywords only if the paper is substantially about it: {json.dumps(RADAR)}.

Reply with JSON only, no other text:
{{"picks": [{{"id": "c12", "section": "engineered", "highlight": false, "summary": "...", "why": "", "radar": []}}]}}"""


def user_prompt(cands, limit):
    lines = []
    for c in cands:
        kind = "preprint" if c["type"] == "preprint" else ("review" if c["type"] == "review" else "journal article")
        lines.append(f"[{c['id']}] {c['venue']} ({kind})\nTitle: {c['title']}\nAbstract: {c['abstract'][:limit]}")
    return f"{len(cands)} candidates from the week:\n\n" + "\n\n".join(lines)


def call_claude(system, user):
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        sys.exit("ANTHROPIC_API_KEY is not set. Add it under Settings > Secrets and variables > Actions.")
    body = json.dumps({"model": CUR["model"], "max_tokens": CUR["max_tokens"], "system": system,
                       "messages": [{"role": "user", "content": user}]}).encode()
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    for attempt in range(5):
        try:
            req = urllib.request.Request(API, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=600) as r:
                reply = json.loads(r.read())
            use = reply.get("usage", {})
            print(f"Claude: {use.get('input_tokens')} tokens in, {use.get('output_tokens')} out", file=sys.stderr)
            return "".join(b.get("text", "") for b in reply.get("content", []) if b.get("type") == "text")
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 502, 503, 529) and attempt < 4:
                print(f"Claude busy ({e.code}); waiting", file=sys.stderr)
                time.sleep(30 * (attempt + 1))
                continue
            sys.exit(f"Claude API error {e.code}: {detail}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 4:
                time.sleep(30 * (attempt + 1))
                continue
            sys.exit(f"Could not reach the Claude API: {e}")


def call_openai(system, user):
    """Same job through OpenAI's Chat Completions API, asking for a JSON reply."""
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        sys.exit("OPENAI_API_KEY is not set. Add it under Settings > Secrets and variables > Actions.")
    body = json.dumps({"model": CUR["model"], "max_completion_tokens": CUR["max_tokens"],
                       "response_format": {"type": "json_object"},
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": user}]}).encode()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    for attempt in range(5):
        try:
            req = urllib.request.Request(OPENAI_API, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=900) as r:
                reply = json.loads(r.read())
            use = reply.get("usage", {})
            print(f"OpenAI: {use.get('prompt_tokens')} tokens in, {use.get('completion_tokens')} out", file=sys.stderr)
            return reply["choices"][0]["message"].get("content") or ""
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 502, 503) and attempt < 4 and "insufficient_quota" not in detail:
                print(f"OpenAI busy ({e.code}); waiting", file=sys.stderr)
                time.sleep(30 * (attempt + 1))
                continue
            sys.exit(f"OpenAI API error {e.code}: {detail}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 4:
                time.sleep(30 * (attempt + 1))
                continue
            sys.exit(f"Could not reach the OpenAI API: {e}")


def call_model(system, user):
    return call_openai(system, user) if CUR.get("provider", "anthropic") == "openai" else call_claude(system, user)


def parse(text):
    """Pull the JSON object out of the reply, tolerating code fences."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in reply")
    return json.loads(m.group(0))["picks"]


def assemble(cands, picks):
    """Turn picks into issue items, keeping only valid ones."""
    by_id = {c["id"]: c for c in cands}
    ids = {s["id"] for s in SECTIONS}
    items, used = [], set()
    for p in picks:
        c = by_id.get(str(p.get("id")))
        if not c or c["id"] in used or p.get("section") not in ids or not p.get("summary"):
            continue
        used.add(c["id"])
        it = {"s": "highlights" if p.get("highlight") else p["section"],
              "k": "preprint" if c["type"] == "preprint" else "journal",
              "v": c["venue"], "doi": c["doi"], "t": c["title"], "m": " ".join(p["summary"].split())}
        if p.get("highlight"):
            it["c"] = p["section"]
            if p.get("why"):
                it["w"] = " ".join(p["why"].split())
        kw = [k for k in p.get("radar") or [] if k in RADAR]
        if kw:
            it["kw"] = kw
        items.append(it)
    # Keep the highlight count as configured
    hl = [i for i in items if i["s"] == "highlights"]
    for extra in hl[CUR["highlights"]:]:
        extra["s"] = extra.pop("c")
        extra.pop("w", None)
    return number_items(items[: CUR["papers"]])


def from_issue(cands, path):
    """Rebuild picks from an existing issue file (for tests and first set-up)."""
    by_doi = {c["doi"].lower(): c["id"] for c in cands}
    picks = []
    for it in load(path)["items"]:
        cid = by_doi.get(it["doi"].lower())
        if cid:
            picks.append({"id": cid, "section": it.get("c", it["s"]), "highlight": it["s"] == "highlights",
                          "summary": it["m"], "why": it.get("w", ""), "radar": it.get("kw", [])})
    return picks


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("week")
    ap.add_argument("--from-issue")
    args = ap.parse_args()
    data = load(CANDIDATES / f"{args.week}.json")
    cands = data["items"]
    if not cands:
        sys.exit("No candidates this week.")
    if args.from_issue:
        picks = from_issue(cands, args.from_issue)
    else:
        system = system_prompt()
        limit = 1400 if len(cands) <= 300 else 900
        for attempt in range(2):
            try:
                picks = parse(call_model(system, user_prompt(cands, limit)))
                break
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                if attempt:
                    sys.exit(f"Could not read the model's reply as JSON: {e}")
                print("Reply was not valid JSON; asking again", file=sys.stderr)
    items = assemble(cands, picks)
    save(PENDING / f"{args.week}.json", {
        "issue": args.week, "window_start": data["start"], "window_end": data["end"],
        "counts": {"scanned": data["stats"]["scanned"], "candidates": data["stats"]["candidates"],
                   "selected": len(items)},
        "items": items})
    print(f"{args.week}: {len(items)} papers picked, "
          f"{sum(i['s'] == 'highlights' for i in items)} highlights", file=sys.stderr)
