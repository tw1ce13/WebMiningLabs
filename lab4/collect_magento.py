"""Учебные отзывы об отдельных моделях сумок из Magento 2 Sample Data."""

import csv
from collections import defaultdict
from io import StringIO
from statistics import mean

import requests
from bs4 import BeautifulSoup

from files import DATA, load, save, unique

REVISION = "f9cc8c04ba59329d3cbcf96bb3982fe2214b8dec"
REPO = "magento/magento2-sample-data"
BAGS = "app/code/Magento/CatalogSampleData/fixtures/SimpleProduct/products_gear_bags.csv"
REVIEWS = "app/code/Magento/ReviewSampleData/fixtures/products_reviews.csv"
SOURCE = "Magento 2 Sample Data"


def read_table(path):
    response = requests.get(f"https://raw.githubusercontent.com/{REPO}/{REVISION}/{path}", timeout=35)
    response.raise_for_status()
    stream = StringIO(response.content.decode("utf-8-sig"))
    reader = csv.DictReader(stream)
    first = 2
    for row in reader:
        yield first, row
        first = reader.line_num + 1


def plain(text):
    return " ".join(BeautifulSoup(text, "html.parser").get_text(" ").split())


def build_rows():
    reviews = defaultdict(list)
    for _, row in read_table(REVIEWS):
        if row["review"].strip():
            reviews[row["sku"]].append((int(row["rating_value"]), plain(row["review"])))
    for i, item in read_table(BAGS):
        matches = reviews[item["sku"]]
        if matches:
            yield {
                "url": f"https://github.com/{REPO}/blob/{REVISION}/{BAGS}?plain=1#L{i}",
                "title": item["name"], "source": SOURCE, "category": "bags",
                "description": plain(item["description"]), "price": float(item["price"]),
                "rating": round(mean(stars for stars, _ in matches), 2),
                "reviews": len(matches), "review_text": " ".join(text for _, text in matches),
                "sku": item["sku"],
            }


if __name__ == "__main__":
    path = DATA / "products.json"
    rows = [p for p in load(path) if p["source"] != SOURCE]
    products = list(unique([*rows, *build_rows()]))
    save(path, products)
    print(f"Товаров — {len(products)}, с текстами отзывов — {sum(bool(r['review_text']) for r in products)}")
