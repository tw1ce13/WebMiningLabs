"""Общий CLI. При сетевой ошибке прежний экспорт останется на диске."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from scrapy.crawler import CrawlerProcess
from scrapy.settings import Settings

from webmining_lab4 import settings
from webmining_lab4.spiders.ecommerce import CATEGORIES, EcommerceSpider
from webmining_lab4.spiders.news import NewsSpider

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Выгрузка новостей вузов и товаров Web Scraper")
    parser.add_argument("--spider", choices=("news", "ecommerce"), required=True)
    parser.add_argument("--source", choices=("sfu", "pstu"), default="sfu")
    parser.add_argument("--keywords", default="", help="Слова через запятую, достаточно любого")
    parser.add_argument("--category", choices=CATEGORIES, default="laptops")
    parser.add_argument("--start-page", type=int, default=1, help="Первая страница новостей")
    parser.add_argument("--max-pages", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    target = BASE / args.output
    extension = target.suffix.lower().lstrip(".")
    if extension not in ("json", "csv"):
        parser.error("Укажите файл .csv или .json")
    if args.start_page < 1 or (args.max_pages is not None and args.max_pages < 1):
        parser.error("Номера страниц и их количество должны быть положительными")

    target.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=target.parent) as stage:
        temp = Path(stage) / target.name
        config = Settings()
        config.setmodule(settings)
        config.set("FEEDS", {temp: {"format": extension, "indent": 2, "mode": "overwrite"}})
        process = CrawlerProcess(config)
        if args.spider == "news":
            crawler = process.create_crawler(NewsSpider)
            process.crawl(crawler, keywords=args.keywords, source=args.source,
                          max_pages=args.max_pages or 12, start_page=args.start_page)
        else:
            crawler = process.create_crawler(EcommerceSpider)
            process.crawl(crawler, category=args.category, max_pages=args.max_pages or 20)
        process.start()
        stats = crawler.stats.get_stats() if crawler.stats else {}
        count = stats.get("item_scraped_count", 0)
        if not count or stats.get("log_count/ERROR") or stats.get("finish_reason") != "finished":
            raise SystemExit("Сбор не завершён или выборка пуста. Проверьте сообщения Scrapy.")
        temp.replace(target)
        print(f"{target.name} — {count} записей")


if __name__ == "__main__":
    main()
