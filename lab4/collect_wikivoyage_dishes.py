"""Загрузка путеводителей одним запросом к Викигиду."""

from dishes import CITIES, fetch, update


if __name__ == "__main__":
    pages = list(fetch("wikivoyage", titles="|".join(CITIES)))
    update("guide", {city: [page for page in pages if page["title"] == city] for city in CITIES})
    print(f"Путеводителей — {len(pages)}")
