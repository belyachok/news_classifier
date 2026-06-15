import os
from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta
import json
import io
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
#from weasyprint import HTML
import openpyxl
from openpyxl.styles import Font

from db_manager import db, User, Category, News, ClassificationResult, AuditLog, Source
from text_preprocessor import TextPreprocessor
from classifier import NewsClassifier
from news_collector import init_collector, schedule_all_sources
from utils import logger, parse_pub_date

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///news_classifier.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Инициализация модулей
preprocessor = TextPreprocessor()
classifier = NewsClassifier()

# Загрузка модели, если есть, иначе нужно будет обучить
model_path = 'models/model.pkl'
vec_path = 'models/vectorizer.pkl'
if os.path.exists(model_path) and os.path.exists(vec_path):
    classifier.load_model(model_path, vec_path)
    logger.info("Model loaded from disk")
else:
    logger.warning("Model files not found. Please train the model first using train_model.py")

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# Создание таблиц БД и базовых записей
with app.app_context():
    db.create_all()
    # создаём администратора по умолчанию, если нет пользователей
    if User.query.count() == 0:
        admin = User(username='admin', role='admin')
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        logger.info("Created default admin user: admin / admin123")
    # базовые категории
    categories = [
        ('Финансовые результаты', 'Новости о прибылях, убытках, курсах, ставках'),
        ('Нормативные изменения', 'Законы, постановления, приказы'),
        ('Конкурентная среда', 'События у конкурентов, слияния'),
        ('Репутационные риски', 'Негативные публикации о компании'),
        ('Судебные разбирательства', 'Иски, арбитраж, решения судов'),
        ('Рыночные тренды', 'Аналитика, прогнозы, технологии')
    ]
    for name, desc in categories:
        if not Category.query.filter_by(name=name).first():
            cat = Category(name=name, description=desc)
            db.session.add(cat)
    db.session.commit()
    # старт планировщика сбора новостей
    init_collector(db.session, app)

# ------------------ Маршруты ------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            user.last_login = datetime.utcnow()
            db.session.commit()
            login_user(user)
            flash('Вход выполнен успешно', 'success')
            return redirect(url_for('index'))
        flash('Неверные имя пользователя или пароль', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    category_id = request.args.get('category', type=int)
    date_from = request.args.get('date_from')
    date_to = request.args.get('date_to')
    source_filter = request.args.get('source')
    query = News.query
    if category_id:
        query = query.join(ClassificationResult).filter(ClassificationResult.category_id == category_id)
    if date_from:
        try:
            date_from_dt = datetime.strptime(date_from, '%Y-%m-%d')
            query = query.filter(News.pub_date >= date_from_dt)
        except:
            pass
    if date_to:
        try:
            date_to_dt = datetime.strptime(date_to, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(News.pub_date < date_to_dt)
        except:
            pass
    if source_filter:
        query = query.filter(News.source == source_filter)
    pagination = query.order_by(News.pub_date.desc()).paginate(page=page, per_page=per_page, error_out=False)
    categories = Category.query.all()
    sources = db.session.query(News.source).distinct().all()
    sources = [s[0] for s in sources if s[0]]
    return render_template('index.html', news=pagination.items, pagination=pagination,
                           categories=categories, sources=sources,
                           selected_category=category_id, date_from=date_from, date_to=date_to,
                           selected_source=source_filter)

@app.route('/news/<int:news_id>', methods=['GET', 'POST'])
@login_required
def news_detail(news_id):
    news = News.query.get_or_404(news_id)
    categories = Category.query.all()
    if request.method == 'POST':
        if current_user.role not in ['analyst', 'admin']:
            flash('Недостаточно прав для редактирования', 'danger')
            return redirect(url_for('news_detail', news_id=news_id))
        new_cat_id = request.form.get('category_id', type=int)
        # обновляем или создаём результат классификации
        res = ClassificationResult.query.filter_by(news_id=news_id).first()
        if not res:
            res = ClassificationResult(news_id=news_id)
            db.session.add(res)
        res.category_id = new_cat_id
        res.is_manual = True
        res.corrected_by = current_user.id
        res.probability = 1.0  # ручная установка
        db.session.commit()
        # логирование
        log = AuditLog(event_type='MANUAL_CATEGORY', user_id=current_user.id,
                       details=f'Changed news {news_id} to category {new_cat_id}')
        db.session.add(log)
        db.session.commit()
        flash('Категория обновлена', 'success')
        return redirect(url_for('news_detail', news_id=news_id))
    result = ClassificationResult.query.filter_by(news_id=news_id).first()
    return render_template('news_detail.html', news=news, categories=categories, result=result)

@app.route('/reports', methods=['GET', 'POST'])
@login_required
def reports():
    if request.method == 'POST':
        date_from = request.form.get('date_from')
        date_to = request.form.get('date_to')
        report_type = request.form.get('report_type')
        try:
            start = datetime.strptime(date_from, '%Y-%m-%d')
            end = datetime.strptime(date_to, '%Y-%m-%d') + timedelta(days=1)
        except:
            flash('Неверный формат даты', 'danger')
            return redirect(url_for('reports'))
        query = db.session.query(News, ClassificationResult, Category) \
            .join(ClassificationResult, News.id == ClassificationResult.news_id) \
            .join(Category, ClassificationResult.category_id == Category.id) \
            .filter(News.pub_date >= start, News.pub_date < end)
        data = query.all()
        cat_counts = {}
        for _, _, cat in data:
            cat_counts[cat.name] = cat_counts.get(cat.name, 0) + 1
        if report_type == 'table':
            # отображаем таблицу в шаблоне
            return render_template('reports.html', report_data=data, cat_counts=cat_counts,
                                   date_from=date_from, date_to=date_to)
        elif report_type == 'chart':
            # генерируем PNG
            fig, ax = plt.subplots()
            names = list(cat_counts.keys())
            values = list(cat_counts.values())
            ax.bar(names, values)
            ax.set_xlabel('Категория')
            ax.set_ylabel('Количество')
            ax.set_title(f'Новости за {date_from} - {date_to}')
            plt.xticks(rotation=45, ha='right')
            buf = io.BytesIO()
            plt.savefig(buf, format='png')
            buf.seek(0)
            plt.close()
            return send_file(buf, mimetype='image/png')
        elif report_type == 'excel':
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = 'Новости'
            ws.append(['ID', 'Заголовок', 'Категория', 'Дата', 'Источник'])
            for news, res, cat in data:
                ws.append([news.id, news.title, cat.name, news.pub_date.strftime('%Y-%m-%d'), news.source])
            output = io.BytesIO()
            wb.save(output)
            output.seek(0)
            return send_file(output, download_name=f'report_{date_from}_{date_to}.xlsx', as_attachment=True)
        elif report_type == 'pdf':
            flash('PDF-отчёты временно отключены', 'warning')
            return redirect(url_for('reports'))
            return send_file(io.BytesIO(pdf), download_name=f'report_{date_from}_{date_to}.pdf', as_attachment=True)
    return render_template('reports.html')

@app.route('/users')
@login_required
def users():
    if current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('index'))
    all_users = User.query.all()
    return render_template('users.html', users=all_users)

@app.route('/users/add', methods=['POST'])
@login_required
def add_user():
    if current_user.role != 'admin':
        return 'Forbidden', 403
    username = request.form['username']
    password = request.form['password']
    role = request.form['role']
    if User.query.filter_by(username=username).first():
        flash('Пользователь уже существует', 'danger')
    else:
        user = User(username=username, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('Пользователь добавлен', 'success')
    return redirect(url_for('users'))

@app.route('/users/delete/<int:user_id>')
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        return 'Forbidden', 403
    user = User.query.get(user_id)
    if user and user.id != current_user.id:
        db.session.delete(user)
        db.session.commit()
        flash('Пользователь удалён', 'success')
    return redirect(url_for('users'))

@app.route('/categories')
@login_required
def categories():
    if current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('index'))
    cats = Category.query.all()
    return render_template('categories.html', categories=cats)

@app.route('/categories/add', methods=['POST'])
@login_required
def add_category():
    if current_user.role != 'admin':
        return 'Forbidden', 403
    name = request.form['name']
    desc = request.form.get('description', '')
    threshold = float(request.form.get('threshold', 0.7))
    if Category.query.filter_by(name=name).first():
        flash('Категория уже существует', 'danger')
    else:
        cat = Category(name=name, description=desc, confidence_threshold=threshold)
        db.session.add(cat)
        db.session.commit()
        flash('Категория добавлена', 'success')
    return redirect(url_for('categories'))

@app.route('/categories/delete/<int:cat_id>')
@login_required
def delete_category(cat_id):
    if current_user.role != 'admin':
        return 'Forbidden', 403
    cat = Category.query.get(cat_id)
    if cat:
        # проверяем, есть ли связанные классификации
        if ClassificationResult.query.filter_by(category_id=cat_id).first():
            flash('Нельзя удалить категорию с присвоенными новостями', 'danger')
        else:
            db.session.delete(cat)
            db.session.commit()
            flash('Категория удалена', 'success')
    return redirect(url_for('categories'))

@app.route('/logs')
@login_required
def logs():
    if current_user.role != 'admin':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('index'))
    logs = AuditLog.query.order_by(AuditLog.event_time.desc()).limit(200).all()
    return render_template('logs.html', logs=logs)

# Запуск приложения
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)