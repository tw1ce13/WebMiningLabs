"""Загрузка MovieLens и единый для всех пользователей временной срез."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "experiment.json").read_text(encoding="utf-8"))
URL = "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip"


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def load_data(folder):
    """Кэшируем только исходный ZIP. CSV читаются прямо из него."""
    archive = folder / "ml-latest-small.zip"
    if not archive.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        response = requests.get(URL, timeout=(15, 90))
        response.raise_for_status()
        temporary = archive.with_suffix(".part")
        temporary.write_bytes(response.content)
        with ZipFile(temporary) as zf:
            for table in ("ratings", "movies"):
                zf.getinfo(f"ml-latest-small/{table}.csv")
        temporary.replace(archive)
    with ZipFile(archive) as zf:
        ratings = pd.read_csv(zf.open("ml-latest-small/ratings.csv"))
        movies = pd.read_csv(zf.open("ml-latest-small/movies.csv"))
    if ratings.isna().any().any() or not ratings.rating.between(0.5, 5).all():
        raise ValueError("Пропуски или недопустимые значения оценок")
    if ratings.duplicated(["userId", "movieId"]).any() or movies.movieId.duplicated().any():
        raise ValueError("Нарушена уникальность фильмов или пар пользователь / фильм")
    if not ratings.movieId.isin(movies.movieId).all():
        raise ValueError("В оценках есть фильмы вне каталога")
    return ratings, movies, hashlib.sha256(archive.read_bytes()).hexdigest()


def temporal_split(ratings, fraction=CONFIG["train_fraction"]):
    if not 0 < fraction < 1 or len(ratings) < 2:
        raise ValueError("Для разделения нужны две части данных")
    ordered = ratings.sort_values(["timestamp", "userId", "movieId"])
    cutoff = ordered.timestamp.iloc[int(fraction * len(ordered))]
    # Одновременные события попадают целиком в тест.
    train = ordered.loc[ordered.timestamp < cutoff].copy()
    if train.empty:
        raise ValueError("Нельзя получить два непустых интервала без пересечения времени")
    return train, ordered.loc[ordered.timestamp >= cutoff].copy()


def catalog_at_cutoff(movies, train):
    """Наличие фильма подтверждает хотя бы одна оценка до даты отсечения."""
    return movies[movies.movieId.isin(train.movieId)].sort_values("movieId").reset_index(drop=True)


def describe(ratings, movies, train, test):
    counts = ratings.groupby("userId").size()
    return {
        "ratings": len(ratings), "users": len(counts), "movies_in_catalog": len(movies),
        "rated_movies": int(ratings.movieId.nunique()),
        "sparsity": 1 - len(ratings) / (len(counts) * len(movies)),
        "mean_ratings_per_user": float(counts.mean()), "median_ratings_per_user": float(counts.median()),
        "max_ratings_per_user": int(counts.max()), "train_ratings": len(train),
        "test_ratings": len(test), "train_users": int(train.userId.nunique()),
        "test_users": int(test.userId.nunique()), "train_movies": int(train.movieId.nunique()),
        "train_sparsity": 1 - len(train) / (train.userId.nunique() * train.movieId.nunique()),
        "cutoff_utc": pd.to_datetime(test.timestamp.min(), unit="s", utc=True).isoformat(),
        "rating_distribution": {str(r): int(n) for r, n in ratings.rating.value_counts().sort_index().items()},
    }
