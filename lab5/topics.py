"""Тематическая группировка мультимодальных описаний роликов."""

import csv
import re
from functools import lru_cache

from pymorphy3 import MorphAnalyzer
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

from common import RESULTS, arguments, load, save, videos

STOP = {
    "этот",
    "так",
    "как",
    "для",
    "при",
    "свой",
    "наш",
    "ваш",
    "уже",
    "весь",
    "два",
    "три",
    "его",
    "её",
    "она",
    "оно",
    "они",
    "что",
    "только",
    "который",
    "между",
    "через",
    "пока",
    "мочь",
    "быть",
    "ещё",
    "здесь",
    "там",
    "тот",
    "такой",
    "это",
    "после",
    "когда",
    "куда",
    "один",
    "другой",
    "очень",
    "первый",
    "сам",
    "сразу",
    "над",
    "под",
    "без",
    "затем",
    "the",
    "and",
    "with",
    "from",
    "for",
    "this",
    "that",
    "you",
}


@lru_cache(maxsize=1)
def dictionary():
    return MorphAnalyzer()


@lru_cache(maxsize=20000)
def lemma(token):
    return dictionary().parse(token)[0].normal_form if re.search("[а-яё]", token) else token


def document(video):
    folder = RESULTS / video["id"]
    events = load(folder / "events.json")
    if events["sha256"] != video["sha256"]:
        raise ValueError("Повторите events.py")
    labels = {e["text"] for e in events["events"] if e["type"] == "object"}
    transcript = " ".join(e["text"] for e in events["events"] if e["type"] == "speech")
    text = " ".join(
        [
            video["title"],
            video.get("description") or "",
            " ".join(video.get("tags") or []),
            transcript,
            *sorted(labels),
        ]
    )
    tokens = (lemma(t) for t in re.findall("[а-яёa-z]{3,}", text.lower()))
    return " ".join(t for t in tokens if t not in STOP and len(t) > 2)


def group(rows, docs, requested):
    tfidf = TfidfVectorizer(max_features=5000, sublinear_tf=True)
    features = tfidf.fit_transform(docs)
    names = tfidf.get_feature_names_out()
    features.sort_indices()
    distinct = {(tuple(row.indices), tuple(row.data)) for row in features}
    count = min(requested, len(distinct))
    model = KMeans(n_clusters=count, random_state=42, n_init=20)
    labels = model.fit_predict(features)
    for row, label in zip(rows, labels):
        row["cluster"] = int(label)
    score = None
    if 1 < len(set(labels)) < len(rows):
        score = round(float(silhouette_score(features, labels)), 4)
    clusters = []
    for i, center in enumerate(model.cluster_centers_):
        words = [names[j] for j in center.argsort()[::-1] if center[j] > 0][:8]
        clusters.append({"cluster": i, "size": int((labels == i).sum()), "keywords": words})
    return {"silhouette": score, "clusters": clusters, "videos": rows}


def main():
    parser = arguments(__doc__)
    parser.add_argument("--clusters", type=int, default=3)
    args = parser.parse_args()
    if args.clusters < 1:
        parser.error("Нужно указать хотя бы один кластер")
    rows, docs, errors = [], [], []
    for video in videos():
        try:
            doc = document(video)
            if not doc:
                raise ValueError("Нет слов для анализа")
            docs.append(doc)
            rows.append({"id": video["id"], "title": video["title"]})
        except (OSError, ValueError) as exc:
            errors.append({"id": video["id"], "error": str(exc)})
    if not docs:
        save(RESULTS / "topics_errors.json", errors)
        raise SystemExit("Нет документов для кластеризации")
    report = group(rows, docs, args.clusters)
    report["errors"] = errors
    save(RESULTS / "topics.json", report)
    with (RESULTS / "topics.csv").open("w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(output, ["id", "title", "cluster"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(report["clusters"], "silhouette", report["silhouette"])


if __name__ == "__main__":
    main()
