"""Проверки на маленьких искусственных данных, сеть и MovieLens не нужны."""
import math
import os
import unittest

import pandas as pd

from data import ROOT, catalog_at_cutoff, temporal_split
from evaluate import fit_models, make_groups
from metrics import aggregate, ranking_metrics
from models import MODELS, Recommender, SVDRecommender, rerank_mmr

os.environ.setdefault("SURPRISE_DATA_FOLDER", str(ROOT / "data" / ".surprise"))


class TestRanking(unittest.TestCase):
    def test_binary_metrics(self):
        recs = [{"movieId": mid} for mid in [2, 3, 5]]
        scores = ranking_metrics(recs, {2, 5, 7}, 3)
        self.assertAlmostEqual(scores["precision"], 2 / 3)
        self.assertAlmostEqual(scores["recall"], 2 / 3)
        self.assertAlmostEqual(scores["MAP"], (1 + 2 / 3) / 3)
        self.assertAlmostEqual(scores["NDCG"], 1.5 / (1.5 + 1 / math.log2(3)))

    def test_empty_and_duplicate(self):
        self.assertEqual(sum(ranking_metrics([], set(), 2).values()), 0)
        with self.assertRaises(ValueError):
            ranking_metrics([{"movieId": 7}] * 2, {7}, 2)
        with self.assertRaises(ValueError):
            ranking_metrics([], set(), 0)

    def test_coverage_and_genres(self):
        recs = {1: [{"movieId": 1, "genres": "Drama|War"}, {"movieId": 2, "genres": "Drama"}]}
        stats = aggregate(recs, {1: {1}}, [1], 2, 5)
        self.assertAlmostEqual(stats["ILD"], 0.5)
        self.assertEqual(stats["unique_films"], 2)
        self.assertEqual(stats["genre_diversity"], 2)
        self.assertEqual(stats["coverage"], 0.4)

    def test_mmr_can_promote_another_genre(self):
        genres = [{"War"}, {"War"}, {"Comedy"}]
        ids = rerank_mmr([0, 1, 2], [1, 0.9, 0.8], genres, 2, 0.2)
        self.assertEqual(ids, [0, 2])


class TestExperiment(unittest.TestCase):
    def setUp(self):
        self.movies = pd.DataFrame({
            "movieId": [60, 50, 40, 10, 30, 20],
            "title": ["Future", "Fifth", "Fourth", "First", "First Again", "Next"],
            "genres": ["War", "Horror", "Comedy", "Drama", "Drama", "War"],
        })
        ratings = pd.DataFrame([
            (2, 10, 4, 1), (2, 20, 1, 2), (3, 20, 1, 3), (3, 30, 2, 4),
            (5, 30, 5, 5), (5, 40, 4, 6), (5, 50, 4, 7), (2, 30, 4, 8),
            (7, 60, 5, 8), (7, 50, 4, 9)
        ], columns=["userId", "movieId", "rating", "timestamp"])
        self.train, self.test = temporal_split(ratings.sample(frac=1, random_state=4))

    def test_ties_stay_together_and_future_is_excluded(self):
        self.assertEqual(len(self.train), 7)
        self.assertLess(self.train.timestamp.max(), self.test.timestamp.min())
        self.assertNotIn(60, list(catalog_at_cutoff(self.movies, self.train).movieId))
        groups = make_groups(self.train, [2, 7])
        self.assertEqual(groups["cold"], [7])
        self.assertEqual(groups["1-19"], [2])

    def test_models_and_fallback(self):
        base = Recommender(self.movies).fit(self.train)
        for name, model in fit_models(self.train, self.movies, MODELS):
            with self.subTest(model=name):
                self.assertEqual(model.recommend(7, 3), base.recommend(7, 3))
                recs = model.recommend(2, 100, mmr=(name == "als_mmr"))
                self.assertEqual(sorted(x["movieId"] for x in recs), [30, 40, 50])
                if name in {"content", "als"}:
                    self.assertEqual(model.recommend(3), base.recommend(3))
                if name == "content":
                    self.assertEqual(recs[0]["movieId"], 30)

    def test_vectorized_svd_matches_surprise(self):
        model = SVDRecommender(self.movies).fit(self.train)
        for item in model.recommend(2):
            expected = model.svd.predict(2, item["movieId"], clip=False).est
            self.assertAlmostEqual(item["score"], expected, places=6)


if __name__ == "__main__":
    unittest.main()
