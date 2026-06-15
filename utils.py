import logging
import re
from datetime import datetime
from time import mktime
from email.utils import parsedate_to_datetime

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def parse_pub_date(date_str):
    """Преобразование даты из RSS в datetime"""
    if not date_str:
        return datetime.now()
    try:
        if isinstance(date_str, (int, float)):
            return datetime.fromtimestamp(date_str)
        # попытка распарсить стандартный RSS формат
        dt = parsedate_to_datetime(date_str)
        return dt.replace(tzinfo=None)
    except Exception:
        try:
            # альтернативный способ
            from time import mktime
            import email.utils
            tt = email.utils.parsedate(date_str)
            if tt:
                return datetime.fromtimestamp(mktime(tt))
        except:
            pass
        return datetime.now()