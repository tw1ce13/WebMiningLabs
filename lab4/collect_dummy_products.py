"""Из учебного API берём описания и текст отзывов без имён и адресов."""

import requests

from files import DATA, load, save, unique

URL = "https://dummyjson.com/products"


def main():
    path = DATA / "products.json"
    rows = [p for p in load(path) if p["source"] != "dummyjson.com"]
    response = requests.get(URL, params={"limit": 0}, timeout=30)
    response.raise_for_status()
    for item in response.json()["products"]:
        reviews = item.get("reviews", [])
        rows.append({
            "url": f"{URL}/{item['id']}", "title": item["title"],
            "source": "dummyjson.com", "category": item["category"],
            "description": item["description"], "rating": item["rating"],
            "price": item["price"], "reviews": len(reviews),
            "review_text": " ".join(review["comment"].strip() for review in reviews),
        })
    rows = list(unique(rows))
    save(path, rows)
    print(f"Товаров — {len(rows)}, с текстом отзывов — {sum(bool(r['review_text']) for r in rows)}")


if __name__ == "__main__":
    main()
