"""Статические архивы СФУ и ПНИПУ."""

import scrapy

from ..items import News
from ..pipelines import clean


class NewsSpider(scrapy.Spider):
    name = "news"
    allowed_domains = ["news.sfu-kras.ru", "pstu.ru"]

    def __init__(self, source="sfu", keywords="", max_pages=12, start_page=1, **kwargs):
        super().__init__(**kwargs)
        self.source = source
        self.keywords = [word.strip().casefold() for word in keywords.split(",") if word.strip()]
        self.pages = range(int(start_page), int(start_page) + int(max_pages))

    async def start(self):
        for index in self.pages:
            if self.source == "pstu":
                yield scrapy.Request(f"https://pstu.ru/media/news/?PAGEN_1={index}", self.parse_pstu)
            else:
                yield scrapy.Request(f"https://news.sfu-kras.ru/all?page={index - 1}", self.parse)

    def matches(self, article):
        text = clean(f"{article.title} {article.summary}").casefold()
        return not self.keywords or any(word in text for word in self.keywords)

    def parse(self, response):
        cards = response.css("article.news-item")
        if not cards:
            self.logger.warning("Нет карточек в архиве СФУ %s", response.url)
        for card in cards:
            href = card.css("a.news-item-link::attr(href)").get()
            article = News(
                title=card.css(".news-item-title").xpath("string(.)").get(""),
                url=response.urljoin(href) if href else "",
                source="news.sfu-kras.ru",
                summary=card.css(".news-item-annotation").get(""),
                published=card.css("time::attr(datetime)").get(""),
                tags=card.css(".news-item-category").xpath("string(.)").get(""),
            )
            if self.matches(article):
                yield article

    def parse_pstu(self, response):
        cards = response.css(".card-media")
        if not cards:
            self.logger.warning("Нет карточек в архиве ПНИПУ %s", response.url)
        for card in cards:
            href = card.css("a.card-media__wrap::attr(href)").get()
            if not href:
                self.logger.warning("Карточка без ссылки %s", response.url)
                continue
            article = News(
                title=card.css(".card-media__title").xpath("string(.)").get(""),
                url=response.urljoin(href),
                source="pstu.ru",
                published=card.css(".card-media__date::text").get(""),
                tags=", ".join(t.strip() for t in card.css(".card-media__tags .tag::text").getall()),
            )
            yield response.follow(href, self.detail, cb_kwargs={"article": article})

    def detail(self, response, article):
        article.summary = response.css(".col-md-8 p").get("")
        if self.matches(article):
            yield article
