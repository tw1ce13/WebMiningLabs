"""Собрать связанные материалы четырёх проектов Wikimedia по одной теме."""

import argparse
import html
import json
import time
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
RU = "ru.wikipedia.org"
EN = "en.wikipedia.org"
COMMONS = "commons.wikimedia.org"
DICTIONARY = "ru.wiktionary.org"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = (
    "WebMiningLabs/1.0 (https://github.com/tw1ce13/WebMiningLabs)"
)
SESSION.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504)
        )
    ),
)


def api(host, action="query", **params):
    time.sleep(0.35)
    r = SESSION.get(
        f"https://{host}/w/api.php",
        params={"action": action, "format": "json", "formatversion": 2, **params},
        timeout=(8, 45),
    )
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise ValueError(data["error"])
    return data


def search(host, query, count, namespace=0):
    response = api(
        host,
        list="search",
        srsearch=query,
        srnamespace=namespace,
        srlimit=count,
        srprop="",
    )
    return [t["title"] for t in response["query"]["search"]]


def linked_pages(host, titles):
    # Поисковая выдача и ссылки на отдельных страницах имеют независимые лимиты.
    pages = {}
    cursor = {}
    while True:
        data = api(
            host,
            titles="|".join(titles),
            prop="links|images|pageprops|info|langlinks",
            pllimit="max",
            plnamespace=0,
            imlimit="max",
            lllang="en",
            lllimit="max",
            ppprop="wikibase_item",
            inprop="url",
            **cursor,
        )
        for p in data["query"]["pages"]:
            if "missing" in p:
                continue
            if p["title"] not in pages:
                pages[p["title"]] = {
                    "title": p["title"],
                    "url": p["fullurl"],
                    "revision": p["lastrevid"],
                    "wikidata_id": None,
                    "links": set(),
                    "images": set(),
                    "en": None,
                }
            item = pages[p["title"]]
            item["wikidata_id"] = (
                p.get("pageprops", {}).get("wikibase_item") or item["wikidata_id"]
            )
            for key in ("links", "images"):
                item[key].update(link["title"] for link in p.get(key, []))
            if p.get("langlinks"):
                item["en"] = p["langlinks"][0]["title"]
        cursor = data.get("continue")
        if not cursor:
            break
    for page in pages.values():
        for key in ("links", "images"):
            page[key] = sorted(page[key])
    return pages


def leads(host, titles):
    data = api(
        host,
        prop="extracts",
        titles="|".join(titles),
        exintro=1,
        explaintext=1,
        exlimit="max",
        exchars=650,
    )
    return {p["title"]: p.get("extract", "").strip() for p in data["query"]["pages"]}


def articles(query, count):
    titles = search(RU, query, count)
    result = []
    for start in range(0, len(titles), 10):
        group = titles[start : start + 10]
        details = linked_pages(RU, group)
        # Полный текст каждой статьи, без викитекста и служебной разметки.
        texts = {}
        for name in details:
            result_page = api(RU, prop="extracts", titles=name, explaintext=1)["query"][
                "pages"
            ][0]
            texts[name] = result_page.get("extract", "").strip()
            if not texts[name]:
                raise ValueError(f"Нет текста статьи {name}")
        for title in group:
            if title in details:
                result.append(dict(details[title], text=texts.get(title, "")))
        print("Статей обработано", len(result), flush=True)
    return result


def entities(items):
    ids = list(dict.fromkeys(p["wikidata_id"] for p in items if p["wikidata_id"]))
    if not ids:
        return []
    data = api(
        "www.wikidata.org",
        action="wbgetentities",
        ids="|".join(ids),
        languages="ru|en",
        props="labels|descriptions|claims",
    )["entities"]

    def value(field):
        return (field.get("ru") or field.get("en") or {}).get("value", "")

    return [
        dict(
            id=k,
            url=f"https://www.wikidata.org/wiki/{k}",
            label=value(v.get("labels", {})),
            description=value(v.get("descriptions", {})),
            properties=sorted(v.get("claims", {})),
        )
        for k, v in data.items()
    ]


def dictionary(query):
    titles = search(DICTIONARY, query, 5)
    if not titles:
        return []
    items = []
    for title in titles:
        # У Викисловаря определение часто находится после нескольких заголовков.
        data = api(
            DICTIONARY, action="parse", page=title, prop="text|revid", redirects=1
        )["parse"]
        soup = BeautifulSoup(data["text"], "html.parser")
        for node in soup.select(
            "sup, .mw-editsection, style, script, .example, .mw-collapsible"
        ):
            node.decompose()
        meanings = []
        for heading in soup.select("h2, h3, h4, h5"):
            if not heading.get_text(strip=True).startswith("Значение"):
                continue
            block = heading.find_next(["ol", "h2", "h3", "h4", "h5"])
            if block and block.name == "ol":
                meanings.extend(
                    node.get_text(" ", strip=True).partition("◆")[0].strip()
                    for node in block.select(":scope > li")
                )
        if not meanings:
            meanings = [
                node.get_text(" ", strip=True) for node in soup.select("ol > li")
            ]
        text = "\n".join(dict.fromkeys(filter(None, meanings))) or soup.get_text(
            " ", strip=True
        )
        text = text.replace(" ,", ",").replace(" .", ".")
        if text:
            items.append(
                dict(
                    title=title,
                    url="https://ru.wiktionary.org/wiki/"
                    + quote(title.replace(" ", "_")),
                    revision=data["revid"],
                    text=text[:1300],
                )
            )
    return items


def plain(markup):
    if "<" not in markup:
        return html.unescape(markup).strip()
    return BeautifulSoup(markup, "html.parser").get_text(" ", strip=True)


def files(titles, width=500):
    if not titles:
        return []
    data = api(
        COMMONS,
        prop="imageinfo",
        titles="|".join(titles),
        iiprop="url|mime|extmetadata",
        iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl|ImageDescription",
        iiurlwidth=width,
    )
    images = []
    for p in data["query"]["pages"]:
        if not p.get("imageinfo"):
            continue
        info = p["imageinfo"][0]
        meta = info.get("extmetadata", {})

        def get(name):
            return plain(meta.get(name, {}).get("value", ""))

        images.append(
            dict(
                title=p["title"],
                url=info["descriptionurl"],
                image_url=info.get("thumburl", info["url"]),
                original=info["url"],
                author=get("Artist"),
                license=get("LicenseShortName"),
                license_url=get("LicenseUrl"),
                description=get("ImageDescription")[:550],
            )
        )
    return images


def commons_images(items):
    # Первые фотографии из каждой статьи дают разнообразнее набор, чем все файлы из первой.
    candidates = []
    for p in items:
        for title in p["images"]:
            name = title.partition(":")[2]
            if (
                name.lower().endswith((".jpg", ".jpeg", ".png"))
                and "File:" + name not in candidates
            ):
                candidates.append("File:" + name)
                break
    return files(candidates[:25])[:10]


def translate(items, limit):
    selected = [p["en"] for p in items if p.get("en")][:limit]
    if not selected:
        return []
    output = []
    for title, lead in leads(EN, selected).items():
        if not lead:
            continue
        snippet = lead.encode()[:480].decode(errors="ignore")
        stop = snippet.rfind(". ")
        if stop > 40:
            snippet = snippet[: stop + 1]
        response = SESSION.get(
            "https://api.mymemory.translated.net/get",
            params={"q": snippet, "langpair": "en|ru"},
            timeout=25,
        )
        response.raise_for_status()
        data = response.json()
        if str(data["responseStatus"]) != "200":
            raise ValueError(data.get("responseDetails"))
        output.append(
            dict(
                title=title,
                text=snippet,
                translation_ru=html.unescape(data["responseData"]["translatedText"]),
                url="https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_")),
            )
        )
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="металлургия")
    parser.add_argument(
        "--limit", type=int, default=35, choices=range(1, 51), metavar="1..50"
    )
    parser.add_argument(
        "--translate",
        type=int,
        default=0,
        choices=range(0, 11),
        metavar="0..10",
        help="Число английских аннотаций для MyMemory",
    )
    args = parser.parse_args()
    items = articles(args.query, args.limit)
    if not items:
        parser.error("Статей не найдено")
    data = {
        "query": args.query,
        "articles": items,
        "wikidata": entities(items),
        "wiktionary": dictionary(args.query),
        "commons": commons_images(items),
        "translations": translate(items, args.translate),
    }
    for key, value in data.items():
        if isinstance(value, list):
            print(key, len(value))
    (ROOT / "wikimedia.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
