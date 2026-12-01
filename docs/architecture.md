# Архитектура

## Назначение

Личная лента «Избранное»: пользователь входит по логину и паролю, отправляет в ленту текст и файлы с одного устройства и забирает их на другом. Многопользовательская, но каждый видит только своё.

## Стек

- Python 3.13, Flask 3 (Jinja2-шаблоны, серверный рендеринг).
- SQLAlchemy 2 (без Flask-SQLAlchemy), драйвер psycopg 3.
- PostgreSQL 17 в Docker; SQLite для локальной разработки и тестов.
- gunicorn (1 процесс, 8 потоков, таймаут 300 с).
- Без сборки фронтенда: один `style.css` и один `app.js`.
- Зависимости и lock-файл: uv (`pyproject.toml`, `uv.lock`).

## Структура

```
notes/
  __init__.py      create_app(): конфиг из env, движок БД, create_all, CSRF, 413, заголовки безопасности, ProxyFix
  models.py        User, Message (SQLAlchemy 2, DeclarativeBase)
  views.py         один Blueprint со всеми маршрутами
  i18n.py          словарь переводов ru/en, t(key), выбор языка
  templates/       base.html, auth.html (вход и регистрация), feed.html
  static/          style.css, app.js
tests/             pytest
docs/              эта документация + nginx.conf.example
Dockerfile, docker-compose.yml, .env.example
```

## Модель данных

`users`: `id`, `username` (varchar 32, unique, в нижнем регистре), `password_hash`, `created_at` (timestamptz).

`messages`: `id`, `user_id` (FK → users, ON DELETE CASCADE), `text` (nullable, до 100 000 символов), `file_name` (исходное имя, только для показа), `file_key` (uuid4 hex — имя файла на диске), `file_size` (bigint), `created_at` (timestamptz). Индекс `(user_id, created_at)`. В сообщении есть текст, файл или и то и другое.

Схема создаётся `Base.metadata.create_all()` при старте, миграций нет.

## Запрос

1. `ProxyFix` (если `TRUST_PROXY=true`) берёт схему, хост и IP клиента из `X-Forwarded-*`.
2. `before_request`: для POST проверяется CSRF-токен из формы. Если тело больше `MAX_CONTENT_LENGTH`, чтение формы бросает 413, обработчик 413 показывает «Файл слишком большой» и редиректит на `/`.
3. `before_app_request`: по `session["user_id"]` загружается `g.user`.
4. Сессия БД (`g.db`) создаётся лениво на запрос и закрывается в `teardown_appcontext`.
5. `after_request` добавляет `X-Content-Type-Options: nosniff` и строгий `Content-Security-Policy` (только `'self'`, поэтому в шаблонах нет inline-JS/CSS).

## Маршруты

| Метод | Путь | Что делает |
|---|---|---|
| GET/POST | `/register` | Регистрация (404, если `ALLOW_REGISTRATION=false`) |
| GET/POST | `/login` | Вход |
| POST | `/logout` | Выход |
| GET | `/` | Лента (последние 200) и поле ввода |
| POST | `/messages` | Новое сообщение (multipart: text + file), затем редирект на `/` |
| POST | `/messages/<id>/delete` | Удаление сообщения и файла |
| GET | `/files/<id>` | Скачивание (attachment, исходное имя) |
| GET | `/files/<id>/view` | Показ inline, только PNG/JPEG/GIF/WebP |
| GET | `/healthz` | `SELECT 1` → `ok` |
| GET | `/lang/<ru\|en>` | Ставит cookie `lang` и возвращает на ту же страницу |

## Безопасность

- Пароли: `werkzeug.security.generate_password_hash` / `check_password_hash`.
- Сессия: подписанная cookie Flask, внутри только `user_id` и CSRF-токен. HttpOnly, SameSite=Lax, Secure по `SESSION_COOKIE_SECURE`, живёт 30 дней.
- При входе и регистрации сессия очищается (защита от фиксации сессии). Язык хранится в отдельной cookie и сохраняется.
- Одна и та же ошибка при неверном логине и неверном пароле.
- Все запросы к сообщениям фильтруются по текущему пользователю; чужой id → 404.
- Файлы на диске называются uuid, исходное имя используется только для показа и в `Content-Disposition`.
- Inline-показ только для растровых картинок по белому списку (без SVG/HTML), остальное только скачиванием.
- `/lang/<code>` редиректит только на путь с того же хоста (защита от open redirect).

## Интерфейс и язык

Тёмная тема в стиле Telegram, сообщения пузырями справа. `app.js` переводит UTC-время в локальное, подтверждает удаление, копирует текст (Clipboard API или запасной `execCommand('copy')`), показывает имя выбранного файла, растягивает поле ввода, отправляет по Ctrl+Enter, прокручивает ленту вниз.

Переводы лежат в `notes/i18n.py` (`STRINGS["ru"|"en"]`). Язык берётся из cookie `lang`, иначе из `Accept-Language` (`ru*` → ru, иначе en). Flash-сообщения хранятся как ключи и переводятся при показе.
