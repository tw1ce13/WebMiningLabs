"""Загрузка страниц и извлечение повторяющихся русских терминов."""

import argparse
import csv
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from time import sleep
from urllib.parse import urlsplit

import pymorphy3
import requests
from bs4 import BeautifulSoup
from rutermextract import TermExtractor
from rutermextract.parser import ParsedWord
from rutermextract.normalizer import Normalizer

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
STOP = {
    "год",
    "компания",
    "группа",
    "сайт",
    "россия",
    "страна",
    "информация",
    "клиент",
    "контакт",
    "человек",
    "время",
    "часть",
    "проект",
    "сфера",
    "направление",
    "мир",
    "рынок",
    "система",
    "развитие",
    "работа",
    "начало",
    "область",
    "деятельность",
    "управление",
    "история",
    "база",
    "качество",
    "результат",
    "возможность",
    "число",
    "предприятие",
    "центр",
    "использование",
    "основа",
    "место",
    "тыс",
    "млн",
    "млрд",
    "руб",
    "день",
    "продукция",
    "сотрудники",
    "партнеры",
    "вызовы",
    "клиенты",
    "прогресс",
    "видение",
    "успех",
    "будущее",
    "приоритеты",
    "эксперт",
    "кнопка",
    "сообщение",
    "страница",
    "согласие",
    "обработка",
    "территория",
    "страны",
    "годы",
    "условиях",
    "рамки",
    "апрель",
    "ноябрь",
    "декабрь",
    "октябрь",
    "март",
    "сентябрь",
    "июнь",
    "июль",
    "январь",
    "май",
    "август",
    "февраль",
    "сотрудник",
    "данные",
    "услуга",
    "решение",
    "задача",
    "пресс-служба",
}
STOP.update(
    {
        "персональные данные",
        "устойчивое развитие",
        "корпоративное управление",
        "охрана труда",
        "обратная связь",
        "персональные данные пользователя",
    }
)


def domain(url):
    return urlsplit(url).hostname.lower().removeprefix("www.")


def read_csv(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(name, fields, rows):
    with (ROOT / name).open("w", encoding="utf-8", newline="") as f:
        table = csv.DictWriter(f, fieldnames=fields.split(), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def extract_text(html):
    soup = BeautifulSoup(html, "lxml")
    # На части сайтов незакрытый header содержит и основной текст.
    for element in soup.select(
        "header:has(.inner), header:has(main), header:has(article)"
    ):
        element.unwrap()
    for element in soup.select(
        "header, footer, nav, script, style, form, aside, noscript, .menu, .cookie, .cookie__popup-modal, .bottom__cookie-block, .white-popup-block, .cookies"
    ):
        element.decompose()
    body = (
        soup.find("main")
        or soup.select_one(
            "body > .inner, div.inner.about, div.inner:has(.product__cards)"
        )
        or soup.body
        or soup
    )
    blocks = (
        re.sub(r"\s+", " ", node.get_text(" ", strip=True))
        for node in body.select(
            "p, li, h1, h2, h3, h4, blockquote, td, div.invest-card__text"
        )
        if not node.select_one("p, li, td")
    )
    return "\n".join(dict.fromkeys(line for line in blocks if len(line) >= 24))


def download_group(group, refresh):
    results = []
    with requests.Session() as session:
        session.headers["User-Agent"] = (
            "WebMiningLabs/1.0 (https://github.com/tw1ce13/WebMiningLabs)"
        )
        for item in group:
            path = CACHE / (item["id"] + ".html")
            try:
                if refresh or not path.exists():
                    response = session.get(item["url"], timeout=(6, 16))
                    response.raise_for_status()
                    path.write_bytes(response.content)
                    sleep(0.8)
                text = extract_text(path.read_bytes())
                results.append((item, text, ""))
            except requests.RequestException as exc:
                reason = (
                    f"HTTP {exc.response.status_code}"
                    if exc.response is not None
                    else type(exc).__name__
                )
                results.append((item, "", reason))
    return results


def extractor():
    # В Python 3.12 используем поддерживаемый морфологический разборщик.
    morph = pymorphy3.MorphAnalyzer()

    @lru_cache(maxsize=50000)
    def parse(word):
        return ParsedWord(morph.parse(word))

    fallback = Normalizer()

    def normalize(chunk):
        # У «стальной» несколько разборов. Согласуем прилагательное с главным словом.
        for i, token in enumerate(chunk):
            if not token.is_noun():
                continue
            noun = token.parsed
            gender = noun.tag.gender
            if not gender or not all(
                w.is_adjective() or w.is_participle() for w in chunk[:i]
            ):
                break
            forms = [w.parsed.inflect({"sing", "nomn", gender}) for w in chunk[:i]]
            if all(forms):
                return " ".join(
                    [w.word for w in forms]
                    + [noun.normal_form]
                    + [w.get_word() for w in chunk[i + 1 :]]
                )
            break
        return fallback(chunk)

    return TermExtractor(parser=parse, normalizer=normalize)


def keywords(text, engine):
    terms = {}
    for term in engine(text.casefold().replace("ё", "е"), nested=True):
        word = term.normalized.replace("ё", "е")
        if (
            term.count >= 2
            and word not in STOP
            and len(word) >= 4
            and re.fullmatch(r"[а-я][а-я -]+", word)
        ):
            terms[word] = term.count
    return sorted(terms.items(), key=lambda pair: (-pair[1], pair[0]))[:40]


def collect(refresh=False):
    sources = read_csv("sources.csv")
    if len({r["id"] for r in sources}) != len(sources):
        raise ValueError("Повторяющиеся идентификаторы ресурсов")

    def key(item):
        return domain(item["url"])

    groups = [list(g) for _, g in groupby(sorted(sources, key=key), key)]
    CACHE.mkdir(exist_ok=True)
    engine = extractor()
    rows, errors = [], []
    seen = set()
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [pool.submit(download_group, g, refresh) for g in groups]
        for job in jobs:
            for item, text, reason in job.result():
                if not reason and (len(text) < 200 or text in seen):
                    reason = "Мало текста" if len(text) < 200 else "Копия страницы"
                terms = [] if reason else keywords(text, engine)
                if len(terms) < 2:
                    errors.append(
                        {
                            "id": item["id"],
                            "url": item["url"],
                            "reason": reason or "Мало терминов",
                        }
                    )
                else:
                    seen.add(text)
                    rows.extend(
                        {"id": item["id"], "term": t, "count": n} for t, n in terms
                    )
                print(item["id"], len(text), len(terms), reason, flush=True)
    if not rows:
        raise RuntimeError("Нет данных, предыдущие таблицы сохранены")
    write_csv("terms.csv", "id term count", rows)
    write_csv("errors.csv", "id url reason", errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh", action="store_true", help="Загрузить страницы заново"
    )
    collect(parser.parse_args().refresh)
