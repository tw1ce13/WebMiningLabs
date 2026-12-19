"""Поиск в URL и тексте страниц Common Crawl."""

import argparse
import json
import sys
from collections import Counter
from urllib.parse import unquote, urlsplit

import requests
from archive import ROOT, api, direct, in_domain, page
from tabulate import tabulate


def matches(text, words):
    folded = text.casefold()
    return all(word.casefold() in folded for word in words)


def search(rows, args):
    count = 0
    for row in rows:
        url = row["url"]
        if args.domain and not in_domain(url, args.domain):
            continue
        if not matches(unquote(url), args.keywords):
            continue
        title = row.get("title", "")
        text = row.get("fragment", "")
        if (args.text or args.show_text) and args.source != "sample":
            try:
                title, text = page(row)
            except (ValueError, OSError, requests.RequestException) as error:
                print(f"{url} — {error}", file=sys.stderr)
                if args.text:
                    continue
                text = "Архив недоступен"
        if not matches(text, args.text):
            continue
        start = (
            max(0, text.casefold().find(args.text[0].casefold()) - 60)
            if args.text
            else 0
        )
        timestamp = row["timestamp"]
        date = f"{timestamp[:4]}-{timestamp[4:6]}-{timestamp[6:8]}"
        item = [url, date, title or "—"]
        if args.show_text or args.text:
            item.append(text[start : start + 200])
        yield item
        count += 1
        if count >= args.limit:
            break


def index_rows(source, domain, limit):
    if source == "direct":
        return direct(domain, limit)
    try:
        return api(domain, limit)
    except requests.RequestException as exc:
        temporary = exc.response is None or exc.response.status_code in (
            500,
            502,
            503,
            504,
        )
        if source != "auto" or not temporary:
            raise
        print(
            "CDX API временно недоступен. Читаю файлы индекса Common Crawl.",
            file=sys.stderr,
        )
        return direct(domain, limit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keywords", nargs="*", help="Слова в адресе")
    parser.add_argument(
        "--source", choices=["auto", "api", "direct", "sample"], default="auto"
    )
    parser.add_argument("--domain", help="Домен вместе с поддоменами")
    parser.add_argument(
        "--text", nargs="+", default=[], help="Все слова должны встретиться в тексте"
    )
    parser.add_argument("--stats", action="store_true")
    parser.add_argument("--show-text", action="store_true")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--scan-limit", type=int, default=50)
    args = parser.parse_args()
    if args.limit < 1 or args.scan_limit < 1:
        parser.error("Ограничения должны быть положительными")
    if args.domain:
        args.domain = (
            args.domain.lower().strip(".").removeprefix("www.").encode("idna").decode()
        )
    if args.source == "sample":
        rows = json.loads((ROOT / "cdx_cache.json").read_text(encoding="utf8"))[
            "records"
        ][: args.scan_limit]
    else:
        if not args.domain:
            parser.error("Для сетевого поиска нужен --domain")
        try:
            rows = index_rows(args.source, args.domain, args.scan_limit)
        except (requests.RequestException, ValueError, OSError) as exc:
            parser.exit(
                1,
                f"Ошибка чтения индекса — {exc}\nДоступны --source direct и --source sample\n",
            )
    results = list(search(rows, args))
    if not results:
        print("Совпадений в просмотренной выборке нет.")
        return
    headers = ["URL", "Архивация", "Заголовок"]
    if args.text or args.show_text:
        headers.append("Фрагмент")
    print(
        tabulate(
            results,
            headers,
            tablefmt="grid",
            maxcolwidths=[42, 10, 32, 50][: len(headers)],
        )
    )
    if args.stats:
        for key, label in [
            (lambda row: urlsplit(row[0]).hostname, "Домен"),
            (lambda row: row[1][:7], "Месяц"),
        ]:
            frequencies = Counter(map(key, results))
            print(
                tabulate(
                    sorted(frequencies.items()), [label, "Страниц"], tablefmt="grid"
                )
            )


if __name__ == "__main__":
    main()
