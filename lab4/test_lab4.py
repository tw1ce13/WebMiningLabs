"""Проверка качества и согласованности сохранённых результатов."""

import unittest

import numpy as np
import pandas as pd

from dishes import RESULT, SOURCES, aggregate, mentions
from files import DATA, OUTPUT, load
from preprocess import prepare, tokenize


class Lab4Tests(unittest.TestCase):
    def test_preprocessing(self):
        self.assertEqual(tokenize("<b>Студенты</b> и студентов"), ["студент", "студент"])
        self.assertFalse(prepare([{"title": "Очень коротко", "url": "a"}]))

    def test_sources(self):
        rows = load(DATA / "products.json")
        urls = {row["url"] for row in load(DATA / "products_tokens.json")}
        self.assertGreaterEqual(sum(bool(r["review_text"]) for r in rows if r["url"] in urls), 200)
        for name in ("news", "products"):
            docs = load(DATA / f"{name}_tokens.json")
            self.assertGreaterEqual(len(docs), 200)
            self.assertEqual(len(docs), len({doc["url"] for doc in docs}))
            self.assertTrue(all(len(doc["tokens"]) >= 5 for doc in docs))

    def test_synonyms_and_repeat_pages(self):
        self.assertEqual(mentions("Чак-чак, чакчак и чак чак"), ["чак-чак"])
        self.assertEqual(mentions("Татарский треугольник, эчпочмак"), ["эчпочмак"])
        pages = load(SOURCES)
        pages["Пермь"] += pages["Пермь"]
        self.assertEqual(aggregate(pages), load(RESULT))

    def test_coherence_and_distributions(self):
        for name in ("news", "products"):
            for method in ("lda", "nmf"):
                prefix = OUTPUT / f"{name}_auto_{method}"
                model = load(OUTPUT / f"{prefix.name}_topics.json")
                curve = {int(k): v for k, v in model["coherence_by_k"].items()}
                self.assertEqual(set(curve), set(range(3, 21)))
                self.assertEqual(model["k"], max(curve, key=curve.get))
                self.assertAlmostEqual(model["coherence"], curve[model["k"]])
                scores = pd.read_csv(OUTPUT / f"{prefix.name}_documents.csv").filter(regex=r"^topic_")
                self.assertEqual(scores.shape, (model["documents"], model["k"]))
                np.testing.assert_allclose(scores.sum(axis=1), 1, atol=1e-6)
                self.assertTrue((scores >= 0).all().all())

    def test_each_city_has_one_cluster(self):
        reports = load(OUTPUT / "cities_clusters.json")
        for result in reports["methods"].values():
            cities = [city for c in result["clusters"] for city in c["cities"]]
            self.assertEqual(len(result["clusters"]), reports["clusters"])
            self.assertCountEqual(cities, list(load(RESULT)))


if __name__ == "__main__":
    unittest.main()
