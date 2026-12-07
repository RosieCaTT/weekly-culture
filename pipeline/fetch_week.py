"""Collect one week's candidate papers from bioRxiv and PubMed.

Usage: python pipeline/fetch_week.py WEEK START END
Writes data/candidates/WEEK.json.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from common import CANDIDATES, CONFIG, save, seen_dois

WEEK, START, END = sys.argv[1], sys.argv[2], sys.argv[3]
SRC = CONFIG["sources"]
UA = {"User-Agent": "the-weekly-culture/1.0 (weekly literature digest)"}
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"

# Text filters: keep microbial work, drop clinical and host-infection work
MICROBIAL = re.compile(
    r"microb|bacteri|archae|prokaryot|metagenom|metatranscriptom|microbiome|phage|virome|"
    r"viral communit|fungal|fungi|methanogen|16S|amplicon|\bMAGs?\b", re.I)
CLINICAL = re.compile(
    r"patient|clinical|hospital|nosocomial|cancer|tumou?r|covid|sars-cov|\bhiv\b|vaccin|sepsis|"
    r"pneumonia|tubercul|malaria|candid(a)?emia|virulence|pathogenes|macrophage|\bmice\b|murine|"
    r"mouse|human gut|faecal|fecal|stool|oral microbio|skin microbio|vagina|infant|colitis|obesity|"
    r"diabet|antiretroviral", re.I)


def get(url, tries=4):
    """GET with retry and back-off."""
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1:
                raise
            print(f"  retry {i + 1} after {type(e).__name__}", file=sys.stderr)
            time.sleep(5 * (i + 1))


def fetch_biorxiv():
    """New (version 1) preprints in the window, one category at a time."""
    out, scanned = [], 0
    for cat in SRC["biorxiv_categories"]:
        cursor, total = 0, None
        try:
            while total is None or cursor < total:
                url = (f"https://api.biorxiv.org/details/biorxiv/{START}/{END}/{cursor}/json"
                       f"?category={urllib.parse.quote(cat.replace(' ', '_'))}")
                data = json.loads(get(url))
                coll = data.get("collection", [])
                total = int(data["messages"][0].get("total", 0) or 0)
                if not coll:
                    break
                cursor += len(coll)
                scanned += len(coll)
                for r in coll:
                    if (r.get("category") or "").strip().lower() != cat or str(r.get("version")) != "1":
                        continue
                    text = f"{r.get('title', '')} {r.get('abstract', '')}"
                    if cat != "microbiology" and not MICROBIAL.search(text):
                        continue
                    out.append({"doi": r["doi"], "type": "preprint", "venue": "bioRxiv",
                                "group": f"bioRxiv {cat}", "title": " ".join(r.get("title", "").split()),
                                "abstract": " ".join((r.get("abstract") or "").split())})
                time.sleep(0.3)
        except Exception as e:  # keep going with the other categories
            print(f"bioRxiv {cat}: gave up ({e})", file=sys.stderr)
    print(f"bioRxiv: {scanned} records scanned, {len(out)} kept", file=sys.stderr)
    return out, scanned


def text_of(el):
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def nice_journal(title, abbr):
    """Display name for a journal: the configured name, else title case."""
    if abbr in CONFIG.get("journal_names", {}):
        return CONFIG["journal_names"][abbr]
    small = {"of", "and", "the", "in", "for", "on", "an", "a", "to", "at", "by", "with"}
    words = []
    for k, w in enumerate(title.split()):
        if any(c.isupper() for c in w[1:]) or (w.isupper() and len(w) > 1):
            words.append(w)
        elif k and w.lower() in small:
            words.append(w.lower())
        else:
            words.append(w[:1].upper() + w[1:])
    return " ".join(words) or abbr


SKIP_TYPES = {"Comment", "Editorial", "Erratum", "Published Erratum", "News", "Retraction Notice",
              "Retraction of Publication", "Letter", "Expression of Concern"}


def fetch_pubmed():
    """Papers newly added to PubMed in the window, from the configured queries."""
    groups = {}
    for name, term in SRC["pubmed_queries"].items():
        term = term.replace("MICROBIAL", SRC["microbial_filter"])
        q = urllib.parse.urlencode({
            "db": "pubmed", "term": term, "datetype": "edat", "retmax": 1000, "retmode": "json",
            "mindate": START.replace("-", "/"), "maxdate": END.replace("-", "/"), "tool": "the-weekly-culture"})
        try:
            for pmid in json.loads(get(EUTILS + "esearch.fcgi?" + q))["esearchresult"]["idlist"]:
                groups.setdefault(pmid, set()).add(name)
        except Exception as e:
            print(f"PubMed {name}: gave up ({e})", file=sys.stderr)
        time.sleep(0.4)
    pmids, out = sorted(groups), []
    for i in range(0, len(pmids), 100):
        q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids[i:i + 100]),
                                    "retmode": "xml", "tool": "the-weekly-culture"})
        root = ET.fromstring(get(EUTILS + "efetch.fcgi?" + q))
        for art in root.findall(".//PubmedArticle"):
            types = {text_of(t) for t in art.findall(".//PublicationType")}
            pmid = text_of(art.find(".//MedlineCitation/PMID"))
            doi = next((text_of(x) for x in art.findall(".//ArticleIdList/ArticleId")
                        if x.get("IdType") == "doi"), "")
            parts = []
            for a in art.findall(".//Abstract/AbstractText"):
                parts.append((f"{a.get('Label')}: " if a.get("Label") else "") + text_of(a))
            if types & SKIP_TYPES or not parts or not doi:
                continue
            abbr = text_of(art.find(".//Journal/ISOAbbreviation"))
            out.append({"doi": doi, "pmid": pmid, "type": "review" if "Review" in types else "article",
                        "venue": nice_journal(text_of(art.find(".//Journal/Title")), abbr),
                        "group": "PubMed " + "+".join(sorted(groups[pmid])),
                        "title": re.sub(r"(?<!\.)\.$", "", text_of(art.find(".//ArticleTitle"))), "abstract": " ".join(parts)})
        time.sleep(0.4)
    print(f"PubMed: {len(groups)} records found, {len(out)} kept", file=sys.stderr)
    return out, len(groups)


if __name__ == "__main__":
    bio, n_bio = fetch_biorxiv()
    pub, n_pub = fetch_pubmed()
    if not bio and not pub:
        sys.exit("Both sources failed; nothing to curate this week.")
    seen, keep, dois = seen_dois(), [], set()
    for it in bio + pub:
        key = it["doi"].lower()
        radar = "radar" in it["group"]
        if key in seen or key in dois:
            continue
        if not radar and CLINICAL.search(f"{it['title']} {it['abstract']}"):
            continue
        dois.add(key)
        keep.append(it)
    for k, it in enumerate(keep, 1):
        it["id"] = f"c{k}"
    save(CANDIDATES / f"{WEEK}.json", {
        "week": WEEK, "start": START, "end": END,
        "stats": {"scanned": n_bio + n_pub, "candidates": len(keep)}, "items": keep})
    print(f"{WEEK}: {len(keep)} candidates from {n_bio + n_pub} records", file=sys.stderr)
