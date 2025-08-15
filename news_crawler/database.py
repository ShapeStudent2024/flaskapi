import psycopg2
from psycopg2 import pool
import logging
from config import DB_CONFIG

# Setup logging
logging.basicConfig(
    filename='logs/app.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Initialize connection pool
db_pool = psycopg2.pool.ThreadedConnectionPool(1, 10, **DB_CONFIG)

def get_connection():
    try:
        return db_pool.getconn()
    except Exception as e:
        logging.error(f"Failed to get database connection: {e}")
        return None

def release_connection(conn):
    if conn:
        db_pool.putconn(conn)

def init_db():
    conn = get_connection()
    if not conn:
        return
    try:
        with conn.cursor() as cursor:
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
            conn.commit()
            logging.info("Database initialized")
    except Exception as e:
        logging.error(f"Error initializing database: {e}")
    finally:
        release_connection(conn)

def check_duplicate_url(url):
    conn = get_connection()
    if not conn:
        return False, None
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT image FROM news WHERE url = %s", (url,))
            result = cursor.fetchone()
            exists = result is not None
            image = result[0] if exists else None
            return exists, image
    except Exception as e:
        logging.error(f"Error checking duplicate URL: {e}")
        return False, None
    finally:
        release_connection(conn)

def update_image_url(url, new_image):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn.cursor() as cursor:
            cursor.execute("UPDATE news SET image = %s WHERE url = %s", (new_image, url))
            conn.commit()
            logging.info(f"Updated image for URL: {url}")
    except Exception as e:
        logging.error(f"Error updating image: {e}")
    finally:
        release_connection(conn)

def save_to_db(news_data):
    conn = get_connection()
    if not conn:
        return
    try:
        with conn.cursor() as cursor:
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
            conn.commit()
            logging.info(f"Saved {len(news_data)} articles to database")
    except Exception as e:
        logging.error(f"Error saving to database: {e}")
    finally:
        release_connection(conn)

def delete_news(article_id):
    conn = get_connection()
    if not conn:
        return False
    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM news WHERE id = %s", (article_id,))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        logging.error(f"Error deleting article: {e}")
        return False
    finally:
        release_connection(conn)

def get_news(category=None):
    conn = get_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cursor:
            if category:
                cursor.execute("SELECT * FROM news WHERE category = %s ORDER BY date DESC LIMIT 50", (category,))
            else:
                cursor.execute("SELECT * FROM news ORDER BY date DESC LIMIT 50")
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in rows]
    except Exception as e:
        logging.error(f"Error fetching news: {e}")
        return []
    finally:
        release_connection(conn)