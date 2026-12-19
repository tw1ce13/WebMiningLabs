"""Сравнение разбиений городов по частоте упоминания блюд."""

import argparse
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sklearn.cluster import AgglomerativeClustering, KMeans, SpectralClustering
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from dishes import RESULT
from files import export_name, load, save

METHODS = {"kmeans": "k-means", "ward": "Метод Уорда", "spectral": "Спектральный"}
PAIRS = (("Пермь", "Кунгур"), ("Казань", "Уфа"))


def features(raw):
    matrix = pd.DataFrame.from_dict({c: row["dishes"] for c, row in raw.items()}, orient="index")
    matrix = matrix.loc[:, (matrix > 0).any()]
    if not matrix.ge(0).all().all() or not matrix.le(1).all().all():
        raise ValueError("Для каждого блюда нужна частота от 0 до 1")
    if (matrix.sum(axis=1) == 0).any():
        raise ValueError("Не у каждого города найдены блюда. Проверьте исходные статьи.")
    return matrix


def kmeans(x, k):
    return KMeans(n_clusters=k, n_init=50, random_state=42).fit(x)


def groups(matrix, labels):
    frequency = matrix.groupby(labels).mean()
    result = []
    for group_id in frequency.index:
        row = frequency.loc[group_id]
        top = row[row > 0].nlargest(4).to_dict()
        result.append({"id": int(group_id), "cities": matrix.index[labels == group_id].tolist(),
                       "top_dishes": top})
    return result


def evaluate(matrix, k):
    x = normalize(matrix.to_numpy())
    similarity = cosine_similarity(x)
    labels = {
        "kmeans": kmeans(x, k).labels_,
        "ward": AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(x),
        "spectral": SpectralClustering(n_clusters=k, affinity="precomputed", random_state=42,
                                       n_init=50).fit_predict(similarity),
    }
    results = {}
    for name, values in labels.items():
        cluster = dict(zip(matrix.index, (values + 1).tolist()))
        results[name] = {
            "silhouette": float(silhouette_score(x, values)),
            "labels": cluster,
            "clusters": groups(matrix, values + 1),
            "same_cluster": {f"{a} и {b}": cluster[a] == cluster[b] for a, b in PAIRS},
        }
    ari = {f"{a}/{b}": float(adjusted_rand_score(labels[a], labels[b]))
           for a, b in combinations(labels, 2)}
    curve = {}
    for count in range(2, len(matrix)):
        fit = kmeans(x, count)
        curve[count] = {"silhouette": float(silhouette_score(x, fit.labels_)), "inertia": float(fit.inertia_)}
    return {"clusters": k, "methods": results, "adjusted_rand_index": ari, "kmeans_by_k": curve}


def draw(matrix, report, prefix):
    # Номера кластеров локальны для каждого столбца. Частоты оставлены в шкале [0, 1].
    methods = report["methods"]
    assignments = pd.DataFrame({METHODS[name]: info["labels"] for name, info in methods.items()})
    by_group = assignments.sort_values("k-means").index
    ordered = matrix.loc[by_group]
    ordered = ordered[ordered.mean().sort_values(ascending=False).index]
    fig, (left, right) = plt.subplots(1, 2, figsize=(16, 6), width_ratios=(1, 3.7), layout="constrained")
    sns.heatmap(assignments.loc[by_group], cmap="Blues", annot=True, fmt="d", cbar=False,
                linewidths=1, ax=left)
    left.tick_params(axis="x", labelrotation=35)
    left.set_title("Номера групп", loc="left", weight="bold")
    sns.heatmap(ordered, vmin=0, vmax=1, cmap="BuGn", cbar=True, linewidths=.65,
                yticklabels=False, xticklabels=True, ax=right)
    right.tick_params(axis="x", labelrotation=90)
    right.set_title("Доля страниц с упоминанием блюда", loc="left", weight="bold")
    fig.savefig(f"{prefix}_clusters.png", dpi=150)
    plt.close(fig)

    curve = report["kmeans_by_k"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for axis, name, label in zip(axes, ("inertia", "silhouette"),
                                 ("Сумма квадратов расстояний", "Коэффициент силуэта")):
        values = [v[name] for v in curve.values()]
        axis.plot(list(curve), values, "o-", color="#156585")
        k = report["clusters"]
        axis.scatter(k, curve[k][name], marker="D", s=60, color="#D76B38", zorder=3)
        axis.set(xticks=list(curve), xlabel="Число групп K")
        axis.set_title(label, loc="left")
        axis.grid(axis="y", alpha=.28)
    fig.suptitle(f"Подбор K для k-means   ·   выбранное K = {report['clusters']}", weight="bold")
    fig.savefig(f"{prefix}_evaluation.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Кластеризация по частотам упоминаний блюд")
    parser.add_argument("--clusters", type=int, default=4)
    parser.add_argument("--output", default="cities")
    args = parser.parse_args()
    matrix = features(load(RESULT))
    if not 2 <= args.clusters < len(matrix):
        parser.error("Нужно как минимум две группы и больше городов, чем групп")
    prefix = export_name(args.output)
    with threadpool_limits(limits=1):
        report = evaluate(matrix, args.clusters)
    save(Path(f"{prefix}_clusters.json"), report)
    draw(matrix, report, prefix)
    for method, info in report["methods"].items():
        print(METHODS[method], round(info["silhouette"], 4), info["same_cluster"])


if __name__ == "__main__":
    main()
