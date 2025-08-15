import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import logging
from config import CATEGORIES, SELECTORS, DEFAULT_IMAGE_URL, ARTICLES_PER_CATEGORY
from database import check_duplicate_url, update_image_url

# Setup logging
logging.basicConfig(
    filename='logs/app.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

async def scrape_article(article_url, socketio=None):
    exists, current_image = check_duplicate_url(article_url)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        try:
            await page.goto(article_url)
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            
            title = soup.select_one(SELECTORS['title']).text.strip() if soup.select_one(SELECTORS['title']) else ''
            date = soup.select_one(SELECTORS['date']).text.strip() if soup.select_one(SELECTORS['date']) else ''
            image_elem = soup.select_one(SELECTORS['image'])
            image = image_elem['src'] if image_elem else DEFAULT_IMAGE_URL
            text = soup.select_one(SELECTORS['text']).text.strip() if soup.select_one(SELECTORS['text']) else ''
            
            if exists:
                if image != current_image and image != DEFAULT_IMAGE_URL:
                    update_image_url(article_url, image)
                return None
            
            return {
                'title': title,
                'date': date,
                'image': image,
                'text': text,
                'url': article_url
            }
        except Exception as e:
            logging.error(f"Error scraping article {article_url}: {e}")
            return None
        finally:
            await browser.close()

async def scrape_category(category, url, wrap_id, socketio=None):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        try:
            await page.goto(url)
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            wrap = soup.find('div', id=wrap_id)
            if not wrap:
                logging.warning(f"No wrap found for category {category}")
                return []
            
            articles = wrap.select(SELECTORS['article_list'])[:ARTICLES_PER_CATEGORY]
            news_data = []
            total = len(articles)
            tasks = []
            for i, article in enumerate(articles):
                link = article.select_one(SELECTORS['article_link'])['href'] if article.select_one(SELECTORS['article_link']) else ''
                if link:
                    if socketio:
                        socketio.emit('scrape_progress', {
                            'category': category,
                            'current': i + 1,
                            'total': total,
                            'status': f'Scraping {category} article {i + 1}/{total}'
                        })
                    tasks.append(scrape_article(link, socketio))
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if result and isinstance(result, dict):
                    result['category'] = category
                    news_data.append(result)
            
            return news_data
        except Exception as e:
            logging.error(f"Error scraping category {category}: {e}")
            return []
        finally:
            await browser.close()

async def scrape_all(socketio=None):
    news_data = []
    total_categories = len(CATEGORIES)
    for i, (category, info) in enumerate(CATEGORIES.items()):
        if socketio:
            socketio.emit('scrape_progress', {
                'category': category,
                'current': i + 1,
                'total': total_categories,
                'status': f'Processing category {category} ({i + 1}/{total_categories})'
            })
        articles = await scrape_category(category, info['url'], info['id'], socketio)
        news_data.extend(articles)
    if socketio:
        socketio.emit('scrape_progress', {
            'category': 'complete',
            'current': total_categories,
            'total': total_categories,
            'status': 'Scraping completed'
        })
    return news_data