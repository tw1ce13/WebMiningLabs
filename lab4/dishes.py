"""Общий словарь и извлечение упоминаний из русскоязычных вики-проектов."""

import re
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from files import DATA, load, save

CITIES = {
    "Пермь": "Пермский край",
    "Кунгур": "Пермский край",
    "Москва": "московская кухня",
    "Санкт-Петербург": "петербургская кухня",
    "Казань": "татарская кухня",
    "Уфа": "башкирская кухня",
    "Новосибирск": "Сибирь",
    "Хабаровск": "Дальний Восток России",
    "Петрозаводск": "карельская кухня",
}

# Корни и устойчивые выражения. У всех городов один и тот же набор признаков.
PATTERNS = {
    "посикунчики": r"пос[ие]кунчик\w*",
    "шаньги": r"шан[ье]г\w*|шанежк\w*",
    "пельмени": r"пельмен(?:ь|и|я|ей|ям|ях|ями|ем)",
    "калач": r"калач(?:а|и|ей|ом|ами)?",
    "пирожки": r"пирож(?:ок|к[аи]|ков|ками)",
    "кулебяка": r"кулебяк\w*",
    "расстегай": r"расстега[йяеи]\w*",
    "курник": r"курник(?:а|и|ов|ом)?",
    "пряник": r"пряник(?:а|и|ов|ами)?",
    "сбитень": r"сбит(?:ень|ня|нем)",
    "блины": r"блин(?:ы|ов|ами|чики)",
    "окрошка": r"окрошк[аиуой]+",
    "борщ": r"борщ(?:а|и|ом)?",
    "щи": r"щи|щей|щами",
    "солянка": r"солянк[аиуой]+",
    "бефстроганов": r"бефстроганов\w*|говядин\w* по-строгановски",
    "пышки": r"пышк(?:а|и|у|ами)|пышек",
    "корюшка": r"корюшк[аиуой]+",
    "уха": r"уха|рыбн\w+ ухи",
    "калитки": r"калитк(?:и|ами|ах)|калиток",
    "лохикейтто": r"лохикей?т+о|сливочн\w+ уха",
    "султсины": r"сул[ь]?т[сц]ин\w*",
    "строганина": r"строганин[ауыеой]+",
    "сугудай": r"с[ау]гуд[ао][йяе]",
    "пянсе": r"пян-?се|пигоди",
    "кимчи": r"ким[- ]?чхи|ким[- ]?чи|чимч[аи]",
    "папоротник": r"папоротник(?:а|ом)?",
    "буузы": r"бууз[аы]|буз[аы] с мясом",
    "тала": r"тала из рыб\w*|тала \(блюдо\)",
    "плов": r"плов(?:а|у|ом)?",
    "чак-чак": r"ч[аә]к[ -]?ч[аә]к\w*",
    "эчпочмак": r"[эеө]чп[оаө]чм[ао]к\w*|татарск\w+ треугольник\w*",
    "кыстыбый": r"к[ыи]ст[ыи]б[ыи][йя]\w*",
    "губадия": r"губади[ияю]\w*",
    "элеш": r"[эе]леш\w*",
    "бешбармак": r"б[еиә]шбармак\w*",
    "баурсак": r"бау?рсак\w*|бавырсак\w*",
    "беляш": r"беляш\w*|перемяч\w*",
    "азу": r"азу",
    "кумыс": r"кумыс(?:а|ом)?",
    "казы": r"казы(?:-карта)?",
    "талкыш-калеве": r"талкыш[- ]калеве",
    "лапша": r"лапш[аиуой]+",
    "манты": r"мант(?:ы|ов|ами)",
    "хинкали": r"хинкали",
}
SOURCES = DATA / "dish_pages.json"
RESULT = DATA / "city_dishes.json"
CLIENT = requests.Session()
CLIENT.headers["User-Agent"] = "WebMiningStudy/1.0 (coursework; public MediaWiki API)"
CLIENT.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3, status_forcelist=[429, 500, 502, 503, 504], backoff_factor=1,
)))


def mentions(text):
    normalized = text.lower().replace("ё", "е").replace("‑", "-").replace("–", "-")
    return sorted(name for name, expr in PATTERNS.items() if re.search(rf"\b(?:{expr})\b", normalized))


def article_text(wiki):
    # Сноски, категории, ссылки на источники и навигационные шаблоны искажают частоты.
    wiki = re.split(r"(?im)^==+\s*(?:Примечания|Литература|Ссылки|См\. также)\s*==+", wiki)[0]
    wiki = re.sub(r"(?si)<!--.*?-->|<ref\b[^>/]*/>|<ref\b.*?</ref>", " ", wiki)
    wiki = re.sub(r"(?i)\[\[(?:Файл|File|Категория):[^\n]*", " ", wiki)
    return re.sub(r"(?i)\{\{(?:Навигация|кухня|блюда)[^}]*}}", " ", wiki)


def fetch(project, *, location=None, **query):
    time.sleep(.8)
    host = f"https://ru.{project}.org"
    response = CLIENT.get(f"{host}/w/api.php", timeout=35, params={
        "format": "json", "formatversion": 2, "action": "query",
        "prop": "revisions", "rvslots": "main", "rvprop": "ids|content",
        "redirects": 1, **query,
    })
    response.raise_for_status()
    result = response.json()
    if "error" in result:
        raise RuntimeError(result["error"])
    for page in result.get("query", {}).get("pages", []):
        if not page.get("revisions"):
            continue
        revision = page["revisions"][0]
        title = page["title"]
        body = article_text(revision["slots"]["main"]["content"])
        if location and not re.search(location, f"{title} {body}", flags=re.I):
            continue
        if project == "wikivoyage":
            sections = re.split(r"(?m)^==\s*([^=\n]+)\s*==\s*$", body)
            body = " ".join(text for heading, text in zip(sections[1::2], sections[2::2])
                            if re.search("еда|кухня|покупки|поесть|сувенир", heading, re.I))
        yield {
            "title": title, "url": f"{host}/w/index.php?oldid={revision['revid']}",
            "page_id": f"{project}/{page['pageid']}", "matches": mentions(f"{title}\n{body}"),
        }


# Склонения названий мест и прилагательные в основном тексте статьи.
LOCATIONS = {
    "Пермь": r"\bперм", "Кунгур": r"\bкунгур", "Москва": r"\bмоскв|\bмосков",
    "Санкт-Петербург": r"петербург", "Казань": r"\bказан(?:ь|и|ск)",
    "Уфа": r"\bуф(?:а|е|ы|имск)|\bбашкир", "Новосибирск": r"новосибир",
    "Хабаровск": r"хабаров", "Петрозаводск": r"петрозаводск",
    "Пермский край": r"\bперм|прикам", "московская кухня": r"\bмоскв|\bмосков",
    "петербургская кухня": r"петербург", "татарская кухня": r"\bтатар",
    "башкирская кухня": r"башкир|башкорто", "Сибирь": r"\bсибир",
    "Дальний Восток России": r"дальн[еуиы]\w* восток|дальневосточ|хабаров|приморь",
    "карельская кухня": r"карел",
}


def search(place):
    """Включаем статьи о блюдах и об искомой кухне с упоминанием места в тексте."""
    phrase = f"{place} кухня блюдо" if place in CITIES else f"{place} блюдо"
    result = []
    for record in fetch("wikipedia", location=LOCATIONS[place],
                        generator="search", gsrsearch=phrase, gsrlimit=15):
        title = record["title"].lower()
        if "(значения)" in title:
            continue
        if mentions(title) or title == place.lower():
            result.append(record)
    print(f"{phrase} — {', '.join(r['title'] for r in result)}", flush=True)
    return result


def aggregate(records):
    cities = {}
    for city in CITIES:
        pages = {r["page_id"]: r for r in records[city]}
        if not pages:
            continue
        cities[city] = {
            "page_count": len(pages),
            "pages": [r["title"] for r in pages.values()],
            "dishes": {
                dish: sum(dish in r["matches"] for r in pages.values()) / len(pages)
                for dish in PATTERNS
            },
        }
    return cities


def update(stage, by_city):
    records = load(SOURCES) if SOURCES.exists() else {city: [] for city in CITIES}
    for city, articles in by_city.items():
        others = [page for page in records[city] if page["stage"] != stage]
        records[city] = others + [{"stage": stage, **article} for article in articles]
    save(SOURCES, records)
    save(RESULT, aggregate(records))
