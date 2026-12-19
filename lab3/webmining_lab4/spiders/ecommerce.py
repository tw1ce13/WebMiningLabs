"""Переход по кнопкам каталога с ожиданием смены карточек в DOM."""

import os

import scrapy
from scrapy.settings.default_settings import RETRY_EXCEPTIONS
from scrapy_playwright.page import PageMethod

from ..items import Product

CATEGORIES = {"laptops": "computers/laptops", "tablets": "computers/tablets", "phones": "phones"}
ROOT = "https://webscraper.io/test-sites/e-commerce/ajax/"


async def read_catalog(page, limit):
    cards = page.locator(".thumbnail")
    await cards.first.wait_for()
    numbers = await page.locator(".pagination button[data-id]").evaluate_all(
        "buttons => buttons.map(b => b.dataset.id)"
    )
    pages = []
    for index, number in enumerate((numbers or ["1"])[:limit]):
        if index:
            previous = await cards.first.locator("a.title").get_attribute("href")
            await page.locator(f'.pagination button[data-id="{number}"]').click()
            await page.wait_for_function(
                """old => {
                    const first = document.querySelector('.thumbnail a.title')
                    return first && first.getAttribute('href') !== old
                }""", arg=previous,
            )
        pages.append(await cards.evaluate_all("nodes => nodes.map(node => node.outerHTML)"))
    return pages


def read_card(card, category, urljoin):
    href = card.css("a.title::attr(href)").get()
    stars = card.css(".ratings .ws-icon-star")
    return Product(
        title=card.css("a.title::attr(title)").get() or card.css("a.title::text").get(""),
        url=urljoin(href) if href else "",
        source="webscraper.io",
        category=category,
        description=card.css(".description").xpath("string(.)").get(""),
        price=card.css(".price::text").get(),
        rating=len(stars) or card.css("[data-rating]::attr(data-rating)").get(),
        reviews=card.css("[itemprop=reviewCount]::text, .review-count::text").get(),
    )


class EcommerceSpider(scrapy.Spider):
    name = "ecommerce"
    allowed_domains = ["webscraper.io"]
    custom_settings = {
        "DOWNLOAD_HANDLERS": {"https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler"},
        "PLAYWRIGHT_LAUNCH_OPTIONS": {"channel": os.getenv("BROWSER_CHANNEL") or None},
        "PLAYWRIGHT_ABORT_REQUEST": "webmining_lab4.middlewares.skip_resource",
        "RETRY_EXCEPTIONS": [*RETRY_EXCEPTIONS, "playwright.async_api.TimeoutError"],
        "DOWNLOAD_TIMEOUT": 100,
    }

    def __init__(self, category="laptops", max_pages=20, **kwargs):
        super().__init__(**kwargs)
        self.category = category
        self.limit = int(max_pages)

    async def start(self):
        yield scrapy.Request(
            ROOT + CATEGORIES[self.category],
            meta={
                "playwright": True,
                "playwright_page_goto_kwargs": {"wait_until": "domcontentloaded"},
                "playwright_page_methods": [PageMethod(read_catalog, self.limit)],
            },
        )

    def parse(self, response):
        pages = response.meta["playwright_page_methods"][0].result
        self.logger.info("Страниц каталога %d", len(pages))
        for cards in pages:
            for html in cards:
                yield read_card(scrapy.Selector(text=html), self.category, response.urljoin)
