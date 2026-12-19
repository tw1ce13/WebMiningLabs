"""Консольный запуск лабораторной работы № 6."""
import argparse
import os
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS",
            "VECLIB_MAXIMUM_THREADS"):
    os.environ[key] = "1"

from data import ROOT, load_data, temporal_split, write_json
from evaluate import evaluate, fit_models
from models import MODELS


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Сравнение рекомендаций на MovieLens")
    parser.add_argument("--dataset", choices=["movielens"], default="movielens")
    parser.add_argument("--model", choices=[*MODELS, "all"], default="all")
    parser.add_argument("--user-id", type=int, help="ID профиля для персональной выдачи")
    parser.add_argument("--k", type=int, nargs="+", help="Одна или несколько длин списка")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.k and min(args.k) <= 0:
        parser.error("K должен быть положительным")
    args.k = sorted(set(args.k or ([5, 10, 20] if args.evaluate else [10])))
    return args


def main(argv=None):
    args = parse_args(argv)
    os.environ.setdefault("SURPRISE_DATA_FOLDER", str(args.data_dir / ".surprise"))
    os.environ.setdefault("MPLCONFIGDIR", str(args.data_dir / ".mpl"))
    ratings, movies, checksum = load_data(args.data_dir)
    train, test = temporal_split(ratings)
    names = list(MODELS) if args.model == "all" else [args.model]
    if args.evaluate:
        out = args.output or ROOT / "results"
        evaluate(ratings, movies, train, test, checksum, args.k, names, out)
        if args.user_id is None:
            return
    uid = args.user_id if args.user_id is not None else 18
    if args.evaluate:
        user_dir = out / f"user-{uid}"
    else:
        user_dir = args.output or ROOT / "results" / f"user-{uid}"
    user_dir.mkdir(parents=True, exist_ok=True)
    recommendations = {}
    for name, model in fit_models(train, movies, names):
        recs = model.recommend(uid, max(args.k), mmr=(name == "als_mmr"))
        recommendations[name] = recs
        print(f"\n{name} для профиля {uid}")
        for position, item in enumerate(recs, 1):
            print(f"{position:>3}. {item['title']}")
    write_json(user_dir / "recs.json", {
        "user_id": uid, "k": max(args.k), "recommendations": recommendations,
    })


if __name__ == "__main__":
    main()
