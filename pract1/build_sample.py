"""Подготовить небольшую воспроизводимую выборку адресов и фрагментов."""

import json

import requests
from archive import CRAWL, ROOT, direct, page


def main():
    rows = []
    for domain in ("pstu.ru", "itas.pstu.ru", "msu.ru", "mipt.ru"):
        records = direct(domain, 900)
        print(domain, len(records), flush=True)
        # Сначала страницы верхнего уровня и «Об университете».
        records = [
            r for r in records if int(r["length"]) >= 4800 and "?" not in r["url"]
        ]
        records.sort(key=lambda r: (not r["url"].endswith("/about/"), len(r["url"])))
        done = 0
        for item in records[:18]:
            if any(r["url"] == item["url"] for r in rows):
                continue
            try:
                title, text = page(item)
            except (requests.RequestException, ValueError, OSError) as exc:
                print(exc, flush=True)
                continue
            if (
                len(text) < 150
                or not title
                or any(row["title"] == title for row in rows)
            ):
                continue
            row = {
                k: item[k] for k in ["url", "timestamp", "filename", "offset", "length"]
            }
            rows.append(dict(row, title=title, fragment=text[:350]))
            done += 1
            print(title[:70], item["url"], flush=True)
            if done >= 3:
                break
    if rows:
        (ROOT / "cdx_cache.json").write_text(
            json.dumps({"crawl": CRAWL, "records": rows}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf8",
        )


if __name__ == "__main__":
    main()
