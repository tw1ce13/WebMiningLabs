BOT_NAME = "webmining_lab4"
SPIDER_MODULES = [f"{BOT_NAME}.spiders"]
NEWSPIDER_MODULE = SPIDER_MODULES[0]
USER_AGENT = "WebMiningStudy/1.0 (university coursework)"
ROBOTSTXT_OBEY = True
CONCURRENT_REQUESTS_PER_DOMAIN = 2
DOWNLOAD_DELAY = 1.2
DOWNLOAD_DELAY_JITTER = 0.5
DOWNLOAD_TIMEOUT = 30
RETRY_TIMES = 3
RETRY_HTTP_CODES = [408, 429, 500, 502, 503, 504]
TELNETCONSOLE_ENABLED = False
LOG_LEVEL = "INFO"
FEED_EXPORT_ENCODING = "utf-8"
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"

ITEM_PIPELINES = {
    f"{BOT_NAME}.pipelines.CleaningPipeline": 100,
    f"{BOT_NAME}.pipelines.ValidationPipeline": 200,
    f"{BOT_NAME}.pipelines.DuplicationPipeline": 300,
    f"{BOT_NAME}.pipelines.FuzzyDuplicationPipeline": 400,
}
REMOTE_CONTROL_ENABLED = False
