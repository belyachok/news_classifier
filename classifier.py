import pickle
import nltk
from nltk import NaiveBayesClassifier

nltk.download('punkt', quiet=True)

class NewsClassifier:
    def __init__(self):
        self.model = None
        self.is_trained = False
        self.categories = ['Финансовые результаты', 'Нормативные изменения', 
                           'Конкурентная среда', 'Репутационные риски', 
                           'Судебные разбирательства', 'Рыночные тренды']
        self.category_to_id = {cat: i for i, cat in enumerate(self.categories)}
        self.id_to_category = {i: cat for i, cat in enumerate(self.categories)}

    def _extract_features(self, text):
        words = nltk.word_tokenize(text.lower())
        return {word: True for word in words}

    def train(self, X_text, y_labels):
        labeled_features = []
        for text, label in zip(X_text, y_labels):
            cat_name = self.id_to_category[label]
            features = self._extract_features(text)
            labeled_features.append((features, cat_name))
        self.model = NaiveBayesClassifier.train(labeled_features)
        self.is_trained = True

    def predict(self, text):
        if not self.is_trained:
            raise ValueError("Модель не обучена")
        features = self._extract_features(text)
        category = self.model.classify(features)
        prob_dist = self.model.prob_classify(features)
        confidence = prob_dist.prob(category)
        return {'category': category, 'confidence': confidence, 'probability': confidence}

    def evaluate(self, X_test, y_test):
        if not self.is_trained:
            raise ValueError("Модель не обучена")
        correct = 0
        for text, true_label in zip(X_test, y_test):
            pred = self.predict(text)
            pred_label = self.category_to_id[pred['category']]
            if pred_label == true_label:
                correct += 1
        acc = correct / len(X_test) if X_test else 0
        return {'accuracy': acc}

    def save_model(self, model_path='models/model.pkl', vectorizer_path=None):
        with open(model_path, 'wb') as f:
            pickle.dump(self.model, f)

    def load_model(self, model_path='models/model.pkl', vectorizer_path=None):
        with open(model_path, 'rb') as f:
            self.model = pickle.load(f)
        self.is_trained = True