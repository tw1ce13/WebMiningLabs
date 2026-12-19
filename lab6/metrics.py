"""Двоичная релевантность. Все метрики считаются на списках без повторов."""
from itertools import combinations
from math import log2
from statistics import fmean

from models import genre_set, jaccard


def ranking_metrics(recommendations, relevant, k):
    if k < 1:
        raise ValueError("K должен быть положительным")
    ids = [x["movieId"] for x in recommendations[:k]]
    if len(set(ids)) != len(ids):
        raise ValueError("В выдаче повторяется фильм")
    positions = [rank for rank, movie in enumerate(ids, 1) if movie in relevant]
    ideal = min(k, len(relevant))
    ap = sum(hits / rank for hits, rank in enumerate(positions, 1))
    dcg = sum(1 / log2(rank + 1) for rank in positions)
    idcg = sum(1 / log2(j + 1) for j in range(1, ideal + 1))
    return {
        "precision": len(positions) / k,
        "recall": len(positions) / len(relevant) if relevant else 0.0,
        "MAP": ap / ideal if ideal else 0.0,
        "NDCG": dcg / idcg if idcg else 0.0,
    }


def aggregate(predictions, targets, users, k, catalog_size):
    scores, unique, breadth, distances = [], set(), [], []
    for uid in users:
        items = predictions[uid][:k]
        scores.append(ranking_metrics(items, targets[uid], k))
        unique.update(x["movieId"] for x in items)
        genres = [genre_set(x["genres"]) for x in items]
        breadth.append(len(set().union(*genres)))
        pairs = [1 - jaccard(a, b) for a, b in combinations(genres, 2) if a and b]
        distances.append(fmean(pairs) if pairs else 0.0)
    return {
        **{name: fmean(row[name] for row in scores) for name in scores[0]},
        "unique_films": len(unique), "coverage": len(unique) / catalog_size,
        "genre_diversity": fmean(breadth), "ILD": fmean(distances),
    }


def paired_difference(first, second, targets, users, k, seed, draws=10000):
    """Парный бутстреп NDCG по пользователям на фиксированном тесте."""
    import numpy as np

    diffs = np.array([
        ranking_metrics(first[u], targets[u], k)["NDCG"]
        - ranking_metrics(second[u], targets[u], k)["NDCG"] for u in users
    ])
    sample = np.random.default_rng(seed).choice(diffs, size=(draws, len(users)))
    lower, upper = np.quantile(sample.mean(axis=1), [0.025, 0.975])
    return {"ndcg_difference": float(diffs.mean()), "bootstrap_draws": draws,
            "ci95": [float(lower), float(upper)],
            "wins": int((diffs > 0).sum()), "ties": int((diffs == 0).sum()),
            "losses": int((diffs < 0).sum())}
