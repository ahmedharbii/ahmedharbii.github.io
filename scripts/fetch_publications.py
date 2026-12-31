#!/usr/bin/env python3
"""Find publications on ORCID that are not on the site yet.

The Publications page renders from ``_data/publications.yml``. This script reads
the public ORCID record, takes authors, year and venue from Crossref, and
writes every work that is missing to ``_data/publications.draft.yml``. It never
changes the site itself. A monthly GitHub Action opens an issue with the draft.

Usage: python scripts/fetch_publications.py
"""

import json
import os
import re
import sys
import time

import requests
import yaml

ORCID_ID = os.environ.get("ORCID_ID", "0009-0007-9094-3238")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.environ.get("PUBLICATIONS_FILE", os.path.join(ROOT, "_data", "publications.yml"))
DRAFT_FILE = os.path.join(os.path.dirname(DATA_FILE), "publications.draft.yml")

# ORCID work types that belong on another page, or on none.
SKIPPED_TYPES = {"data-set", "software", "other"}


def get_json(url, optional=False):
    """GET a JSON document, trying three times. Optional: None if it is not there."""
    for attempt in range(3):
        try:
            resp = requests.get(url, headers={"Accept": "application/json"}, timeout=30)
            if optional and resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def clean(text):
    return " ".join((text or "").split())


def normalize_title(title):
    """Lowercase, letters and digits only, so titles compare reliably."""
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())


def find_doi(text):
    match = re.search(r"10\.\d{4,9}/\S+", text or "")
    return match.group(0).lower() if match else None


def orcid_works():
    """The works on the ORCID record, one per group of duplicates."""
    record = get_json(f"https://pub.orcid.org/v3.0/{ORCID_ID}/works")
    works = []
    for group in record["group"]:
        work = group["work-summary"][0]
        ids = (group.get("external-ids") or {}).get("external-id") or []
        doi = next((find_doi(i["external-id-value"]) for i in ids if i["external-id-type"] == "doi"), None)
        year = ((work.get("publication-date") or {}).get("year") or {}).get("value")
        works.append(
            {
                "type": work.get("type"),
                "title": clean(work["title"]["title"]["value"]),
                "doi": doi,
                "authors": [],
                "year": int(year) if year else None,
                "venue": clean((work.get("journal-title") or {}).get("value")),
                "url": f"https://doi.org/{doi}" if doi else (work.get("url") or {}).get("value"),
            }
        )
    return works


def add_crossref_details(pub):
    """Fill in authors, year and venue from the publisher's own record."""
    found = pub["doi"] and get_json(f"https://api.crossref.org/works/{pub['doi']}", optional=True)
    if not found:
        return
    record = found["message"]
    pub["authors"] = [
        clean(f"{a.get('given', '')} {a.get('family', '')}") or clean(a.get("name"))
        for a in record.get("author", [])
    ]
    year = record.get("issued", {}).get("date-parts", [[None]])[0][0]
    pub["year"] = year or pub["year"]
    venues = record.get("container-title") or []
    pub["venue"] = clean(venues[-1]) if venues else pub["venue"]


def load_existing():
    with open(DATA_FILE, encoding="utf-8") as f:
        existing = yaml.safe_load(f) or []
    titles = {normalize_title(p.get("title")) for p in existing}
    dois = {find_doi(p.get("url")) for p in existing} - {None}
    return titles, dois


def format_entry(pub):
    """One publication as a YAML block in the style of publications.yml."""
    def text(value):
        return json.dumps(value, ensure_ascii=False) if value else "TODO"

    lines = [f"- title: {text(pub['title'])}", "  authors:"]
    lines += [f"    - {text(a)}" for a in pub["authors"] or ["TODO"]]
    lines += [
        f"  year: {pub['year'] or 'TODO'}",
        f"  venue: {text(pub['venue'])}",
        f"  url: {pub['url'] or 'TODO'}",
        "  image: /assets/images/publications/REPLACE_ME.webp  # TODO: add a picture",
    ]
    return "\n".join(lines) + "\n"


def main():
    titles, dois = load_existing()
    works = orcid_works()
    new = []
    for work in works:
        if normalize_title(work["title"]) in titles or work["doi"] in dois:
            continue
        if work["type"] in SKIPPED_TYPES:
            print(f"Skipped ({work['type']}): {work['title']}")
            continue
        add_crossref_details(work)
        new.append(work)
    new.sort(key=lambda p: p["year"] or 0, reverse=True)

    print(f"{len(works)} works on ORCID, {len(new)} new.")
    for pub in new:
        print(f"  - {pub['title']} ({pub['year']})")

    if not new:
        if os.path.exists(DRAFT_FILE):
            os.remove(DRAFT_FILE)
        return

    with open(DRAFT_FILE, "w", encoding="utf-8") as f:
        f.write("# Check each entry, add its picture and move it to publications.yml.\n\n"
                + "\n".join(format_entry(p) for p in new))
    print(f"Wrote {DRAFT_FILE} for review.")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        sys.exit(f"Could not reach ORCID or Crossref: {exc}")
