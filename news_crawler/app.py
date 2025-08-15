from flask import Flask, jsonify, render_template, request
from flask_socketio import SocketIO, emit
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
import psycopg2
import threading
import schedule
import time
from dotenv import load_dotenv
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'  # Required for SocketIO
socketio = SocketIO(app)

# 加载环境变量
load_dotenv()

# PostgreSQL 配置
DB_USER = os.getenv("DB_USER", "postgres.ebgygxclrsuepuypnrlj")
DB_PASSWORD = os.getenv("DB_PASSWORD", "PHM7aAvqgrP9V8qJ")
DB_HOST = os.getenv("DB_HOST", "xxx.supabase.com")
DB_PORT = os.getenv("DB_PORT", "6543")
DB_NAME = os.getenv("DB_NAME", "postgres")

# 默认图片 URL
DEFAULT_IMAGE_URL = "https://upload.wikimedia.org/wikipedia/commons/a/a3/Image-not-found.png"

# 自动调度状态
auto_schedule_enabled = True

# 初始化 PostgreSQL 连接
def init_db_connection():
    try:
        connection = psycopg2.connect(
            user=DB_USER,
            password=DB_PASSWORD,
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME
        )
        return connection
    except Exception as e:
        print(f"Failed to connect to PostgreSQL: {e}")
        return None

# 检查重复 URL 并获取现有图片
def check_duplicate_url(url):
    connection = init_db_connection()
    if not connection:
        return False, None
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT image FROM news WHERE url = %s", (url,))
        result = cursor.fetchone()
        exists = result is not None
        image = result[0] if exists else None
        return exists, image
    except Exception as e:
        print(f"Error checking duplicate URL: {e}")
        return False, None
    finally:
        cursor.close()
        connection.close()

# 更新图片 URL
def update_image_url(url, new_image):
    connection = init_db_connection()
    if not connection:
        return
    try:
        cursor = connection.cursor()
        cursor.execute("UPDATE news SET image = %s WHERE url = %s", (new_image, url))
        connection.commit()
        print(f"Updated image for URL: {url}")
    except Exception as e:
        print(f"Error updating image in PostgreSQL: {e}")
    finally:
        cursor.close()
        connection.close()

# Selenium 配置
def init_driver():
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(options=options)

# 新闻类别和对应的 URL 及 ID
CATEGORIES = {
    'local': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/local.htm', 'id': 'ns2-art-wrap232'},
    'greater-china': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/greater-china.htm', 'id': 'ns2-art-wrap233'},
    'world-news': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/world-news.htm', 'id': 'ns2-art-wrap234'},
    'finance': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/finance.htm', 'id': 'ns2-art-wrap235'},
    'sport': {'url': 'https://news.rthk.hk/rthk/ch/latest-news/sport.htm', 'id': 'ns2-art-wrap236'}
}

# 爬取单篇新闻
def scrape_article(article_url):
    exists, current_image = check_duplicate_url(article_url)
    driver = init_driver()
    try:
        driver.get(article_url)
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        
        title = soup.find('h2', class_='itemTitle').text.strip() if soup.find('h2', class_='itemTitle') else ''
        date = soup.find('div', class_='createddate').text.strip() if soup.find('div', class_='createddate') else ''
        image_elem = soup.find('img', class_='imgPhotoAfterLoad')
        image = image_elem['src'] if image_elem else DEFAULT_IMAGE_URL
        text = soup.find('div', class_='itemFullText').text.strip() if soup.find('div', class_='itemFullText') else ''
        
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
    finally:
        driver.quit()

# 爬取每个类别最新 10 篇新闻的链接
def scrape_category(category, url, wrap_id, emit_progress=None):
    driver = init_driver()
    try:
        driver.get(url)
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        wrap = soup.find('div', id=wrap_id)
        if not wrap:
            return []
        
        articles = wrap.find_all('div', class_='ns2-row')[:10]  # 限制 10 篇
        news_data = []
        total = len(articles)
        for i, article in enumerate(articles):
            link = article.find('h4', class_='ns2-title').find('a')['href'] if article.find('h4', class_='ns2-title') else ''
            if link:
                if emit_progress:
                    socketio.emit('scrape_progress', {
                        'category': category,
                        'current': i + 1,
                        'total': total,
                        'status': f'Scraping {category} article {i + 1}/{total}'
                    })
                article_data = scrape_article(link)
                if article_data:
                    article_data['category'] = category
                    news_data.append(article_data)
        return news_data
    finally:
        driver.quit()

# 保存到 PostgreSQL
def save_to_postgres(news_data):
    connection = init_db_connection()
    if not connection:
        return
    try:
        cursor = connection.cursor()
        query = """
        INSERT INTO news (title, date, image, text, url, category, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, NOW())
        """
        for article in news_data:
            cursor.execute(query, (
                article['title'],
                article['date'],
                article['image'],
                article['text'],
                article['url'],
                article['category']
            ))
        connection.commit()
        print(f"Saved {len(news_data)} articles to PostgreSQL")
    except Exception as e:
        print(f"Error saving to PostgreSQL: {e}")
    finally:
        cursor.close()
        connection.close()

# 删除新闻
def delete_news(article_id):
    connection = init_db_connection()
    if not connection:
        return False
    try:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM news WHERE id = %s", (article_id,))
        connection.commit()
        return cursor.rowcount > 0
    except Exception as e:
        print(f"Error deleting from PostgreSQL: {e}")
        return False
    finally:
        cursor.close()
        connection.close()

# 定时任务
def job(emit_progress=False):
    news_data = []
    total_categories = len(CATEGORIES)
    for i, (category, info) in enumerate(CATEGORIES.items()):
        if emit_progress:
            socketio.emit('scrape_progress', {
                'category': category,
                'current': i + 1,
                'total': total_categories,
                'status': f'Processing category {category} ({i + 1}/{total_categories})'
            })
        articles = scrape_category(category, info['url'], info['id'], emit_progress)
        news_data.extend(articles)
    if news_data:
        save_to_postgres(news_data)
    if emit_progress:
        socketio.emit('scrape_progress', {
            'category': 'complete',
            'current': total_categories,
            'total': total_categories,
            'status': 'Scraping completed'
        })

# 定时任务调度
def run_scheduler():
    global auto_schedule_enabled
    while auto_schedule_enabled:
        schedule.run_pending()
        time.sleep(60)

# 切换自动调度状态
@app.route('/api/toggle-schedule', methods=['POST'])
def toggle_schedule():
    global auto_schedule_enabled
    auto_schedule_enabled = not auto_schedule_enabled
    status = "enabled" if auto_schedule_enabled else "disabled"
    print(f"Auto schedule {status}")
    return jsonify({'status': f'Auto schedule {status}'})

# Flask 路由
@app.route('/', methods=['GET'])
def home():
    return render_template('index.html')

@app.route('/api/news', methods=['GET'])
def get_news():
    category = request.args.get('category')
    connection = init_db_connection()
    if not connection:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = connection.cursor()
        if category:
            cursor.execute("SELECT * FROM news WHERE category = %s ORDER BY date DESC LIMIT 50", (category,))
        else:
            cursor.execute("SELECT * FROM news ORDER BY date DESC LIMIT 50")
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        result = [dict(zip(columns, row)) for row in rows]
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        connection.close()

@app.route('/api/trigger-scrape', methods=['POST'])
def trigger_scrape():
    threading.Thread(target=job, args=(True,)).start()
    return jsonify({'status': 'Scraping started'})

@app.route('/api/delete-news', methods=['POST'])
def delete_news_route():
    data = request.get_json()
    article_id = data.get('id')
    if not article_id:
        return jsonify({'error': 'Article ID required'}), 400
    if delete_news(article_id):
        return jsonify({'status': 'Article deleted'})
    return jsonify({'error': 'Failed to delete article'}), 500

@app.route('/api/schedule-status', methods=['GET'])
def schedule_status():
    return jsonify({'auto_schedule_enabled': auto_schedule_enabled})

@app.route('/api/categories', methods=['GET'])
def get_categories():
    return jsonify(list(CATEGORIES.keys()))

@socketio.on('connect')
def handle_connect():
    print('Client connected')

if __name__ == '__main__':
    # 检查或提示创建 PostgreSQL 表
    connection = init_db_connection()
    if connection:
        try:
            cursor = connection.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS news (
                    id SERIAL PRIMARY KEY,
                    title TEXT,
                    date TEXT,
                    image TEXT,
                    text TEXT,
                    url TEXT,
                    category TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """)
            connection.commit()
        except Exception as e:
            print("Please ensure the 'news' table is created with columns: id, title, date, image, text, url, category, created_at")
            print(f"Error: {e}")
        finally:
            cursor.close()
            connection.close()
    
    # 启动定时任务
    schedule.every(1).hours.do(job)
    threading.Thread(target=run_scheduler, daemon=True).start()
    
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)