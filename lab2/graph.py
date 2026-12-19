"""Граф ссылок и число входящих ссылок внутри выбранного набора статей."""

import argparse
import json
import textwrap
from collections import Counter
from pathlib import Path

from graphviz import Digraph

ROOT = Path(__file__).resolve().parent


def internal_links(items):
    names = {p["title"] for p in items}
    if len(names) != len(items):
        raise ValueError("Повторяющиеся статьи")
    return sorted(
        {
            (src["title"], dst)
            for src in items
            for dst in src["links"]
            if dst in names and dst != src["title"]
        }
    )


def make_graph(items, edges):
    incoming = Counter(b for a, b in edges)
    nodes = {p["title"]: f"p{i}" for i, p in enumerate(items)}
    graph = Digraph(
        "Articles",
        engine="neato",
        graph_attr={
            "overlap": "false",
            "outputorder": "edgesfirst",
            "start": "42",
            "sep": "+21",
            "pad": "0.30",
            "pack": "35",
            "splines": "true",
            "bgcolor": "white",
        },
        node_attr={
            "style": "rounded,filled",
            "shape": "box",
            "fontname": "Arial",
            "fontsize": "11",
            "margin": "0.14,0.09",
            "color": "#467B9E",
        },
        edge_attr={
            "color": "#90AFC2",
            "arrowsize": "0.6",
            "penwidth": "0.8",
            "len": "3.2",
        },
    )
    for item in items:
        name = item["title"]
        label = textwrap.fill(name, 22, break_long_words=False)
        popular = incoming[name] >= 10
        graph.node(
            nodes[name],
            label=label,
            URL=item["url"],
            tooltip=f"{name} · {incoming[name]} входящих ссылок",
            fillcolor="#135B60" if popular else "#E6F3FA",
            fontcolor="white" if popular else "#123F5A",
        )
    for a, b in edges:
        graph.edge(nodes[a], nodes[b])
    return graph


def ranking(items, edges):
    from matplotlib import pyplot as plt

    counts = Counter(b for a, b in edges)
    names = sorted([p["title"] for p in items], key=lambda n: (-counts[n], n))[:10]
    fig, ax = plt.subplots(figsize=(9, 5.1))
    values = [counts[name] for name in names]
    bars = ax.barh(
        names,
        values,
        color=["#146365" if n == max(values) else "#477C9D" for n in values],
        height=0.64,
    )
    ax.bar_label(bars, padding=6, color="#153B52")
    ax.invert_yaxis()
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=8)
    ax.set_xticks([])
    ax.set_xlim(0, max(values) + 2)
    fig.suptitle(
        "Статьи с наибольшим числом входящих ссылок",
        x=0.045,
        y=0.96,
        ha="left",
        weight="bold",
        fontsize=15,
        color="#133F53",
    )
    fig.text(
        0.045,
        0.88,
        f"Учитываются только переходы между статьями выборки. Всего статей — {len(items)}.",
        color="#466578",
    )
    fig.tight_layout(rect=(0.035, 0.02, 1, 0.90))
    fig.savefig(ROOT / "search.png", dpi=175)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dot-only", action="store_true")
    p.add_argument("--ranking", action="store_true")
    args = p.parse_args()
    items = json.loads((ROOT / "wikimedia.json").read_text(encoding="utf8"))["articles"]
    edges = internal_links(items)
    graph = make_graph(items, edges)
    (ROOT / "graph.dot").write_text(graph.source, encoding="utf8")
    if args.ranking:
        ranking(items, edges)
    if not args.dot_only:
        for fmt in ("pdf", "svg"):
            (ROOT / f"graph.{fmt}").write_bytes(graph.pipe(format=fmt))
    print(f"Статей {len(items)}, направленных ссылок {len(edges)}")


if __name__ == "__main__":
    main()
