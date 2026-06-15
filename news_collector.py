import feedparser
import requests
from bs4 import BeautifulSoup
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime
from utils import logger, parse_pub_date

scheduler = None
db_session = None

def init_collector(session, app):
    global db_session, scheduler
    db_session = session
    scheduler = BackgroundScheduler()
    scheduler.start()
    schedule_all_sources(app)

def schedule_all_sources(app):
    from db_manager import Source
    sources = db_session.query(Source).filter_by(is_active=True).all()
    for src in sources:
        interval = src.update_interval
        scheduler.add_job(
            func=collect_source,
            trigger='interval',
            minutes=interval,
            args=[src.id, app],
            id=f'source_{src.id}',
            replace_existing=True
        )
        logger.info(f"Scheduled source {src.name} every {interval} min")

def collect_source(source_id, app):
    with app.app_context():
        from db_manager import Source, News, db
        src = db.session.get(Source, source_id)
        if not src or not src.is_active:
            return
        try:
            feed = feedparser.parse(src.url)
            for entry in feed.entries:
                url = entry.get('link')
                if not url:
                    continue
                # проверка на дубликат
                existing = db.session.query(News).filter_by(url=url).first()
                if existing:
                    continue
                title = entry.get('title', '')
                description = entry.get('description', '')
                # извлечение полного текста, если нужно
                content = extract_full_text(url) if description and len(description) < 300 else description
                if not content:
                    content = description
                pub_date = parse_pub_date(entry.get('published'))
                news = News(
                    title=title,
                    content=content,
                    source=src.name,
                    url=url,
                    pub_date=pub_date,
                    status='new'
                )
                db.session.add(news)
            db.session.commit()
            logger.info(f"Collected from {src.name}")
        except Exception as e:
            logger.error(f"Error collecting {src.name}: {e}")

def extract_full_text(url):
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')
        # удаляем скрипты и стили
        for script in soup(["script", "style", "header", "footer", "nav"]):
            script.decompose()
        text = soup.get_text()
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)
        return text[:5000]  # ограничение длины
    except:
        return ''