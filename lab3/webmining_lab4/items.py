"""Схема экспорта для каждого источника."""

from dataclasses import dataclass


@dataclass
class News:
    title: str
    url: str
    source: str
    published: str = ""
    summary: str = ""
    tags: str = ""
    normalized_title: str = ""
    normalized_description: str = ""


@dataclass
class Product:
    title: str
    url: str
    source: str
    category: str
    description: str = ""
    price: float | None = None
    rating: int | None = None
    reviews: int | None = None
    normalized_title: str = ""
    normalized_description: str = ""
