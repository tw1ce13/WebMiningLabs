import unittest
from collections import defaultdict

from graph import connections
from lab1 import extract_text, extractor, keywords, read_csv


class GraphTests(unittest.TestCase):
    def test_cookie_and_malformed_header(self):
        text = extract_text("""<header><main><div class="layout b-no_cookie">
            <p>На комбинате запустили новый прокатный стан.</p>
            <div class="cookie__popup-modal"><p>Согласие на обработку персональных данных.</p></div>
            </div></main></header>""")
        self.assertIn("прокатный стан", text)
        self.assertNotIn("Согласие", text)

    def test_terms(self):
        result = dict(
            keywords("Стальной лист. Стальной лист. Медный провод.", extractor())
        )
        self.assertEqual(result["стальной лист"], 2)
        self.assertNotIn("медный провод", result)

    def test_filter(self):
        sources = {
            k: {"url": url}
            for k, url in zip(
                "abc",
                [
                    "https://example.org",
                    "https://www.example.org/t",
                    "https://different.org",
                ],
            )
        }
        terms = {"a": {"x", "y"}, "b": {"x", "y", "z"}, "c": {"x", "z"}}
        links = list(connections(sources, terms, external=True))
        self.assertEqual(
            links, [{"source": "b", "target": "c", "weight": 2, "terms": "x | z"}]
        )

    def test_tables(self):
        sources = {r["id"]: r for r in read_csv("sources.csv")}
        terms = defaultdict(set)
        for r in read_csv("terms.csv"):
            self.assertGreaterEqual(int(r["count"]), 2)
            terms[r["id"]].add(r["term"])
        failed = {r["id"] for r in read_csv("errors.csv")}
        self.assertFalse(failed & terms.keys())
        self.assertEqual(failed | terms.keys(), sources.keys())
        for external, name in [(False, "edges.csv"), (True, "edges_between_sites.csv")]:
            rows = read_csv(name)
            for r in rows:
                r["weight"] = int(r["weight"])
            self.assertEqual(rows, list(connections(sources, terms, external=external)))
