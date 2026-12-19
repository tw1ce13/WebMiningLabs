"""Доступ к CDX и выборочная загрузка записей WARC."""

import gzip
import json
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from warcio.archiveiterator import ArchiveIterator
from warcio.exceptions import ArchiveLoadFailed

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
HOST = "https://data.commoncrawl.org/"
CRAWL = "CC-MAIN-2025-30"
SESSION = requests.Session()
SESSION.headers.update(
    {"User-Agent": "WebMiningLabs/1.0 (https://github.com/tw1ce13/WebMiningLabs)"}
)


def in_domain(url, domain):
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return host == domain or host.endswith("." + domain)


def download_part(path, offset, size):
    if not (0 < size <= 16_000_000 and offset >= 0):
        raise ValueError("Некорректный размер фрагмента")
    span = f"{offset}-{offset + size - 1}"
    with SESSION.get(
        HOST + path, headers={"Range": "bytes=" + span}, stream=True, timeout=25
    ) as response:
        response.raise_for_status()
        if response.status_code != 206 or not response.headers.get(
            "Content-Range", ""
        ).startswith(f"bytes {span}/"):
            raise ValueError("Сервер не подтвердил запрошенный диапазон")
        data = response.raw.read(size)
        if len(data) != size:
            raise ValueError("Неполный ответ")
        return data


def api(domain, limit):
    params = {
        "url": domain,
        "matchType": "domain",
        "output": "json",
        "limit": limit,
        "filter": ["status:200", "mime:text/html"],
        "collapse": "urlkey",
    }
    response = SESSION.get(
        f"https://index.commoncrawl.org/{CRAWL}-index", params=params, timeout=20
    )
    response.raise_for_status()
    return [json.loads(row) for row in response.text.splitlines() if row.strip()]


def index_blocks(catalog, domain):
    # В CDX названия доменов расположены в обратном порядке (SURT).
    prefix = ",".join(reversed(domain.split("."))).encode("ascii")
    start, stop = prefix + b")", prefix + b"-"
    previous = None
    with catalog.open("rb") as stream:
        for line in stream:
            key = line.partition(b" ")[0]
            if key > start and previous:
                yield previous
            if key >= stop:
                break
            previous = line
        else:
            if previous:
                yield previous


def direct(domain, limit):
    base = f"cc-index/collections/{CRAWL}/indexes/"
    CACHE.mkdir(exist_ok=True)
    catalog = CACHE / (CRAWL + ".idx")
    if not catalog.exists():
        temp = catalog.with_suffix(".part")
        with (
            SESSION.get(HOST + base + "cluster.idx", stream=True, timeout=90) as r,
            temp.open("wb") as out,
        ):
            r.raise_for_status()
            for chunk in r.iter_content(1024 * 1024):
                out.write(chunk)
        temp.replace(catalog)
    found = {}
    for line in index_blocks(catalog, domain):
        _, name, offset, size, *_ = line.decode().split("\t")
        part = download_part(base + name, int(offset), int(size))
        for row in gzip.decompress(part).splitlines():
            key, stamp, raw = row.split(b" ", 2)
            data = json.loads(raw)
            url = data["url"]
            if (
                data.get("status") == "200"
                and data.get("mime") == "text/html"
                and in_domain(url, domain)
            ):
                found.setdefault(key, dict(data, timestamp=stamp.decode()))
                if len(found) >= limit:
                    return list(found.values())
    return list(found.values())


def page(record):
    data = download_part(
        record["filename"], int(record["offset"]), int(record["length"])
    )
    try:
        return parse_warc(data, record["url"])
    except (ArchiveLoadFailed, EOFError) as exc:
        raise ValueError("Повреждённая запись WARC") from exc


def parse_warc(data, url):
    for entry in ArchiveIterator(BytesIO(data)):
        if entry.rec_type != "response" or entry.http_headers is None:
            continue
        if entry.rec_headers.get_header("WARC-Target-URI") != url:
            raise ValueError("Адрес записи WARC не совпал с CDX")
        charset = (
            entry.http_headers.get_header("Content-Type", "")
            .lower()
            .partition("charset=")[2]
            .split(";")[0]
            .strip(' "')
        )
        soup = BeautifulSoup(
            entry.content_stream().read(4_000_000),
            "html.parser",
            from_encoding=charset or None,
        )
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        for node in soup.select("script, style, noscript, svg, template"):
            node.decompose()
        content = (
            soup.find("main")
            or soup.select_one("article, #content, .page-content, .content")
            or soup.body
            or soup
        )
        return " ".join(title.split()), " ".join(
            " ".join(content.stripped_strings).split()
        )
    raise ValueError("В архиве нет HTTP-ответа")
