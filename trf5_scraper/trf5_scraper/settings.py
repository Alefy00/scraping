BOT_NAME = "trf5_scraper"

SPIDER_MODULES = ["trf5_scraper.spiders"]
NEWSPIDER_MODULE = "trf5_scraper.spiders"

ROBOTSTXT_OBEY = False

DEFAULT_REQUEST_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36",
    "Content-Type": "application/x-www-form-urlencoded; charset=ISO-8859-1",
}

DOWNLOAD_TIMEOUT = 45
RETRY_ENABLED = True
RETRY_TIMES = 2

# Delay leve para respeitar o site
DOWNLOAD_DELAY = 0.5

ITEM_PIPELINES = {
    "trf5_scraper.pipelines.JsonLinesPipeline": 300,
    "trf5_scraper.pipelines.MongoPipeline": 500,
}


MONGO_URI = None  
MONGO_DB = "trf5"

LOG_LEVEL = "INFO"
