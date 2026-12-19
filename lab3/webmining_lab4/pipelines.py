"""Каждый этап работает и с dataclass, и с обычным словарём."""

import re
from html import unescape
from urllib.parse import urldefrag, urlsplit

from bs4 import BeautifulSoup
from ftfy import fix_text
from itemadapter import ItemAdapter
from rapidfuzz.fuzz import ratio
from scrapy.exceptions import DropItem


def clean(value):
    text = fix_text(str(value or ""))
    if re.search(r"</?[a-zA-Z][^>]*>", text):
        text = BeautifulSoup(text, "html.parser").get_text(" ")
    return " ".join(unescape(text).split())


def number(value, cast):
    if value is None:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    if not match:
        return None
    n = float(match[0])
    if n < 0 or (cast is int and not n.is_integer()):
        return None
    return cast(n)


class CleaningPipeline:
    def process_item(self, item):
        fields = ItemAdapter(item)
        for key in ("title", "summary", "description", "tags", "published", "category"):
            if key in fields:
                fields[key] = clean(fields[key])
        fields["url"] = urldefrag((fields.get("url") or "").strip()).url
        fields["normalized_title"] = fields.get("title", "").casefold()
        fields["normalized_description"] = fields.get("summary", fields.get("description", "")).casefold()
        for key, cast in (("price", float), ("reviews", int), ("rating", int)):
            if key in fields:
                fields[key] = number(fields[key], cast)
        return item


class ValidationPipeline:
    def process_item(self, item):
        fields = ItemAdapter(item)
        url = urlsplit(fields.get("url") or "")
        if not fields.get("title") or url.scheme not in {"http", "https"} or not url.hostname:
            raise DropItem("Нет названия или корректной ссылки")
        return item


class DuplicationPipeline:
    def __init__(self):
        self.urls = set()

    def process_item(self, item):
        url = ItemAdapter(item)["url"]
        if url in self.urls:
            raise DropItem(f"Повтор URL {url}")
        self.urls.add(url)
        return item


class FuzzyDuplicationPipeline:
    def __init__(self):
        self.rows = []

    def process_item(self, item):
        fields = ItemAdapter(item)
        title = fields["normalized_title"]
        text = fields["normalized_description"]
        # У ноутбуков даже одна цифра в модели или объёме памяти бывает существенна.
        specs = re.findall(r"\d+", f"{title} {text}") if "price" in fields else []
        if text:
            for name, body, digits in self.rows:
                if specs != digits or ratio(title, name, score_cutoff=96) == 0:
                    continue
                if ratio(text, body, score_cutoff=97):
                    raise DropItem(f"Близкие тексты {name!r} и {title!r}")
            self.rows.append((title, text, specs))
        return item
