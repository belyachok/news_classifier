# train_model.py
import sys
import os
sys.path.append(os.path.dirname(__file__))
from text_preprocessor import TextPreprocessor
from classifier import NewsClassifier
from db_manager import db, News, Category, ClassificationResult
from app import app
import pandas as pd

def train_from_db():
    with app.app_context():
        # извлекаем новости, у которых есть ручная классификация
        query = db.session.query(News, ClassificationResult, Category) \
            .join(ClassificationResult, News.id == ClassificationResult.news_id) \
            .join(Category, ClassificationResult.category_id == Category.id) \
            .filter(ClassificationResult.is_manual == True)  # или любые размеченные
        data = query.all()
        if len(data) < 100:
            print(f"Недостаточно данных для обучения: {len(data)}")
            return
        texts = []
        labels = []
        preproc = TextPreprocessor()
        cat_to_id = {}
        for news, res, cat in data:
            processed = preproc.preprocess(news.content)
            if processed != 'empty_text':
                texts.append(processed)
                if cat.name not in cat_to_id:
                    cat_to_id[cat.name] = len(cat_to_id)
                labels.append(cat_to_id[cat.name])
        if not texts:
            print("Нет текстов после предобработки")
            return
        classifier = NewsClassifier()
        # обновляем категории
        classifier.categories = list(cat_to_id.keys())
        classifier.id_to_category = {i: name for name, i in cat_to_id.items()}
        classifier.category_to_id = cat_to_id
        classifier.train(texts, labels)
        classifier.save_model()
        print("Модель обучена и сохранена")

if __name__ == '__main__':
    train_from_db()