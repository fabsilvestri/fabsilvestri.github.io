#!/usr/bin/env python3
"""Refresh data/citations.json from Google Scholar.

Scrapes the author profile at scholar.google.com/citations?user=<id>,
paginating until the profile is exhausted, then fuzzy-matches each row
against the titles in data/publications.json (normalized, with a
prefix-match fallback for the titles Scholar truncates with "...").
That list is the merged one, so records forced in through
data/manual_publications.yml pick up their counts too — they are keyed
by their synthetic "manual/..." key. Writes:

    data/citations.json = {
      "scholar_id":   "pi985dQAAAAJ",
      "fetched_at":   "2026-04-21T14:30:00+00:00",
      "total_cites":  <summed citations across matched papers>,
      "citations":    { "<dblp_key>": <cite_count>, ... },
      "unmatched":    [ { "title": ..., "year": ..., "cites": ... }, ... ]
    }

Google Scholar has no public API and rate-limits aggressively — this
script is meant to be run manually from a browser-friendly environment
(local machine, not CI). If the profile page returns an interstitial
instead of the expected HTML, we abort with a clear message; the user
can retry later.

Requires: requests + beautifulsoup4. Install with:
    pip install requests beautifulsoup4
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

SCHOLAR_ID = "pi985dQAAAAJ"
ROOT = Path(__file__).resolve().parent.parent
PUBS_JSON = ROOT / "data" / "publications.json"
OUT = ROOT / "data" / "citations.json"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/121.0.0.0 Safari/537.36"
)
PAGE_SIZE = 100
REQUEST_PAUSE = 1.5  # seconds between pages, be polite

# Retry budget when Scholar serves an interstitial. A single CI run on
# Azure IPs frequently catches a transient challenge that clears within
# a minute; trying twice more buys us most of those without becoming a
# scraping pest. Backoff is exponential with jitter at the call site.
MAX_PAGE_RETRIES = 3
RETRY_BACKOFF_BASE = 20  # seconds — 20, 40, 80 with exponential growth


def normalize_title(s: str) -> str:
    """Lowercase, strip non-alphanumeric, collapse whitespace — so
    titles match across quoting/punctuation/Unicode-dash differences."""
    s = (s or "").lower()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def fetch_page(session: requests.Session, cstart: int) -> str:
    """Fetch a single Scholar profile page. Retries on interstitial /
    transient 5xx with exponential backoff before giving up — Scholar's
    bot challenge on Azure CI ranges usually clears within a minute."""
    url = (
        f"https://scholar.google.com/citations?"
        f"user={SCHOLAR_ID}&hl=en&cstart={cstart}&pagesize={PAGE_SIZE}"
    )
    last_err = ""
    for attempt in range(1, MAX_PAGE_RETRIES + 1):
        try:
            r = session.get(url, timeout=30)
            r.raise_for_status()
            html = r.text
            # If Scholar decides to challenge us, we get a "Please show
            # you're not a robot" page or a redirect with no publication
            # table. The first page of the profile always contains at
            # least one row; later pages with a tiny tail might legit-
            # imately have fewer than PAGE_SIZE rows but still ≥1.
            if "gsc_a_tr" in html:
                return html
            last_err = f"no publication rows (cstart={cstart})"
        except requests.RequestException as e:
            last_err = f"{type(e).__name__}: {e}"
        if attempt < MAX_PAGE_RETRIES:
            delay = RETRY_BACKOFF_BASE * (2 ** (attempt - 1))
            print(
                f"  attempt {attempt}/{MAX_PAGE_RETRIES} failed ({last_err}); "
                f"sleeping {delay}s before retry",
                file=sys.stderr,
            )
            time.sleep(delay)
    raise SystemExit(
        f"Scholar fetch failed after {MAX_PAGE_RETRIES} attempts at "
        f"cstart={cstart}: {last_err}. Likely blocked — try again later "
        f"or from a different IP."
    )


def parse_rows(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tr in soup.select("tr.gsc_a_tr"):
        title_el = tr.select_one(".gsc_a_t a")
        cite_el = tr.select_one(".gsc_a_c a")
        year_el = tr.select_one(".gsc_a_y span")
        if not title_el:
            continue
        title = title_el.get_text(" ", strip=True)
        cites_txt = (cite_el.get_text(strip=True) if cite_el else "") or "0"
        # Scholar sometimes shows "*" or other glyphs — strip to digits.
        cites = int(re.sub(r"\D", "", cites_txt) or 0)
        year_txt = (year_el.get_text(strip=True) if year_el else "") or "0"
        try:
            year = int(year_txt)
        except ValueError:
            year = 0
        out.append({"title": title, "cites": cites, "year": year})
    return out


def profile_citation_total(html: str) -> int | None:
    """The Citations / All figure in the profile sidebar. This is the
    total Scholar itself reports, not a sum we recompute from rows."""
    soup = BeautifulSoup(html, "html.parser")
    cell = soup.select_one("#gsc_rsb_st td.gsc_rsb_std")
    if cell is None:
        return None
    digits = re.sub(r"\D", "", cell.get_text())
    return int(digits) if digits else None


def fetch_all_scholar(session: requests.Session) -> tuple[list[dict], int | None]:
    rows: list[dict] = []
    reported: int | None = None
    cstart = 0
    while True:
        print(f"  fetching cstart={cstart} …", file=sys.stderr)
        html = fetch_page(session, cstart)
        if reported is None:
            reported = profile_citation_total(html)
        page_rows = parse_rows(html)
        rows.extend(page_rows)
        if len(page_rows) < PAGE_SIZE:
            break
        cstart += PAGE_SIZE
        time.sleep(REQUEST_PAUSE)
    return rows, reported


def match_to_dblp(scholar_rows: list[dict], dblp_pubs: list[dict]) -> tuple[dict[str, int], list[dict]]:
    """Build {publication_key → cite_count} over the merged publication
    list — DBLP records plus any manual-overlay ones. Matching strategy:
    first try exact normalized-title equality; then, because Scholar
    truncates long titles with an ellipsis, try prefix containment
    (Scholar prefix of the paper's title, or the other way round);
    finally try equality with word spacing ignored, for the titles
    publisher small-caps markup has split into pieces. Both fallbacks
    require the years to be within 1."""
    by_norm_title: dict[str, dict] = {}
    # Prefer the row with the most cites if Scholar lists duplicates.
    for row in scholar_rows:
        key = normalize_title(row["title"])
        if not key:
            continue
        prev = by_norm_title.get(key)
        if prev is None or row["cites"] > prev["cites"]:
            by_norm_title[key] = row

    citations: dict[str, int] = {}
    matched_scholar_keys: set[str] = set()

    # Pass 1 — exact normalized-title equality.
    for pub in dblp_pubs:
        norm = normalize_title(pub.get("title", ""))
        if norm in by_norm_title:
            row = by_norm_title[norm]
            citations[pub["key"]] = row["cites"]
            matched_scholar_keys.add(norm)

    # Pass 2 — prefix match, year within 1.
    for pub in dblp_pubs:
        if pub["key"] in citations:
            continue
        dblp_norm = normalize_title(pub.get("title", ""))
        dblp_year = pub.get("year", 0) or 0
        for norm, row in by_norm_title.items():
            if norm in matched_scholar_keys:
                continue
            if not norm or not dblp_norm:
                continue
            short, long = (norm, dblp_norm) if len(norm) < len(dblp_norm) else (dblp_norm, norm)
            # Scholar truncates at ~80 chars; require a real prefix of
            # at least 40 chars to rule out accidental matches.
            if len(short) < 40:
                continue
            if not long.startswith(short):
                continue
            if abs(row["year"] - dblp_year) > 1 and dblp_year and row["year"]:
                continue
            citations[pub["key"]] = row["cites"]
            matched_scholar_keys.add(norm)
            break

    # Pass 3 — equality ignoring word boundaries, year within 1.
    #
    # Publishers register small-caps runs as separate markup spans
    # ("X-CLE<scp>a</scp>VER"), and whatever scraped the title for
    # Scholar flattened them to spaces, so its row reads "X-CLE a VER"
    # and "R e LAX". fetch_publications.py strips that markup and
    # recovers the real title, which is precisely why the two no longer
    # compare equal. Dropping every space makes them match again, and is
    # safe: two distinct titles that differ only in spacing don't occur.
    squashed = {norm.replace(" ", ""): norm for norm in by_norm_title}
    for pub in dblp_pubs:
        if pub["key"] in citations:
            continue
        pub_norm = normalize_title(pub.get("title", "")).replace(" ", "")
        norm = squashed.get(pub_norm)
        if not pub_norm or norm is None or norm in matched_scholar_keys:
            continue
        row = by_norm_title[norm]
        pub_year = pub.get("year", 0) or 0
        if abs(row["year"] - pub_year) > 1 and pub_year and row["year"]:
            continue
        citations[pub["key"]] = row["cites"]
        matched_scholar_keys.add(norm)

    unmatched = [
        row for norm, row in by_norm_title.items() if norm not in matched_scholar_keys
    ]
    return citations, unmatched


def main() -> int:
    if not PUBS_JSON.exists():
        raise SystemExit(
            "data/publications.json missing — run fetch_publications.py first."
        )
    pubs_payload = json.loads(PUBS_JSON.read_text(encoding="utf-8"))
    dblp_pubs = pubs_payload.get("publications", [])

    with requests.Session() as session:
        session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        })
        print(f"Fetching Scholar profile user={SCHOLAR_ID} …", file=sys.stderr)
        scholar_rows, reported_total = fetch_all_scholar(session)

    print(
        f"Scholar profile has {len(scholar_rows)} rows; DBLP has {len(dblp_pubs)}.",
        file=sys.stderr,
    )

    citations, unmatched = match_to_dblp(scholar_rows, dblp_pubs)
    total = sum(citations.values())
    # Every cited-by number Scholar showed, matched or not. Used only
    # when the sidebar total could not be read.
    row_sum = total + sum(row["cites"] for row in unmatched)
    scholar_citations = reported_total if reported_total is not None else row_sum

    payload = {
        "scholar_id": SCHOLAR_ID,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scholar_citations": scholar_citations,
        "total_cites": total,
        "citations": citations,
        "unmatched": unmatched,
    }
    OUT.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Matched {len(citations)}/{len(dblp_pubs)} DBLP pubs to Scholar "
        f"({total} matched citations, Scholar reports {scholar_citations}). "
        f"{len(unmatched)} Scholar rows unmatched.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
