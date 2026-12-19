"""
Quote Harvester - scraper core.

Politely collects quotes (text, author, tags) from quotes.toscrape.com, a site
built for scraping practice. Can be used as a library (see app.py) or from the
command line:

    python scraper.py                 # scrape every page
    python scraper.py --pages 3       # only the first 3 pages
    python scraper.py --delay 2       # wait 2 seconds between requests
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Callable, Optional
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

# --------------------------------------------------------------------------- #
# Configuration - everything that may need changing lives here                #
# --------------------------------------------------------------------------- #
BASE_URL = "https://quotes.toscrape.com"
ALLOWED_HOSTS = {"quotes.toscrape.com"}          # only this practice site
USER_AGENT = "QuoteHarvester/1.0 (educational scraper; polite and rate-limited)"
HEADERS = {"User-Agent": USER_AGENT}
TIMEOUT = 10            # seconds per request
MIN_DELAY = 1.0         # never go faster than one request per second
MAX_RETRIES = 3         # for timeouts / connection errors / 5xx responses

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

# CSS selectors are kept in one place so they are easy to fix if the site changes
SELECTORS = {
    "quote": "div.quote",
    "text": "span.text",
    "author": "small.author",
    "author_link": "a[href^='/author/']",
    "tags": "a.tag",
    "next": "li.next a",
}

Event = dict
EventCallback = Callable[[Event], None]


class ScrapeError(Exception):
    """Raised when a page cannot be fetched or a source is not allowed."""


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #
def _text(node) -> str:
    """get_text that survives a missing element (None)."""
    return node.get_text(strip=True) if node is not None else ""


def clean_quote(text: str) -> str:
    """Remove the decorative curly quotes the site wraps around each quote."""
    return text.strip().strip("\u201c\u201d\"").strip()


def ensure_allowed(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in ALLOWED_HOSTS:
        raise ScrapeError(f"'{host}' is not an allowed source. Allowed: {', '.join(sorted(ALLOWED_HOSTS))}")


def robots_allows(session: requests.Session, url: str) -> bool:
    """Check robots.txt. A missing robots.txt means everything is allowed."""
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    rp = robotparser.RobotFileParser()
    try:
        resp = session.get(robots_url, timeout=TIMEOUT)
        if resp.status_code >= 400:
            return True
        rp.parse(resp.text.splitlines())
        return rp.can_fetch(USER_AGENT, url)
    except requests.RequestException:
        return True


def fetch_page(session: requests.Session, url: str, log: Callable[[str], None] = lambda m: None) -> str:
    """GET a page with timeout, status check and a few retries."""
    ensure_allowed(url)
    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(url, headers=HEADERS, timeout=TIMEOUT)
            resp.raise_for_status()
            resp.encoding = resp.encoding or "utf-8"
            return resp.text
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else 0
            last_error = exc
            if 400 <= status < 500:          # client errors will not fix themselves
                break
        except requests.RequestException as exc:
            last_error = exc
        if attempt < MAX_RETRIES:
            wait = 2 ** attempt
            log(f"Request failed ({last_error}). Retrying in {wait}s ({attempt}/{MAX_RETRIES})")
            time.sleep(wait)
    raise ScrapeError(f"Could not fetch {url}: {last_error}")


def parse_page(html: str, page_url: str, page_no: int = 1) -> tuple[list[dict], Optional[str]]:
    """Extract quotes from one page. Returns (quotes, next_page_url or None)."""
    soup = BeautifulSoup(html, "html.parser")
    quotes = []
    for block in soup.select(SELECTORS["quote"]):
        text = clean_quote(_text(block.select_one(SELECTORS["text"])))
        author = _text(block.select_one(SELECTORS["author"]))
        if not text or not author:           # skip anything malformed
            continue
        link = block.select_one(SELECTORS["author_link"])
        quotes.append({
            "text": text,
            "author": author,
            "tags": [_text(t) for t in block.select(SELECTORS["tags"]) if _text(t)],
            "author_url": urljoin(page_url, link["href"]) if link and link.get("href") else "",
            "page": page_no,
        })
    nxt = soup.select_one(SELECTORS["next"])
    next_url = urljoin(page_url, nxt["href"]) if nxt and nxt.get("href") else None
    return quotes, next_url


# --------------------------------------------------------------------------- #
# Main scraping routine                                                       #
# --------------------------------------------------------------------------- #
def scrape(
    max_pages: Optional[int] = None,
    delay: float = MIN_DELAY,
    on_event: Optional[EventCallback] = None,
    should_stop: Callable[[], bool] = lambda: False,
) -> list[dict]:
    """
    Follow the "Next" link from the first page until it disappears.

    on_event receives dicts: {"type": "log", "message": ...} and
    {"type": "page", "page": n, "quotes": [...], "total": n}.
    """
    emit = on_event or (lambda e: None)
    log = lambda msg: emit({"type": "log", "message": msg})
    delay = max(float(delay), MIN_DELAY)

    session = requests.Session()
    url: Optional[str] = BASE_URL + "/"
    ensure_allowed(url)

    log("Checking robots.txt")
    if not robots_allows(session, url):
        raise ScrapeError("robots.txt does not allow scraping this site")
    log("Scraping is allowed. Starting")

    results: list[dict] = []
    seen: set[tuple[str, str]] = set()
    page_no = 0

    while url:
        if should_stop():
            log("Stopped by user")
            break
        page_no += 1
        log(f"GET {url}")
        html = fetch_page(session, url, log)
        page_quotes, url = parse_page(html, url, page_no)

        fresh = []
        for q in page_quotes:
            key = (q["text"], q["author"])
            if key not in seen:
                seen.add(key)
                fresh.append(q)
        results.extend(fresh)
        log(f"Page {page_no}: found {len(fresh)} quotes ({len(results)} total)")
        emit({"type": "page", "page": page_no, "quotes": fresh, "total": len(results)})

        if max_pages and page_no >= max_pages:
            log(f"Reached the page limit ({max_pages})")
            break
        if url:
            time.sleep(delay)               # be polite between requests
    else:
        log("No more pages. Finished")

    return results


# --------------------------------------------------------------------------- #
# Analysis and output                                                         #
# --------------------------------------------------------------------------- #
def summarize(quotes: list[dict]) -> dict:
    authors = Counter(q["author"] for q in quotes)
    tags = Counter(t for q in quotes for t in q["tags"])
    lengths = [len(q["text"]) for q in quotes]
    return {
        "total": len(quotes),
        "unique_authors": len(authors),
        "unique_tags": len(tags),
        "pages": max((q.get("page", 0) for q in quotes), default=0),
        "top_author": list(authors.most_common(1)[0]) if authors else None,
        "top_tag": list(tags.most_common(1)[0]) if tags else None,
        "top_authors": [list(x) for x in authors.most_common(8)],
        "top_tags": [list(x) for x in tags.most_common(24)],
        "avg_length": round(sum(lengths) / len(lengths)) if lengths else 0,
    }


def to_text(quotes: list[dict]) -> str:
    lines = []
    for i, q in enumerate(quotes, 1):
        lines.append(f"{i}. \u201c{q['text']}\u201d")
        lines.append(f"   - {q['author']}")
        if q["tags"]:
            lines.append(f"   Tags: {', '.join(q['tags'])}")
        lines.append("")
    return "\n".join(lines)


def to_csv(quotes: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["text", "author", "tags", "author_url", "page"])
    for q in quotes:
        writer.writerow([q["text"], q["author"], "; ".join(q["tags"]), q.get("author_url", ""), q.get("page", "")])
    return buf.getvalue()


def to_json(quotes: list[dict]) -> str:
    return json.dumps(quotes, indent=2, ensure_ascii=False)


def save_all(quotes: list[dict], out_dir: Path = OUTPUT_DIR) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "json": (out_dir / "quotes.json", to_json(quotes)),
        "txt": (out_dir / "quotes.txt", to_text(quotes)),
        "csv": (out_dir / "quotes.csv", to_csv(quotes)),
    }
    for path, content in files.values():
        path.write_text(content, encoding="utf-8", newline="")
    return {k: v[0] for k, v in files.items()}


def load_saved(out_dir: Path = OUTPUT_DIR) -> list[dict]:
    path = out_dir / "quotes.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def print_summary(quotes: list[dict]) -> None:
    s = summarize(quotes)
    print("\n" + "=" * 46)
    print(" SCRAPE SUMMARY")
    print("=" * 46)
    print(f" Quotes collected : {s['total']}")
    print(f" Pages scraped    : {s['pages']}")
    print(f" Unique authors   : {s['unique_authors']}")
    if s["top_author"]:
        print(f" Most quoted      : {s['top_author'][0]} ({s['top_author'][1]} quotes)")
    if s["top_tag"]:
        print(f" Most common tag  : {s['top_tag'][0]} ({s['top_tag'][1]} quotes)")
    print("=" * 46)


# --------------------------------------------------------------------------- #
# Command line                                                                #
# --------------------------------------------------------------------------- #
def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Scrape quotes from quotes.toscrape.com")
    parser.add_argument("--pages", type=int, default=None, help="maximum pages to scrape (default: all)")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (minimum 1)")
    args = parser.parse_args(argv)

    def show(event: Event) -> None:
        if event["type"] == "log":
            print(" *", event["message"])

    try:
        quotes = scrape(args.pages, args.delay, on_event=show)
    except ScrapeError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130

    paths = save_all(quotes)
    print_summary(quotes)
    for kind, path in paths.items():
        print(f" Saved {kind.upper():4} -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
