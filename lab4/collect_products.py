"""Дополняем ноутбуки двумя другими разделами того же каталога."""

from files import DATA, from_lab3, save, scrape, unique


def main():
    products = from_lab3("products")
    for category in ("tablets", "phones"):
        products.extend(scrape("ecommerce", "--category", category))
    rows = []
    for item in unique(products):
        row = {k: item[k] for k in ("title", "url", "source", "description", "category")}
        for name, cast in (("rating", int), ("reviews", int), ("price", float)):
            row[name] = cast(item[name]) if item[name] not in ("", None) else None
        row["review_text"] = ""
        rows.append(row)
    save(DATA / "products.json", rows)
    print(f"Товаров Web Scraper — {len(rows)}")


if __name__ == "__main__":
    main()
