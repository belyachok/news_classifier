import re
import nltk
from nltk.corpus import stopwords
from pymystem3 import Mystem

nltk.download('punkt', quiet=True)
nltk.download('stopwords', quiet=True)

class TextPreprocessor:
    def __init__(self):
        self.stop_words = set(stopwords.words('russian'))
        extra_stop = {'новость', 'сообщает', 'передает', 'по данным', 'как передает',
                      'ранее', 'сегодня', 'вчера', 'заявил', 'рассказал', 'отметил'}
        self.stop_words.update(extra_stop)
        self.mystem = Mystem()

    def clean_text(self, text):
        if not text:
            return ''
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\d+', '', text)
        return text.lower()

    def tokenize(self, text):
        return nltk.word_tokenize(text, language='russian')

    def remove_stopwords(self, tokens):
        return [t for t in tokens if t not in self.stop_words and len(t) > 1]

    def lemmatize(self, tokens):
        text = ' '.join(tokens)
        lemmas = self.mystem.lemmatize(text)
        return [lemma for lemma in lemmas if lemma.strip()]

    def preprocess(self, text):
        if not text or len(text.strip()) < 10:
            return 'empty_text'
        cleaned = self.clean_text(text)
        if not cleaned:
            return 'empty_text'
        tokens = self.tokenize(cleaned)
        tokens = self.remove_stopwords(tokens)
        if not tokens:
            return 'empty_text'
        lemmas = self.lemmatize(tokens)
        return ' '.join(lemmas)