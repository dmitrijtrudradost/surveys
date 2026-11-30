# Сервис онлайн-опросов

Автор публикует опрос по ссылке и смотрит статистику. Респондент отвечает без регистрации.

## Проблема

Собрать ответы и увидеть сводку трудно, если анкеты приходят письмами и таблицами. Участнику неудобно заводить аккаунт ради одной анкеты. Нужна одна ссылка для ответа и кабинет, где автор видит результат.

## Решение

Автор регистрируется, подтверждает почту и публикует черновик. Респондент открывает ссылку и выбирает вариант или, если автор включил это в вопросе, вписывает свой текст. Ответы хранятся в PostgreSQL. Redis считает лимиты и блокировку входа, а письма уходят из очереди отдельным worker.

## Что внутри

Версия приложения 1.0.0. Источник — `pyproject.toml`.

Python 3.12, Flask 3.1.3, SQLAlchemy 2.1.9, Alembic 1.20.1, PostgreSQL и Redis. Версии пакетов зафиксированы в `requirements.txt`. Интерфейс — серверный Jinja2, диаграммы статистики — Chart.js 4.4.6 из `app/static/vendor/chartjs/`.

Сайт и worker — два процесса одного приложения. Точка входа — `wsgi.py`. Локально их поднимает `main.py`. Контейнерный контур с Gunicorn и Nginx описан в `compose.yaml`; на этой машине он не запускался.

- [Архитектура](ARCHITECTURE.md).
- [Как пользоваться](docs/guide.html).
- [Запуск контуров и почта](docs/runbook.md).
- [Правила данных](docs/product.md).

## Как запустить

### Основные файлы и функции

| Файл или каталог | Назначение |
|---|---|
| `main.py`, `wsgi.py` | Локальный запуск процессов и точка входа Flask |
| `app/__init__.py`, `app/config.py` | Сборка приложения и чтение настроек |
| `app/auth/` | Регистрация, вход, подтверждение почты и управление паролем |
| `app/surveys/routes.py` | `dashboard`, `new`, `detail`, `edit`: кабинет, создание, просмотр и редактирование опроса |
| `app/surveys/services.py` | Операции с опросами и проверка доступа владельца |
| `app/responses/` | Форма респондента, проверка и сохранение ответов |
| `app/analytics/routes.py` | `stats` показывает статистику, `export_results` выгружает результаты в JSON |
| `app/database/models.py`, `migrations/` | Модели PostgreSQL и миграции схемы |
| `app/notifications/` | Очередь писем и отдельный worker отправки |
| `app/templates/`, `app/static/` | HTML-шаблоны, стили, конструктор и диаграммы |
| `tests/`, `docs/` | Автоматические проверки и документация |

### Подготовка и запуск

Нужны Python 3.12 и уже запущенный PostgreSQL. Образец настроек — `.env.example`.

Из корня проекта:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Первый результат запишите в `SECRET_KEY`, второй в `OUTBOX_ENCRYPTION_KEY`. Пароль базы подставьте в `DATABASE_URL`. Файл `.env` в поставку не входит.

```powershell
.\.venv\Scripts\python.exe -m flask --app wsgi db upgrade
.\.venv\Scripts\python.exe main.py
```

`main.py` запускает локальный Redis, если порт 6379 ещё свободен, затем worker писем и сайт. Ожидаемый результат: браузер открывает адрес из `FLASK_RUN_HOST` и `FLASK_RUN_PORT`. `GET /health/ready` отвечает `{"status":"ready"}`, когда PostgreSQL и Redis доступны. Адрес `127.0.0.1` — только этот компьютер, это не публичное демо. `BASE_URL` задаёт ссылки в письмах и опросах и может отличаться от адреса прослушивания.

Раздельный запуск процессов, Docker и почтовый приёмник описаны в [docs/runbook.md](docs/runbook.md).

## Результат

Стадия: релиз.

На локальном стенде проверены регистрация, публикация опроса, анонимный ответ, статистика владельца, смена пароля вошедшего автора, список пользователей для администратора и блокировка подбора пароля. Снимки опроса поликлиники и краткий сценарий — в [docs/guide.html](docs/guide.html).

## Контакт

Дмитрий Городничий

dmitrij.trud@yandex.ru

[Telegram](https://t.me/dmitrij_radujsya) · [GitHub](https://github.com/dmitrijtrudradost)
