"""Проверки без запросов к сайтам."""

import json
import unittest
from urllib.parse import urljoin

import pandas as pd
from scrapy import Selector
from scrapy.exceptions import DropItem
from scrapy.http import HtmlResponse

from analyze import BASE, describe_prices, prepare
from webmining_lab4.items import News, Product
from webmining_lab4.pipelines import (
    CleaningPipeline, DuplicationPipeline, FuzzyDuplicationPipeline, ValidationPipeline,
)
from webmining_lab4.spiders.ecommerce import read_card
from webmining_lab4.spiders.news import NewsSpider


class Lab3Tests(unittest.TestCase):
    def test_validation_and_exact_duplicates(self):
        validate = ValidationPipeline()
        with self.assertRaises(DropItem):
            validate.process_item(News("", "https://example.org/1", "test"))
        clean = CleaningPipeline()
        first = clean.process_item(News(" Жизнь  <b>вуза</b> ", "https://example.org/1", "test"))
        other = clean.process_item(News("Заголовок", "https://example.org/1#foot", "test"))
        self.assertEqual(first.normalized_title, "жизнь вуза")
        dedup = DuplicationPipeline()
        dedup.process_item(first)
        with self.assertRaises(DropItem):
            dedup.process_item(other)

    def test_fuzzy_dedup_preserves_different_capacity(self):
        clean, fuzzy = CleaningPipeline(), FuzzyDuplicationPipeline()
        for i, capacity in enumerate((128, 256)):
            row = Product("Laptop Alpha", f"https://example.org/{i}", "test", "laptops",
                          f"Ultra compact and lightweight notebook with {capacity} GB SSD")
            fuzzy.process_item(clean.process_item(row))
        row.description += "."
        row.url = "https://example.org/3"
        with self.assertRaises(DropItem):
            fuzzy.process_item(clean.process_item(row))

    def test_rendered_product(self):
        card = Selector(text="""
        <a class="title" title="Test Model" href="/p">Test...</a>
        <span class="price">$1,299.50</span><div class="ratings">
        <span itemprop="reviewCount">7</span><i class="ws-icon-star"></i></div>""")
        product = read_card(card, "laptops", lambda href: urljoin("https://example.org", href))
        cleaned = CleaningPipeline().process_item(product)
        self.assertEqual((cleaned.title, cleaned.price, cleaned.reviews, cleaned.rating),
                         ("Test Model", 1299.50, 7, 1))

    def test_archive_keyword_filter(self):
        doc = HtmlResponse("https://news.sfu-kras.ru/all", encoding="utf-8", body="""
            <article class="news-item"><a class="news-item-link" href="/node/1">
            <h3 class="news-item-title">Форум</h3></a>
            <div class="news-item-annotation"><b>Стипендии</b></div></article>""")
        self.assertEqual(len(list(NewsSpider(keywords="спорт,СТИПЕНДИИ").parse(doc))), 1)
        self.assertFalse(list(NewsSpider(keywords="спорт").parse(doc)))

    def test_median_mode_and_outliers(self):
        df = pd.DataFrame({"price": [100] * 12 + [None, 10000], "category": ["pc"] * 12 + [None, "phone"]})
        cleaned, values, _ = describe_prices(df)
        self.assertEqual(values.iloc[-2], 100)
        self.assertEqual(cleaned.category.unique().tolist(), ["pc"])
        self.assertEqual(len(cleaned), 13)
        self.assertEqual(len(describe_prices(cleaned)[0]), 13)

    def test_exports(self):
        news = pd.DataFrame(json.loads((BASE / "news.json").read_text(encoding="utf-8")))
        products = pd.read_csv(BASE / "products.csv")
        for frame in (news, products):
            self.assertGreaterEqual(len(frame), 100)
            self.assertEqual(len(prepare(frame, "test")[0]), len(frame))


if __name__ == "__main__":
    unittest.main()
