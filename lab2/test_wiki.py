import json
import unittest
from unittest.mock import patch

from graph import ROOT, internal_links
from lab2 import linked_pages


class WikiTests(unittest.TestCase):
    def test_inside_only(self):
        records = [
            {"title": "А", "links": ["А", "Б", "Б", "В"]},
            {"title": "Б", "links": ["А"]},
        ]
        self.assertEqual(internal_links(records), [("А", "Б"), ("Б", "А")])

    @patch("lab2.api")
    def test_continue(self, request):
        # В повторной порции API не возвращает полные метаданные.
        request.side_effect = [
            {
                "query": {
                    "pages": [
                        {
                            "title": "А",
                            "fullurl": "https://example.org",
                            "lastrevid": 1,
                            "links": [{"title": "Б"}],
                        }
                    ]
                },
                "continue": {"plcontinue": "next"},
            },
            {
                "query": {
                    "pages": [{"title": "А", "links": [{"title": "В"}, {"title": "Б"}]}]
                }
            },
        ]
        item = linked_pages("example.org", ["А"])["А"]
        self.assertEqual(item["links"], ["Б", "В"])
        self.assertEqual(item["revision"], 1)
        self.assertEqual(request.call_args.kwargs["plcontinue"], "next")

    def test_export(self):
        data = json.loads((ROOT / "wikimedia.json").read_text(encoding="utf8"))
        self.assertGreaterEqual(len(data["articles"]), 30)
        for section in ("articles", "wiktionary", "wikidata", "commons"):
            self.assertTrue(data[section])
            self.assertTrue(all(x["url"].startswith("https://") for x in data[section]))
        self.assertTrue(
            all(x["text"].strip() for x in data["articles"] + data["wiktionary"])
        )
        self.assertEqual(
            {a["wikidata_id"] for a in data["articles"] if a["wikidata_id"]},
            {e["id"] for e in data["wikidata"]},
        )
        self.assertTrue(internal_links(data["articles"]))

    def test_daily_picture(self):
        from potd import caption

        sample = '<div class="description">Птица в <a>Индии</a>.</div><p>Переводы</p>'
        self.assertEqual(caption(sample), "Птица в Индии.")
        self.assertEqual(caption("Bird. Template:Potd/2026-09-19 navigation"), "Bird.")
        self.assertTrue(
            any(img.with_suffix(".txt").is_file() for img in ROOT.glob("*.jpg"))
        )

    @patch("potd.files", return_value=[])
    @patch(
        "potd.api",
        return_value={"query": {"pages": [{"images": [{"title": "File:A.jpg"}]}]}},
    )
    def test_missing_image(self, _api, _files):
        from potd import picture

        with self.assertRaisesRegex(ValueError, "метаданных"):
            picture("2026-09-19")
