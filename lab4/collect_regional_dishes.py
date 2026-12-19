"""Региональный контекст. Поиск для Пермского края выполняется один раз."""

from dishes import CITIES, search, update


if __name__ == "__main__":
    pages = {region: search(region) for region in dict.fromkeys(CITIES.values())}
    update("region", {city: pages[region] for city, region in CITIES.items()})
