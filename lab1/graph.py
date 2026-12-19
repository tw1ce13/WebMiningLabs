"""Построение графов по таблице терминов, без повторного обращения к сайтам."""

import argparse
from collections import defaultdict
from itertools import combinations
from math import sqrt

from graphviz import Graph
from lab1 import ROOT, domain, read_csv, write_csv


def connections(sources, terms, threshold=2, external=False):
    for a, b in combinations(sorted(terms), 2):
        if external and domain(sources[a]["url"]) == domain(sources[b]["url"]):
            continue
        shared = sorted(terms[a] & terms[b])
        if len(shared) >= threshold:
            yield {
                "source": a,
                "target": b,
                "weight": len(shared),
                "terms": " | ".join(shared),
            }


def draw(sources, terms, edges, stem, dot_only):
    graph = Graph(
        name="Resources",
        engine="neato",
        graph_attr={
            "overlap": "false",
            "sep": "+18",
            "pack": "40",
            "start": "42",
            "pad": "0.25",
            "outputorder": "edgesfirst",
            "bgcolor": "#FFFFFF",
            "splines": "true",
        },
        node_attr={
            "shape": "box",
            "style": "filled,rounded",
            "fontname": "Arial",
            "fontsize": "11",
            "margin": "0.14,0.09",
            "color": "#235478",
            "fillcolor": "#E6F3FB",
            "fontcolor": "#133A52",
        },
        edge_attr={
            "fontname": "Arial",
            "fontsize": "9",
            "fontcolor": "#234662",
            "color": "#A0B9CF",
        },
    )
    for key in sorted(terms):
        src = sources[key]
        graph.node(
            key,
            key + "  " + src["title"].replace(" · ", "\n"),
            URL=src["url"],
            tooltip=domain(src["url"]),
            fillcolor="#DBF4E8" if src["country"] == "Казахстан" else "#E6F3FB",
        )
    for e in edges:
        w = e["weight"]
        graph.edge(
            e["source"],
            e["target"],
            label=str(w),
            len=str(5 / sqrt(w)),
            penwidth=str(round(sqrt(w) / 1.4, 2)),
            tooltip=e["terms"],
            color="#347865" if w >= 5 else "#A0B9CF",
        )
    (ROOT / (stem + ".dot")).write_text(graph.source, encoding="utf8")
    if not dot_only:
        for fmt in ("svg", "pdf"):
            (ROOT / (stem + "." + fmt)).write_bytes(graph.pipe(format=fmt))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--min-common", type=int, default=2)
    p.add_argument("--dot-only", action="store_true")
    args = p.parse_args()
    if args.min_common < 1:
        p.error("Порог должен быть положительным")
    sources = {r["id"]: r for r in read_csv("sources.csv")}
    terms = defaultdict(set)
    for r in read_csv("terms.csv"):
        terms[r["id"]].add(r["term"])
    for external, suffix in [(False, ""), (True, "_between_sites")]:
        edges = list(connections(sources, terms, args.min_common, external))
        write_csv("edges" + suffix + ".csv", "source target weight terms", edges)
        draw(sources, terms, edges, "graph" + suffix, args.dot_only)
        print(f"graph{suffix} — {len(terms)} узлов, {len(edges)} рёбер")


if __name__ == "__main__":
    main()
