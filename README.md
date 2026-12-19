# Quote Harvester

A polite Python web scraper with a dark, interactive dashboard. It collects quotes, authors and tags from
[quotes.toscrape.com](https://quotes.toscrape.com), a site built for scraping practice, and saves them as clean JSON,
text and CSV. Built with `requests`, `BeautifulSoup` and `Flask`.

## Features

- Scrapes every page by following the "Next" link until it disappears
- Live progress bar and activity log while scraping, with a Stop button
- Search, author filter, tag filter and sorting across all collected quotes
- Quote spotlight, copy-to-clipboard, top authors chart and tag cloud
- Download results as JSON, TXT or CSV (also saved automatically to `output/`)
- Command line mode that prints a summary: number of quotes, most quoted author, most common tag

## Quick start

You need Python 3.9 or newer.

**Windows:** double-click `run.bat`

**macOS / Linux:**
```bash
./run.sh
```

The script creates a virtual environment, installs the requirements and opens the dashboard at
`http://127.0.0.1:5055`. Press **Start scraping** and watch the quotes arrive.

### Manual setup

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

### Command line only

```bash
python scraper.py                # all pages
python scraper.py --pages 3      # first 3 pages
python scraper.py --delay 2      # wait 2 seconds between requests
```

Example summary:

```
==============================================
 SCRAPE SUMMARY
==============================================
 Quotes collected : 100
 Pages scraped    : 10
 Unique authors   : 50
 Most quoted      : <author> (<n> quotes)
 Most common tag  : <tag> (<n> quotes)
==============================================
```

## Project structure

```
quote-harvester/
  app.py            Flask dashboard and API
  scraper.py        Fetching, parsing, saving, summary (also a CLI)
  templates/        index.html
  static/           style.css, app.js
  tests/            offline unit tests
  output/           quotes.json, quotes.txt, quotes.csv are written here
  run.bat / run.sh  one-step launchers
```

## Scraping rules

| Rule | How it is done |
|------|----------------|
| Allowed source only | Requests to any host other than `quotes.toscrape.com` are refused |
| robots.txt | Checked before the first request |
| Polite speed | At least 1 second between requests (`time.sleep`), adjustable up to 3 seconds |
| Timeout | 10 seconds per request |
| Error handling | `raise_for_status()`, retries with backoff for timeouts and 5xx errors, clear messages in the UI |
| Identification | Descriptive `User-Agent` header |
| No personal data | Only public quote text, author name and tags are collected |

## How it works

1. `fetch_page()` downloads a page with `requests.get(url, timeout=10)` and a User-Agent header.
2. `parse_page()` builds a `BeautifulSoup` object and uses `soup.select("div.quote")`. For each quote it reads the
   text, author, author link and tag list, checking for missing elements before calling `get_text`.
3. `scrape()` follows `li.next a` until it disappears, removes duplicates and reports progress through callbacks.
4. `save_all()` writes `quotes.json` (`indent=2`, `ensure_ascii=False`), a readable `quotes.txt` and `quotes.csv`.
5. `summarize()` computes the statistics shown in the dashboard and the terminal.

All CSS selectors live in one `SELECTORS` dictionary at the top of `scraper.py`, so they are easy to update if the
website changes.

## Data format

```json
{
  "text": "The quote without the decorative quote marks",
  "author": "Author Name",
  "tags": ["life", "wisdom"],
  "author_url": "https://quotes.toscrape.com/author/Author-Name",
  "page": 1
}
```

## Tests

```bash
python -m unittest discover tests
```

## Troubleshooting

- **Port already in use:** the app automatically tries the next free port and prints the address.
- **"Python was not found":** reinstall Python and tick "Add Python to PATH".
- **Request failed / timeout:** check your internet connection and press Start scraping again.
