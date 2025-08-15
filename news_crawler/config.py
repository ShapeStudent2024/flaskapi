import os
from dotenv import load_dotenv

load_dotenv()

# Database configuration
DB_CONFIG = {
    'user': os.getenv("DB_USER", "postgres.ebgygxclrsuepuypnrlj"),
    'password': os.getenv("DB_PASSWORD", "PHM7aAvqgrP9V8qJ"),
    'host': os.getenv("DB_HOST", "xxx.supabase.com"),
    'port': os.getenv("DB_PORT", "6543"),
    'database': os.getenv("DB_NAME", "postgres")
}

# Scraper configuration
CATEGORIES = {
    'local': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/local.htm', 'id': 'ns2-art-wrap232'},
    'greater-china': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/greater-china.htm', 'id': 'ns2-art-wrap233'},
    'world-news': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/world-news.htm', 'id': 'ns2-art-wrap234'},
    'finance': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/finance.htm', 'id': 'ns2-art-wrap235'},
    'sport': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/sport.htm', 'id': 'ns2-art-wrap236'}
}

SELECTORS = {
    'title': 'h2.itemTitle',
    'date': 'div.createddate',
    'image': 'img.imgPhotoAfterLoad',
    'text': 'div.itemFullText',
    'article_list': 'div.ns2-row',
    'article_link': 'h4.ns2-title a'
}

DEFAULT_IMAGE_URL = "https://upload.wikimedia.org/wikipedia/commons/a/a3/Image-not-found.png"
ARTICLES_PER_CATEGORY = 10
SCRAPE_INTERVAL_HOURS = 1

# Logging configuration
LOG_FILE = 'logs/app.log'