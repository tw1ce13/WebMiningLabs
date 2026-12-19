"""Ранжирование по всему доступному каталогу, включая единое исключение истории."""
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from data import CONFIG, catalog_at_cutoff


def genre_set(value):
    return set(value.split("|")) - {"(no genres listed)", ""}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a or b else 0.0


def rerank_mmr(indices, scores, genres, k, relevance_weight):
    """MMR сохраняет релевантность и штрафует жанровые повторы."""
    pool = list(indices)
    if not pool:
        return []
    spread = scores[pool[0]] - scores[pool[-1]]
    relevance = {i: (scores[i] - scores[pool[-1]]) / (spread or 1.0) for i in pool}
    penalty = dict.fromkeys(pool, 0.0)
    selected = []
    while pool and len(selected) < k:
        winner = max(pool, key=lambda i: relevance_weight * relevance[i]
                     - (1 - relevance_weight) * penalty[i])
        selected.append(winner)
        pool.remove(winner)
        for i in pool:
            penalty[i] = max(penalty[i], jaccard(genres[winner], genres[i]))
    return selected


class Recommender:
    """Общие индексы строятся только по train. Тест в класс не передаётся."""

    def __init__(self, movies):
        self.movies = movies

    def fit(self, train):
        self.catalog = catalog_at_cutoff(self.movies, train)
        self.ids = self.catalog.movieId.to_numpy()
        self.genres = [genre_set(s) for s in self.catalog.genres]
        self.users = {u: i for i, u in enumerate(sorted(train.userId.unique()))}
        self.seen = {}
        self.liked = {}
        for uid, history in train.groupby("userId"):
            self.seen[uid] = np.searchsorted(self.ids, history.movieId)
            positives = history[history.rating >= CONFIG["positive_rating"]]
            self.liked[uid] = np.searchsorted(self.ids, positives.movieId)
        self.popularity = np.bincount(np.searchsorted(self.ids, train.movieId)).astype(float)
        self._fit(train)
        return self

    def _fit(self, train):
        pass

    def _scores(self, uid):
        return self.popularity

    def recommend(self, uid, k=10, *, mmr=False):
        if k < 1:
            raise ValueError("K должен быть положительным")
        cold = uid not in self.users
        scores = (self.popularity if cold else self._scores(uid)).astype(float, copy=True)
        scores[self.seen.get(uid, [])] = -np.inf
        # Каталог отсортирован по ID, стабильная сортировка разрешает ничьи.
        ranked = np.argsort(-scores, kind="stable")
        ranked = ranked[np.isfinite(scores[ranked])]
        if mmr and not cold and len(self.liked[uid]):
            params = CONFIG["mmr"]
            pool = ranked[:max(k, params["pool_size"])]
            ranked = rerank_mmr(pool, scores, self.genres, k, params["lambda"])
        return [
            {"movieId": int(self.ids[i]), "title": self.catalog.title.iat[i],
             "genres": self.catalog.genres.iat[i], "score": round(float(scores[i]), 7)}
            for i in ranked[:k]
        ]


class ContentRecommender(Recommender):
    def _fit(self, train):
        # Год выпуска убран, чтобы одинаковый год не считался общей темой.
        text = self.catalog.title.str.replace(r"\s*\(\d{4}\)$", "", regex=True)
        genres = self.catalog.genres.str.replace("|", " ", regex=False)
        self.matrix = TfidfVectorizer(strip_accents="unicode", min_df=1,
                                      stop_words="english").fit_transform(text + " " + genres)

    def _scores(self, uid):
        liked = self.liked[uid]
        if not len(liked):
            return self.popularity
        profile = normalize(np.asarray(self.matrix[liked].mean(axis=0)))
        return (self.matrix @ profile.T).ravel()


class SVDRecommender(Recommender):
    def _fit(self, train):
        from surprise import Dataset, Reader, SVD

        source = Dataset.load_from_df(train[["userId", "movieId", "rating"]],
                                      Reader(rating_scale=(0.5, 5)))
        dataset = source.build_full_trainset()
        self.svd = SVD(random_state=CONFIG["seed"], **CONFIG["svd"]).fit(dataset)
        self.item_rows = np.array([dataset.to_inner_iid(i) for i in self.ids])

    def _scores(self, uid):
        # Формула predict(..., clip=False) векторизована по фильмам.
        model = self.svd
        u = model.trainset.to_inner_uid(uid)
        raw = model.trainset.global_mean + model.bu[u] + model.bi + model.qi @ model.pu[u]
        return raw[self.item_rows]


class ALSRecommender(Recommender):
    def _fit(self, train):
        from implicit.als import AlternatingLeastSquares

        positive = train.loc[train.rating >= CONFIG["positive_rating"]]
        rows = positive.userId.map(self.users)
        cols = np.searchsorted(self.ids, positive.movieId)
        matrix = csr_matrix((np.ones(len(positive), dtype="float32"), (rows, cols)),
                            shape=(len(self.users), len(self.ids)))
        self.als = AlternatingLeastSquares(use_gpu=False, num_threads=1,
                                         random_state=CONFIG["seed"], **CONFIG["als"])
        self.als.fit(matrix, show_progress=False)

    def _scores(self, uid):
        if not len(self.liked[uid]):
            return self.popularity
        return self.als.item_factors @ self.als.user_factors[self.users[uid]]


MODELS = {"popular": Recommender, "content": ContentRecommender, "svd": SVDRecommender,
          "als": ALSRecommender, "als_mmr": ALSRecommender}
