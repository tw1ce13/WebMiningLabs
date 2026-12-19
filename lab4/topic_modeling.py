"""LDA на частотах и NMF на TF-IDF с единым словарём и оценкой c_v."""

import argparse
import math
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from gensim.corpora import Dictionary
from gensim.models import CoherenceModel, LdaModel
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from files import DATA, export_name, load, save

COLORS = {"lda": "#23658A", "nmf": "#097462"}
LABELS = {"news": "Новости СФУ", "products": "Описания и отзывы", "mixed": "Общий корпус"}
SEED = 42


class Corpus:
    def __init__(self, dataset):
        datasets = ("news", "products") if dataset == "mixed" else (dataset,)
        rows = [r for name in datasets for r in load(DATA / f"{name}_tokens.json")]
        self.vocab = Dictionary(row["tokens"] for row in rows)
        self.vocab.filter_extremes(no_below=2, no_above=0.8, keep_n=1800)
        # Отдельно исключаем документы, для которых после отбора не осталось признаков.
        self.rows = [row for row in rows if self.vocab.doc2bow(row["tokens"])]
        if not self.rows:
            raise ValueError("В корпусе нет слов, повторяющихся в разных документах")
        self.tokens = [row["tokens"] for row in self.rows]
        self.bow = [self.vocab.doc2bow(words) for words in self.tokens]
        vectorizer = TfidfVectorizer(vocabulary=self.vocab.token2id, lowercase=False,
                                     token_pattern=r"(?u)\b\w+\b", sublinear_tf=True)
        self.tfidf = vectorizer.fit_transform(" ".join(words) for words in self.tokens)


@dataclass
class Fitted:
    k: int
    topics: list
    scores: np.ndarray
    coherence: float


def fit(corpus, method, k, top_n):
    if method == "lda":
        model = LdaModel(corpus=corpus.bow, id2word=corpus.vocab, num_topics=k, passes=15,
                         iterations=70, random_state=SEED, minimum_probability=0)
        weights = model.get_topics()
        scores = model.inference(corpus.bow)[0]
    else:
        model = NMF(n_components=k, init="nndsvda", max_iter=1200, random_state=SEED)
        scores = model.fit_transform(corpus.tfidf)
        # При приведении тем к единичной сумме сохраняем произведение W и H.
        scores *= model.components_.sum(axis=1)
        weights = normalize(model.components_, norm="l1")
    scores = normalize(scores, norm="l1")
    topics = []
    for coefficients in weights:
        top = np.argsort(-coefficients)[:top_n]
        topics.append({corpus.vocab[int(idx)]: float(coefficients[idx])
                       for idx in top if coefficients[idx] > 0})
    cm = CoherenceModel(topics=[list(topic) for topic in topics], texts=corpus.tokens,
                        dictionary=corpus.vocab, coherence="c_v", topn=top_n, processes=1)
    coherence = float(cm.get_coherence())
    if not np.isfinite(coherence):
        raise ValueError(f"Не удалось рассчитать c_v при K={k}")
    return Fitted(k, topics, scores, coherence)


def save_figure(fig, path):
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_top_words(topics, title, color, path):
    cols = min(3, len(topics))
    rows = math.ceil(len(topics) / cols)
    height = max(2.4, .29 * max(map(len, topics)) + .8)
    fig, axes = plt.subplots(rows, cols, figsize=(cols * 4.6, rows * height),
                             squeeze=False, layout="constrained")
    fig.suptitle(f"{title}   ·   Вес слова в теме", weight="bold", fontsize=15)
    for i, ax in enumerate(axes.flat):
        if i >= len(topics):
            ax.set_visible(False)
            continue
        ax.barh(list(topics[i]), list(topics[i].values()), color=color)
        ax.invert_yaxis()
        ax.set_title(f"Тема {i + 1}", loc="left", weight="bold")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(labelsize=9)
    save_figure(fig, path)


def coherence_plot(curve, best, title, color, path):
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(list(curve), list(curve.values()), "-o", color=color, ms=4)
    ax.scatter([best.k], [best.coherence], marker="D", color="#CE582E", s=60, zorder=3)
    ax.set(xticks=list(curve), xlabel="Число тем K", ylabel="Согласованность c_v")
    ax.set_title(f"{title}   ·   Максимум {best.coherence:.4f} при K = {best.k}", loc="left")
    ax.grid(axis="y", alpha=.25)
    save_figure(fig, path)


def export(corpus, dataset, method, best, curve, prefix):
    base = f"{prefix}_{method}"
    color = COLORS[method]
    title = f"{LABELS[dataset]}   /   {method.upper()}"
    dominant = np.where(best.scores.sum(axis=1) > 0, best.scores.argmax(axis=1) + 1, 0)
    metadata = pd.DataFrame([{"url": row["url"], "title": row["title"]} for row in corpus.rows])
    metadata["dominant_topic"] = dominant
    for i in range(best.k):
        metadata[f"topic_{i + 1}"] = best.scores[:, i]
    metadata.to_csv(f"{base}_documents.csv", index=False, encoding="utf-8-sig")
    save(Path(f"{base}_topics.json"), {
        "dataset": dataset, "method": method, "documents": len(metadata), "vocabulary": len(corpus.vocab),
        "k": best.k, "coherence": best.coherence, "coherence_by_k": curve,
        "topics": [{"id": i, "words": words} for i, words in enumerate(best.topics, 1)],
    })
    plot_top_words(best.topics, title, color, f"{base}_topwords.png")
    if len(curve) > 1:
        coherence_plot(curve, best, title, color, f"{base}_coherence.png")
    counts = np.bincount(dominant, minlength=best.k + 1)
    start = 0 if counts[0] else 1
    ticks = np.arange(start, best.k + 1)
    fig, ax = plt.subplots(figsize=(max(7, best.k * .55), 4))
    bars = ax.bar(ticks, counts[start:], color=color)
    ax.bar_label(bars, padding=3)
    ax.set(xticks=ticks, xlabel="Номер ведущей темы" + (" (0 — без темы)" if not start else ""),
           ylabel="Документы", ylim=(0, 1.18 * counts.max()))
    ax.set_title(f"{title}   ·   {len(metadata)} документов", loc="left", weight="bold")
    save_figure(fig, f"{base}_documents.png")


def compare_plot(results, dataset, path):
    fig, ax = plt.subplots(figsize=(6.8, 3.2))
    ticks = [f"{m.upper()}  ·  K = {result.k}" for m, result in results.items()]
    bars = ax.barh(ticks, [r.coherence for r in results.values()], color=list(COLORS.values()), height=.58)
    ax.bar_label(bars, fmt="%.4f", padding=5)
    ax.set(xlabel="Согласованность c_v", xlim=(0, 1.08))
    ax.set_title(LABELS[dataset], loc="left", weight="bold")
    save_figure(fig, path)


def main():
    parser = argparse.ArgumentParser(description="Тематическое моделирование")
    parser.add_argument("--dataset", choices=LABELS, required=True)
    parser.add_argument("--method", choices=("lda", "nmf", "both"), default="both")
    parser.add_argument("--topics", default="auto")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--top-words", type=int, default=10)
    parser.add_argument("--output", help="Префикс файлов в output")
    args = parser.parse_args()
    prefix = export_name(args.output or args.dataset)
    corpus = Corpus(args.dataset)
    maximum = min(corpus.tfidf.shape)
    if not 2 <= args.top_words <= len(corpus.vocab):
        parser.error(f"Для --top-words допустимы значения от 2 до {len(corpus.vocab)}")
    if args.topics == "auto":
        candidates = range(3, min(20, maximum) + 1)
    elif args.topics.isdecimal() and 2 <= int(args.topics) <= maximum:
        candidates = [int(args.topics)]
    else:
        parser.error(f"Укажите --topics auto либо число от 2 до {maximum}")
    if not candidates:
        parser.error("Слишком мало данных для автоматического выбора K")
    methods = list(COLORS) if args.method == "both" or args.compare else [args.method]
    results = {}
    with threadpool_limits(limits=1):
        for method in methods:
            curve = {}
            for k in candidates:
                result = fit(corpus, method, k, args.top_words)
                curve[k] = result.coherence
                print(f"{method.upper()}    K={k:2d}    c_v={result.coherence:.5f}", flush=True)
                if method not in results or result.coherence > results[method].coherence:
                    results[method] = result
            export(corpus, args.dataset, method, results[method], curve, prefix)
    if args.compare:
        compare_plot(results, args.dataset, f"{prefix}_compare.png")


if __name__ == "__main__":
    main()
