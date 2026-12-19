"""Поиск по названиям городов в русской Википедии."""

from dishes import CITIES, search, update


if __name__ == "__main__":
    update("city", {city: search(city) for city in CITIES})
