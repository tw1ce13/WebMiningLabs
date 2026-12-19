"""Сверка сохранённых результатов всех работ. Достаточно стандартной библиотеки Python."""

import csv
import json
import math
import statistics
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def table(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def graph(stem, nodes, edges):
    root = ET.parse(ROOT / (stem + ".svg"))
    for name, count in (("node", nodes), ("edge", edges)):
        require(
            len(root.findall(f".//*[@class='{name}']")) == count,
            f"{stem}.svg — неверное число {name}",
        )
    require((ROOT / (stem + ".pdf")).read_bytes().startswith(b"%PDF"), f"{stem}.pdf")


def archives():
    data = read("pract1/cdx_cache.json")
    rows = data["records"]
    require(rows and len({r["url"] for r in rows}) == len(rows), "Повторяющиеся URL")
    for row in rows:
        require(
            data["crawl"] in row["filename"]
            and len(row["timestamp"]) == 14
            and int(row["offset"]) >= 0
            and int(row["length"]) > 0
            and row["fragment"].strip(),
            row["url"],
        )
    return f"{len(rows)} архивных страниц"


def resources():
    sources = {
        row["id"]: urlsplit(row["url"]).hostname.removeprefix("www.")
        for row in table("lab1/sources.csv")
    }
    terms = defaultdict(set)
    for row in table("lab1/terms.csv"):
        require(
            int(row["count"]) >= 2 and row["term"] not in terms[row["id"]], str(row)
        )
        terms[row["id"]].add(row["term"])
    failed = {r["id"] for r in table("lab1/errors.csv")}
    require(
        failed.isdisjoint(terms) and failed | terms.keys() == sources.keys(),
        "Не все источники учтены",
    )
    counts = []
    for suffix in ("", "_between_sites"):
        expected = {}
        for a, b in combinations(sorted(terms), 2):
            shared = terms[a] & terms[b]
            if len(shared) >= 2 and (not suffix or sources[a] != sources[b]):
                expected[a, b] = shared
        rows = table("lab1/edges" + suffix + ".csv")
        require(len(rows) == len(expected), "Число связей")
        for row in rows:
            shared = expected.pop((row["source"], row["target"]))
            require(
                shared == set(row["terms"].split(" | "))
                and len(shared) == int(row["weight"]),
                str(row),
            )
        graph("lab1/graph" + suffix, len(terms), len(rows))
        counts.append(len(rows))
    return f"{len(terms)} страниц, {counts[0]} связей, {counts[1]} между доменами"


def mediawiki():
    data = read("lab2/wikimedia.json")
    pages = data["articles"]
    titles = {p["title"] for p in pages}
    links = {
        (p["title"], t)
        for p in pages
        for t in p["links"]
        if t != p["title"] and t in titles
    }
    require(
        len(titles) == len(pages) >= 30 and all(p["text"] for p in pages),
        "Статьи Википедии",
    )
    require(
        data["commons"]
        and data["wiktionary"]
        and all(p["text"] for p in data["wiktionary"]),
        "Содержимое словаря и Commons",
    )
    require(
        {p["wikidata_id"] for p in pages if p["wikidata_id"]}
        == {q["id"] for q in data["wikidata"]},
        "Связи с Викиданными",
    )
    graph("lab2/graph", len(titles), len(links))
    require(
        any(img.with_suffix(".txt").is_file() for img in (ROOT / "lab2").glob("*.jpg")),
        "Фотография и описание",
    )
    return f"{len(titles)} статей, {len(links)} ссылок"


def scraping():
    news = table("lab3/news_clean.csv")
    products = table("lab3/products_clean.csv")
    for rows in (news, products):
        require(
            len(rows) >= 100 and all(r["title"] and r["url"] for r in rows),
            "Обязательные поля",
        )
        require(len(rows) == len({r["url"] for r in rows}), "Повторные адреса")
    prices = [float(p["price"]) for p in products]
    require(all(math.isfinite(x) and x >= 0 for x in prices), "Цены")
    return f"{len(news)} новостей, {len(products)} товаров, медиана {statistics.median(prices):.2f} USD"


def topics():
    for corpus in ("news", "products"):
        urls = {r["url"] for r in read(f"lab4/data/{corpus}.json")}
        require(len(urls) >= 200, corpus)
        require(
            {r["url"] for r in table(f"lab3/{corpus}_clean.csv")} <= urls,
            f"{corpus} — потеряны строки из lab3",
        )
        if corpus == "products":
            require(
                sum(bool(p["review_text"]) for p in read("lab4/data/products.json"))
                >= 200,
                "Мало товаров с отзывами",
            )
        for method in ("lda", "nmf"):
            stem = f"lab4/output/{corpus}_auto_{method}"
            info = read(stem + "_topics.json")
            rows = table(stem + "_documents.csv")
            k = info["k"]
            curve = info["coherence_by_k"]
            require(
                set(map(int, curve)) == set(range(3, 21))
                and curve[str(k)] == info["coherence"] == max(curve.values()),
                stem,
            )
            require(len(rows) == info["documents"] and len(info["topics"]) == k, stem)
            for row in rows:
                weights = [float(row[f"topic_{i + 1}"]) for i in range(k)]
                require(
                    row["url"] in urls
                    and min(weights) >= 0
                    and math.isclose(sum(weights), 1, abs_tol=1e-6),
                    row["url"],
                )
                require(
                    int(row["dominant_topic"]) == weights.index(max(weights)) + 1,
                    row["title"],
                )
    cities = read("lab4/data/city_dishes.json")
    report = read("lab4/output/cities_clusters.json")
    for group in report["methods"].values():
        require(
            set(group["labels"]) == set(cities)
            and len(set(group["labels"].values())) == report["clusters"],
            "Группы городов",
        )
    return f"четыре подбора K, {len(cities)} городов"


def videos():
    stem = "lab5/results/"
    collection = read(stem + "collection.json")
    require(
        not collection.get("errors"),
        f"Ошибки получения видео — {collection.get('errors')}",
    )
    records = collection["videos"]
    ids = {v["id"] for v in records}
    require(len(ids) == len(records) >= 5, "Число видео")
    for part in (
        "topics",
        "decomposition_summary",
        "vision_summary",
        "speech_summary",
        "events_summary",
    ):
        result = read(stem + part + ".json")
        rows = result["videos"]
        require(
            not result.get("errors")
            and len(rows) == len(ids)
            and {r["id"] for r in rows} == ids,
            part,
        )
    summary = {r["id"]: r for r in read(stem + "events_summary.json")["videos"]}
    total = 0
    for v in records:
        item = read(stem + v["id"] + "/events.json")
        events = item["events"]
        total += len(events)
        require(
            item["sha256"] == v["sha256"] and len(events) == summary[v["id"]]["events"],
            v["id"],
        )
        require(
            Counter(e["type"] for e in events) == summary[v["id"]]["counts"], v["id"]
        )
        require(
            all(0 <= e["start"] <= e["end"] <= v["duration"] + 0.001 for e in events),
            v["id"],
        )
    return f"видео — {len(ids)}, событий — {total}"


def recommendations():
    stem = "lab6/results/"
    rows = table(stem + "metrics.csv")
    eda = read(stem + "eda.json")
    recs = read(stem + "recs.json")
    require(
        eda["train_ratings"] + eda["test_ratings"] == eda["ratings"], "Размер выборки"
    )
    for row in rows:
        require(
            all(
                0 <= float(row[col]) <= 1
                for col in ("precision", "recall", "MAP", "NDCG", "coverage", "ILD")
            ),
            str(row),
        )
        require(
            math.isclose(
                float(row["coverage"]),
                int(row["unique_films"]) / eda["train_movies"],
                abs_tol=1e-8,
            ),
            "Охват",
        )
    require(set(recs) == {r["model"] for r in rows}, "Набор моделей")
    for model, users in recs.items():
        for films in users.values():
            require(len({f["movieId"] for f in films}) == len(films), model)
    return f"{len(recs)} моделей, {len(rows)} строк метрик"


if __name__ == "__main__":
    errors = []
    for name, check in zip(
        ("pract1", "lab1", "lab2", "lab3", "lab4", "lab5", "lab6"),
        (archives, resources, mediawiki, scraping, topics, videos, recommendations),
        strict=True,
    ):
        try:
            print(f"{name} ✓  {check()}")
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OSError,
            ET.ParseError,
        ) as exc:
            errors.append(f"{name} — {exc}")
    if errors:
        raise SystemExit("\n".join(errors))
