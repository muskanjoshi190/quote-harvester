# Quote Harvester

A polite Python web scraper with a dark, interactive dashboard. It collects quotes, authors and tags from
[quotes.toscrape.com](https://quotes.toscrape.com), a website built for scraping practice, and saves them as clean
JSON, text and CSV. Built with `requests`, `BeautifulSoup` and `Flask`.

## Screenshots

![Dashboard](screenshots/dashboard.png)

![Browse quotes](screenshots/browse.png)

![Terminal summary](screenshots/terminal-summary.png)

## Features

- Scrapes every page by following the "Next" link until it disappears
- Live progress bar and activity log while scraping, with a Stop button
- Search, author filter, tag filter and sorting across all collected quotes
- Quote spotlight, copy-to-clipboard, top authors chart and tag cloud
- Download results as JSON, TXT or CSV (also saved automatically to `output/`)
- Command line mode that prints a summary: number of quotes, most quoted author and most common tag

## Quick start

You need **Python 3.9 or newer** (on Windows, tick "Add Python to PATH" while installing).

**Windows:** open the project folder, click the address bar, type `cmd` and press Enter, then run:

```bash
python -m pip install -r requirements.txt
python app.py
```

If `python` is not recognised, use `py -m pip install -r requirements.txt` and `py app.py` instead.

**macOS / Linux:**

```bash
./run.sh
```

Then open the address shown in the terminal, normally `http://127.0.0.1:5055`, and press **Start scraping**.

The launcher files `run.bat` (Windows) and `run.sh` (macOS / Linux) do the same thing in one step: they create a virtual
environment, install the requirements and start the dashboard. If a launcher does not open on your system, use the
manual commands above.

> **Using VS Code?** Run the commands in the VS Code terminal instead of the Run button, so the packages are installed
> in the same Python that runs the app.

### Manual setup with a virtual environment

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

### Command line only

```bash
python scraper.py                # all pages
python scraper.py --pages 3      # first 3 pages
python scraper.py --delay 2      # wait 2 seconds between requests
```

Example summary printed at the end:

```
==============================================
 SCRAPE SUMMARY
==============================================
 Quotes collected : 100
 Pages scraped    : 10
 Unique authors   : <n>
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
  output/           quotes.json, quotes.txt and quotes.csv are written here
  screenshots/      images used in this README
  run.bat / run.sh  one-step launchers
  requirements.txt  Python dependencies
```

## Scraping rules

| Rule | How it is done |
|------|----------------|
| Allowed source only | Requests to any host other than `quotes.toscrape.com` are refused |
| robots.txt | Checked before the first request |
| Polite speed | At least 1 second between requests (`time.sleep`), adjustable up to 3 seconds in the dashboard |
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
5. `summarize()` computes the statistics shown in the dashboard and in the terminal.

All CSS selectors live in one `SELECTORS` dictionary at the top of `scraper.py`, so they are easy to update if the
website changes.

## Data format

Each record in `quotes.json` looks like this:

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

- **`No module named 'requests'`:** run `python -m pip install -r requirements.txt` in the same terminal you use to start the app.
- **`python` not recognised:** reinstall Python and tick "Add Python to PATH", or use `py` instead of `python`.
- **Port already in use:** the app tries the next free port automatically and prints the address.
- **Request failed or timed out:** check your internet connection and press **Start scraping** again.
- **No data in the dashboard:** run a scrape once, results are saved to `output/` and loaded on the next start.
