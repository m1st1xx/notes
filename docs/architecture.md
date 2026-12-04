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
  __init__.py      create_app(): конфиг из env, миграции, движок БД, лимитер, CSRF, 413, заголовки безопасности, ProxyFix
  models.py        User, Message (SQLAlchemy 2, DeclarativeBase)
  migrate.py       migrate(url): stamp 0001 для баз от create_all, затем alembic upgrade head
  migrations/      env.py, script.py.mako, versions/0001_baseline.py
  ratelimit.py     Limiter: счётчик неудачных входов в памяти процесса
  views.py         один Blueprint со всеми маршрутами
  i18n.py          словарь переводов ru/en, t(key), выбор языка
  templates/       base.html, landing.html (страница знакомства), auth.html (вход и регистрация), feed.html, account.html
  static/          style.css, app.js, sw.js, manifest.webmanifest, icon-192/512.png
alembic.ini        только для генерации новых ревизий из CLI
tests/             pytest
docs/              эта документация + nginx.conf.example
Dockerfile, docker-compose.yml, .env.example
```

## Модель данных

`users`: `id`, `username` (varchar 32, unique, в нижнем регистре), `password_hash`, `created_at` (timestamptz).

`messages`: `id`, `user_id` (FK → users, ON DELETE CASCADE), `text` (nullable, до 100 000 символов), `file_name` (исходное имя, только для показа), `file_key` (uuid4 hex — имя файла на диске), `file_size` (bigint), `created_at` (timestamptz). Индекс `(user_id, created_at)`. В сообщении есть текст, файл или и то и другое.

Схема создаётся и обновляется миграциями Alembic при каждом старте (`notes/migrate.py`). Если в базе есть `users`, но нет `alembic_version` (база от старой версии с `create_all()`), она сначала помечается ревизией `0001`.

## Запрос

1. `ProxyFix` (если `TRUST_PROXY=true`) берёт схему, хост и IP клиента из `X-Forwarded-*`.
2. `before_request`: для POST проверяется CSRF-токен из формы (исключение: `/share` с `Sec-Fetch-Site: none|same-origin`). Если тело больше `MAX_CONTENT_LENGTH`, чтение формы бросает 413, обработчик 413 показывает «Файл слишком большой» и редиректит на `/`.
3. `before_app_request`: по `session["user_id"]` загружается `g.user`; если `session["pwv"]` не совпадает с текущим хэшем пароля, сессия очищается.
4. Сессия БД (`g.db`) создаётся лениво на запрос и закрывается в `teardown_appcontext`.
5. `after_request` добавляет `X-Content-Type-Options: nosniff` и строгий `Content-Security-Policy` (только `'self'`, поэтому в шаблонах нет inline-JS/CSS).

## Маршруты

| Метод | Путь | Что делает |
|---|---|---|
| GET/POST | `/register` | Регистрация (404, если `ALLOW_REGISTRATION=false`) |
| GET/POST | `/login` | Вход |
| POST | `/logout` | Выход |
| GET | `/` | Анонимному — страница знакомства (`landing.html`); вошедшему — лента (последние 200, `?before=<id>` — более старые), занятое место, поле ввода |
| POST | `/messages` | Новое сообщение (multipart: text + file), затем редирект на `/` |
| POST | `/share` | Share target PWA: `title`/`text`/`url` склеиваются в текст, `file` — вложение |
| GET | `/account` | Смена пароля и удаление аккаунта |
| POST | `/account/password` | Смена пароля (нужен текущий), остальные устройства выходят |
| POST | `/account/delete` | Удаление пользователя, его сообщений и файлов (нужен текущий пароль) |
| GET | `/sw.js` | Service worker с корня (scope `/`), `Cache-Control: no-cache` |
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
- Лимит входа: 10 неудач за 15 минут на пару (IP, логин) → 429 без проверки пароля. Счётчики в памяти процесса, поэтому gunicorn работает с `-w 1`.
- Смена пароля разлогинивает другие устройства через `session["pwv"]`. Смена пароля и удаление аккаунта требуют текущий пароль; его проверки ограничены тем же лимитером (ключ `("account", user_id)`).
- `/share` принимает POST без CSRF-токена только с `Sec-Fetch-Site: none` или `same-origin`; межсайтовый POST к тому же приходит без cookie сессии (`SameSite=Lax`).
- Квота `QUOTA_MB` проверяется после сохранения файла; при превышении файл удаляется.

## Интерфейс и язык

Тёмная тема в стиле Telegram, сообщения пузырями справа. Анонимный `GET /` отдаёт отдельную страницу знакомства (`landing.html`): заголовок, короткое описание, кнопку «Начать пользоваться» (настоящая ссылка на `/login`) и сетку из шести преимуществ. Страница входа (`auth.html`) — только форма, ошибка и ссылка на регистрацию. `app.js` переводит UTC-время в локальное, подтверждает удаление, копирует текст (Clipboard API или запасной `execCommand('copy')`), показывает имя выбранного файла, растягивает поле ввода, отправляет по Ctrl+Enter, прокручивает ленту вниз, кладёт в поле файла вставленный из буфера или перетащенный файл и регистрирует `/sw.js`.

Переводы лежат в `notes/i18n.py` (`STRINGS["ru"|"en"]`). Язык берётся из cookie `lang`, иначе из `Accept-Language` (`ru*` → ru, иначе en). Flash-сообщения хранятся как ключи и переводятся при показе.
