"""К обработанному архиву из lab3 добавляем следующие 16 страниц СФУ."""

from files import DATA, from_lab3, save, scrape, unique


def main():
    news = from_lab3("news")
    extra = scrape("news", "--source", "sfu", "--start-page", "13", "--max-pages", "16")
    records = [{k: row[k] for k in ("title", "summary", "url", "published", "tags", "source")}
               for row in unique(news + extra)]
    save(DATA / "news.json", records)
    print(f"Публикаций — {len(records)}, из них новых — {len(records) - len(news)}")


if __name__ == "__main__":
    main()
