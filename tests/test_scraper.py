"""Offline tests for the parsing and summary code (no internet needed).

Run with:  python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scraper  # noqa: E402

SAMPLE = """
<div class="col-md-8">
 <div class="quote" itemscope>
  <span class="text">\u201cThe only way out is through.\u201d</span>
  <span>by <small class="author">Robert Frost</small>
   <a href="/author/Robert-Frost">(about)</a></span>
  <div class="tags"><a class="tag" href="/tag/life/">life</a> <a class="tag" href="/tag/wisdom/">wisdom</a></div>
 </div>
 <div class="quote"><span class="text">\u201cBroken: no author.\u201d</span></div>
 <div class="quote">
  <span class="text">\u201cSecond quote.\u201d</span>
  <small class="author">Robert Frost</small>
  <a class="tag" href="/tag/life/">life</a>
 </div>
 <nav><ul class="pager"><li class="next"><a href="/page/2/">Next</a></li></ul></nav>
</div>
"""


class ParseTests(unittest.TestCase):
    def test_extracts_quotes_and_skips_malformed(self):
        quotes, nxt = scraper.parse_page(SAMPLE, "https://quotes.toscrape.com/", 1)
        self.assertEqual(len(quotes), 2)
        self.assertEqual(quotes[0]["text"], "The only way out is through.")
        self.assertEqual(quotes[0]["author"], "Robert Frost")
        self.assertEqual(quotes[0]["tags"], ["life", "wisdom"])
        self.assertTrue(quotes[0]["author_url"].endswith("/author/Robert-Frost"))
        self.assertEqual(nxt, "https://quotes.toscrape.com/page/2/")

    def test_last_page_has_no_next(self):
        _, nxt = scraper.parse_page('<div class="quote"></div>', "https://quotes.toscrape.com/page/10/")
        self.assertIsNone(nxt)

    def test_summary(self):
        quotes, _ = scraper.parse_page(SAMPLE, "https://quotes.toscrape.com/")
        s = scraper.summarize(quotes)
        self.assertEqual(s["total"], 2)
        self.assertEqual(s["top_author"], ["Robert Frost", 2])
        self.assertEqual(s["top_tag"], ["life", 2])

    def test_only_allowed_hosts(self):
        scraper.ensure_allowed("https://quotes.toscrape.com/page/2/")
        with self.assertRaises(scraper.ScrapeError):
            scraper.ensure_allowed("https://example.com/")

    def test_exports(self):
        quotes, _ = scraper.parse_page(SAMPLE, "https://quotes.toscrape.com/")
        self.assertIn("Robert Frost", scraper.to_text(quotes))
        self.assertTrue(scraper.to_csv(quotes).startswith("text,author,tags"))
        self.assertIn('"author": "Robert Frost"', scraper.to_json(quotes))


if __name__ == "__main__":
    unittest.main()
