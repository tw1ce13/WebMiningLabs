"""Графики исходных данных, точности и охвата каталога."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from data import CONFIG

INK = "#163449"
TEAL = "#087E76"
GOLD = "#BA622D"
NAMES = {"popular": "Популярное", "content": "TF-IDF", "svd": "SVD",
         "als": "ALS", "als_mmr": "ALS + MMR"}


def axis_style(axis):
    axis.set_axisbelow(True)
    axis.spines[:].set_visible(False)
    axis.grid(axis="y", color="#E0E8EB", linewidth=0.7)
    axis.tick_params(length=0, pad=6, colors=INK)
    axis.margins(y=0.15)


def save(fig, out, name):
    fig.tight_layout(pad=1)
    fig.savefig(out / f"{name}.png", dpi=180, facecolor="white")
    plt.close(fig)


def draw_charts(ratings, movies, train, frame, focus, out):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "text.color": INK, "axes.labelcolor": INK, "axes.titlepad": 12})
    counts = ratings.rating.value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(8, 2.65))
    axis_style(ax)
    bars = ax.bar(np.arange(len(counts)), counts.values / 1000,
                  color=[TEAL if score >= CONFIG["positive_rating"] else "#8FA9B9"
                         for score in counts.index])
    ax.set_xticks(np.arange(len(counts)), [str(s).replace(".", ",") for s in counts.index])
    ax.bar_label(bars, labels=[f"{x/1000:.1f}".replace(".", ",") for x in counts.values],
                 fontsize=9, padding=3)
    ax.set_title("Число оценок, тыс.", loc="left", fontweight="bold")
    save(fig, out, "rating_distribution")

    fig, ax = plt.subplots(figsize=(6, 2.7))
    activity = ratings.groupby("userId").size()
    axis_style(ax)
    hist, _ = np.histogram(activity, [0, 50, 100, 200, 500, 1000, np.inf])
    bars = ax.bar(["< 50", "50–99", "100–199", "200–499", "500–999", "1000+"], hist, color=TEAL)
    ax.bar_label(bars, padding=3)
    ax.tick_params(axis="x", labelsize=9)
    ax.set_title("Число пользователей по длине истории", loc="left", fontweight="bold")
    save(fig, out, "user_activity")

    fig, ax = plt.subplots(figsize=(6, 2.7))
    density = np.array([len(ratings) / (ratings.userId.nunique() * len(movies)),
                        len(train) / (train.userId.nunique() * train.movieId.nunique())])
    axis_style(ax)
    bars = ax.bar(["Весь набор", "Обучение"], (1 - density) * 100, color=INK, width=0.5)
    ax.bar_label(bars, labels=[f"{r:.2%}".replace(".", ",") for r in 1 - density], padding=3)
    ax.set_title("Доля незаполненных ячеек, %", loc="left", fontweight="bold")
    save(fig, out, "sparsity")

    data = frame[frame.k == focus]
    total = data[data.history_group == "all"]
    warm = data[data.history_group == "warm"]
    labels = [NAMES[x] for x in total.model]
    fig, ax = plt.subplots(figsize=(8, 3.5))
    axis_style(ax)
    x = np.arange(len(total))
    groups = [(total, "Все", INK)] if warm.empty else [
        (total, "Все", INK), (warm, "С историей", TEAL)]
    for idx, (group, label, color) in enumerate(groups):
        bars = ax.bar(x + (idx - (len(groups) - 1) / 2) * .38, group.NDCG, .36,
                      color=color, label=label)
        ax.bar_label(bars, padding=3, labels=[f"{v:.3f}".replace(".", ",") for v in group.NDCG],
                     fontsize=9)
    ax.set_xticks(x, labels)
    ax.set_title(f"NDCG@{focus}", loc="left", fontweight="bold")
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.01), borderaxespad=0, ncol=2, frameon=False)
    save(fig, out, "model_comparison")

    fig, ax = plt.subplots(figsize=(8, 2.7))
    axis_style(ax)
    bars = ax.bar(labels, total.coverage * 100, color=[GOLD if name == "als_mmr" else TEAL
                                                      for name in total.model])
    ax.bar_label(bars, padding=3, labels=[f"{r:.2%}".replace(".", ",") for r in total.coverage])
    ax.set_title(f"Охват доступного каталога при K = {focus}", loc="left", fontweight="bold")
    save(fig, out, "coverage")
