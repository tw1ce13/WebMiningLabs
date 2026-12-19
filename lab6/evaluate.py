"""Единый эксперимент для всех алгоритмов и групп активности."""
from time import perf_counter

import pandas as pd

from data import CONFIG, describe, write_json
from metrics import aggregate, paired_difference
from models import MODELS
from review import examples


def fit_models(train, movies, names):
    fitted = {}
    for name in names:
        cls = MODELS[name]
        if cls not in fitted:
            start = perf_counter()
            fitted[cls] = cls(movies).fit(train)
            print(f"Обучена модель {name} за {perf_counter() - start:.2f} с", flush=True)
        yield name, fitted[cls]


def make_groups(train, users):
    counts = train.groupby("userId").size().to_dict()
    return {
        "all": users,
        "cold": [u for u in users if u not in counts],
        "warm": [u for u in users if u in counts],
        "1-19": [u for u in users if 0 < counts.get(u, 0) < 20],
        "20+": [u for u in users if counts.get(u, 0) >= 20],
    }


def evaluate(ratings, movies, train, test, checksum, ks, names, out):
    positives = test.loc[test.rating >= CONFIG["positive_rating"]]
    targets = positives.groupby("userId").movieId.agg(set).to_dict()
    if not targets:
        raise ValueError("В тесте нет релевантных фильмов")
    users = sorted(targets)
    groups = make_groups(train, users)
    catalog_size = train.movieId.nunique()
    evaluation = {
        "archive_sha256": checksum, "config": CONFIG, "k_values": ks, "models": list(names),
        "evaluated_users": len(users), "positives_in_test": len(positives),
        "positives_outside_catalog": int((~positives.movieId.isin(train.movieId)).sum()),
        "history_groups": {g: len(ids) for g, ids in groups.items()},
    }
    predictions, rows = {}, []
    for name, model in fit_models(train, movies, names):
        predictions[name] = {
            uid: model.recommend(uid, max(ks), mmr=(name == "als_mmr")) for uid in users
        }
        for k in ks:
            for group, subset in groups.items():
                if subset:
                    rows.append(dict(model=name, k=k, history_group=group, users=len(subset),
                                     **aggregate(predictions[name], targets, subset, k, catalog_size)))

    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "metrics.csv", index=False, float_format="%.10f")
    write_json(out / "eda.json", describe(ratings, movies, train, test))
    if "popular" in names and "als" in names:
        evaluation["als_minus_popular"] = [
            dict(group=segment, k=k, **paired_difference(
                predictions["als"], predictions["popular"], targets, groups[segment], k,
                seed=CONFIG["seed"]))
            for segment in ("all", "warm") if groups[segment] for k in ks
        ]
    write_json(out / "evaluation.json", evaluation)
    # Сохраняем примеры выдачи, исходная матрица оценок в результаты не попадает.
    sample = groups["warm"][:2] + groups["cold"][:2]
    write_json(out / "recs.json", {
        name: {str(u): predictions[name][u] for u in sample} for name in names
    })
    write_json(out / "manual_review.json",
               examples(train, targets, movies, predictions, sample[:2], min(10, max(ks))))
    focus = 10 if 10 in ks else ks[-1]
    print(frame[(frame.k == focus) & (frame.history_group == "all")].to_string(index=False))
    from plots import draw_charts
    draw_charts(ratings, movies, train, frame, focus, out)
