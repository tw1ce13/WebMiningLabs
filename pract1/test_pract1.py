import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from archive import download_part, in_domain, index_blocks
from pract1 import search


class TestSearch(unittest.TestCase):
    def test_suffix(self):
        self.assertTrue(in_domain("https://do.pstu.ru", "pstu.ru"))
        self.assertFalse(in_domain("https://notpstu.ru", "pstu.ru"))
        self.assertFalse(in_domain("https://pstu.ru.example.org", "pstu.ru"))

    def test_multiple_keywords(self):
        args = Namespace(
            domain="pstu.ru",
            keywords=["about"],
            text=["ПНИПУ", "перм"],
            source="sample",
            limit=1,
            show_text=False,
        )
        item = {
            "url": "https://pstu.ru/ABOUT/",
            "timestamp": "20250719062230",
            "fragment": "Пермь и ПНИПУ",
        }
        bad = dict(item, fragment="Только ПНИПУ")
        rows = list(search([bad, item, item], args))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "2025-07-19")
        self.assertIn("Пермь", rows[0][-1])

    def test_range_required(self):
        with patch("archive.SESSION.get") as request:
            request.return_value.__enter__.return_value.status_code = 200
            self.assertRaises(ValueError, download_part, "a.gz", 0, 100)
            request.return_value.__enter__.return_value.raw.read.assert_not_called()

    def test_block_boundaries(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "cluster.idx"
            p.write_bytes(
                b"ru,a)/ x\nru,pstu)/a x\nru,pstu,do)/ x\nru,pstux)/ x\nru,z)/ x\n"
            )
            self.assertEqual(len(list(index_blocks(p, "pstu.ru"))), 3)

    @patch("archive.download_part", return_value=b"invalid warc")
    def test_broken_page(self, _):
        from archive import page

        with self.assertRaises(ValueError):
            page(
                {"filename": "bad.gz", "offset": 0, "length": 10, "url": "https://a.ru"}
            )

    def test_auto_source(self):
        import requests
        from pract1 import index_rows

        response = requests.Response()
        response.status_code = 504
        with (
            patch("sys.stderr"),
            patch("pract1.api", side_effect=requests.HTTPError(response=response)),
            patch("pract1.direct", return_value=["row"]) as read,
        ):
            self.assertEqual(index_rows("auto", "pstu.ru", 3), ["row"])
            read.assert_called_once_with("pstu.ru", 3)
            response.status_code = 403
            self.assertRaises(requests.HTTPError, index_rows, "auto", "pstu.ru", 3)
