# Notes — личное «Избранное»

*A self-hosted personal "Saved Messages" board: post texts and files from your phone, grab them on another PC.*

Небольшой сайт по мотивам «Избранного» в Telegram. Регистрируетесь по логину и паролю и попадаете в ленту: с телефона отправляете текст или файл, на компьютере открываете ту же ленту и копируете текст или скачиваете файл.

## Возможности

- Регистрация и вход по логину и паролю (регистрацию можно закрыть).
- Лента в стиле чата: текст (с сохранением переносов и отступов), файлы до ~250 МБ за один запрос (лимит включает служебные данные формы), превью картинок (PNG/JPEG/GIF/WebP).
- Кнопки «Копировать» и «Удалить» у каждого сообщения.
- Отправка по Ctrl+Enter, поле ввода растёт по мере набора.
- Переключатель языка RU/EN.
- Каждый пользователь видит только свои сообщения и файлы.
- Тёмная тема, адаптирована под телефон.
- Файл можно вставить из буфера (Ctrl+V в поле ввода) или перетащить на страницу.
- Лента показывает последние 200 сообщений, более старые открываются ссылкой «Загрузить старые».
- Квота на место для каждого пользователя (`QUOTA_MB`, по умолчанию 512 МБ), занятое место видно над лентой.
- Страница «Аккаунт»: смена пароля (другие устройства выходят из аккаунта) и удаление аккаунта со всеми сообщениями и файлами. Оба действия требуют текущий пароль.
- Защита от подбора пароля: после 10 неудачных входов за 15 минут для пары «IP + логин» вход блокируется (HTTP 429).
- PWA: сайт можно установить на телефон и отправлять в ленту через меню «Поделиться». Работает только по HTTPS и только в Chrome/Edge на Android (iOS share target не поддерживает).

Стек: Python 3.13, Flask 3, SQLAlchemy 2, PostgreSQL 17 (SQLite для локальной разработки), gunicorn, Docker Compose.

## Быстрый старт (Docker)

Нужны Docker и Docker Compose.

```bash
git clone https://github.com/m1st1xx/notes.git
cd notes
cp .env.example .env
python -c "import secrets;print(secrets.token_urlsafe(48))"   # вставьте результат в SECRET_KEY в .env
docker compose up -d --build
```

Откройте http://localhost:8000, зарегистрируйтесь и пользуйтесь.

По умолчанию порт открыт только на `127.0.0.1` (для nginx на том же сервере; к тому же опубликованные Docker-порты обходят ufw). Чтобы открыть сайт в локальной сети без nginx, в `docker-compose.yml` замените `"127.0.0.1:8000:8000"` на `"8000:8000"` и откройте с телефона `http://<IP-компьютера>:8000`. Учтите, что без HTTPS пароль идёт по сети открытым текстом, а кнопка «Копировать» работает через запасной способ (Clipboard API доступен только на HTTPS или localhost).

## Развёртывание за nginx с SSL

Приложение отдаёт обычный HTTP на порту 8000, HTTPS делает ваш nginx.

1. Возьмите пример конфига [docs/nginx.conf.example](docs/nginx.conf.example) и замените в нём домен и пути к сертификатам. Важные моменты: `client_max_body_size 250m;` (не меньше `MAX_UPLOAD_MB`), заголовки `X-Forwarded-*` и увеличенные таймауты для долгих загрузок.
2. В `.env` поставьте:
   ```
   TRUST_PROXY=true
   SESSION_COOKIE_SECURE=true
   ```
3. Порт в `docker-compose.yml` уже привязан к `127.0.0.1`, так что приложение доступно только через nginx.
4. `docker compose up -d --build`, затем `nginx -t && systemctl reload nginx`.

`TRUST_PROXY=true` включайте только когда перед приложением действительно стоит прокси, иначе клиенты смогут подделывать заголовки `X-Forwarded-*`. Без него лимит попыток входа видит один IP (прокси) для всех клиентов и считает попытки фактически по логину.

## Обновление

Схема БД создаётся и обновляется миграциями Alembic автоматически при старте приложения. База, созданная старой версией (до Alembic), при первом старте помечается базовой ревизией `0001`, таблицы не пересоздаются.

```bash
docker compose exec -T db pg_dump -U notes notes > notes-before-update.sql   # бэкап перед обновлением
git pull
docker compose up -d --build
```

После обновления на версию с миграциями все устройства один раз выйдут из аккаунта: в старых cookie нет отметки версии пароля.

## Закрыть регистрацию

Создайте свой аккаунт, затем в `.env` поставьте `ALLOW_REGISTRATION=false` и выполните `docker compose up -d`. Страница `/register` начнёт отдавать 404.

## Настройки (.env)

| Переменная | По умолчанию | Описание |
|---|---|---|
| `SECRET_KEY` | — (обязательна) | Ключ подписи cookie, случайная строка от 32 символов. С пустым, коротким или `change-me` приложение не запустится. |
| `DATABASE_URL` | `sqlite:///notes.db` | Строка подключения SQLAlchemy. В Docker: `postgresql+psycopg://notes:notes@db:5432/notes`. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | — | Нужны контейнеру Postgres для создания БД при первом запуске; должны совпадать с `DATABASE_URL`. |
| `UPLOAD_DIR` | `./uploads` (в Docker `/data/uploads`) | Куда сохраняются файлы. |
| `MAX_UPLOAD_MB` | `250` | Максимальный размер одного запроса (файл + текст + служебные данные формы), МБ. |
| `QUOTA_MB` | `512` | Квота на файлы одного пользователя, МБ. `0` = без лимита. |
| `ALLOW_REGISTRATION` | `true` | Открыта ли регистрация. |
| `SESSION_COOKIE_SECURE` | `false` | `true` при работе по HTTPS. |
| `TRUST_PROXY` | `false` | `true`, если перед приложением стоит nginx/другой reverse proxy. |

## Резервные копии

Данные лежат в двух томах Docker: `pgdata` (база) и `uploads` (файлы).

```bash
# база
docker compose exec -T db pg_dump -U notes notes > notes-$(date +%F).sql
# файлы
docker run --rm -v notes_uploads:/data -v "$PWD":/backup alpine tar czf /backup/uploads-$(date +%F).tgz -C /data .
```

Если вместо тома `uploads` используете bind mount (папку хоста), выдайте её пользователю контейнера: `sudo chown 1000 /path/to/uploads`.

Имя тома зависит от имени папки проекта (`<папка>_uploads`), проверьте через `docker volume ls`.

Восстановление базы: `docker compose exec -T db psql -U notes notes < notes-YYYY-MM-DD.sql`.

> **Внимание:** `docker compose down -v` удаляет тома, то есть **все сообщения и файлы**. Для обычной остановки используйте `docker compose down` без `-v`.

## Локальная разработка (без Docker)

Нужен [uv](https://docs.astral.sh/uv/).

```bash
uv sync
SECRET_KEY=dev uv run flask --app notes run --debug
```

PowerShell: `$env:SECRET_KEY="dev"; uv run flask --app notes run --debug`.

По умолчанию используется SQLite (`notes.db`) и папка `uploads/` в корне проекта.

## Тесты

```bash
uv run pytest -q
```

## Изменение схемы БД

Поменяйте `notes/models.py`, затем создайте миграцию и проверьте её глазами:

```bash
DATABASE_URL=sqlite:///migrate-tmp.db uv run alembic upgrade head
DATABASE_URL=sqlite:///migrate-tmp.db uv run alembic revision --autogenerate -m "describe change"
```

Файл появится в `notes/migrations/versions/`. Тест `tests/test_migrations.py` проверяет, что миграции совпадают с моделями.

## Документация

- [docs/architecture.md](docs/architecture.md) — устройство приложения.
- [docs/decisions.md](docs/decisions.md) — принятые решения и отвергнутые альтернативы.
- [docs/status.md](docs/status.md) — текущее состояние и следующие шаги.
