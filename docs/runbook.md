# Эксплуатация

Версия 1.0.0. Источник — `pyproject.toml`. Три контура различаются окружением, а не отдельным кодом. Руководство по экранам — [guide.html](guide.html).

| | Локально | Staging | Production |
| --- | --- | --- | --- |
| `APP_ENV` | `development` | `staging` | `production` |
| База | образец `.env.example`: `127.0.0.1:5432`, база `saas` | отдельная база стенда | отдельная база сервера |
| Почта | Mailpit или SMTP 1025 | тестовый ящик | провайдер из окружения, пока не выбран |
| Демоданные | `seed-demo` | `seed-demo` | команда запрещена |
| Внешний адрес | нет | нет, пока нет стенда | нет, пока нет домена |

Образец запуска — `.env.example`. Команды восстановления ниже с портом 5433 и базой `surveys` относятся к более ранней репетиции на этой машине.

Один сервер не считается отказоустойчивым. Цели RPO не длиннее 24 часов и RTO не длиннее 4 часов записаны как ориентир. Они не подтверждены: внешнего хранилища копий нет, время восстановления на VDS не измерялось.

## Запуск

PostgreSQL `main.py` не запускает и не останавливает. Локально это служба `postgresql-x64-18`: она слушает `127.0.0.1:5432`, рабочая база в образце `.env.example` — `saas`. Если порт базы закрыт, `main.py` завершается и не поднимает остальные процессы.

Из корня проекта, после `flask --app wsgi db upgrade`:

```powershell
.\.venv\Scripts\python.exe main.py
```

Команда в одном окне делает три вещи. Если порт из `REDIS_URL` свободен, запускает `.local\redis\redis-server.exe` с `redis.windows.conf`. Затем запускает `email-worker` и `flask run`. Адрес сайта берётся из `FLASK_RUN_HOST` и `FLASK_RUN_PORT`, в образце это `127.0.0.1:5000`. Если Redis уже слушает, второй экземпляр не стартует. Если порт сайта занят, команда останавливается. Ctrl+C останавливает сайт, worker и только тот Redis, который поднял этот запуск. В `production` команда завершается с ошибкой.

Те же процессы по отдельности:

```powershell
.\.local\redis\redis-server.exe .\.local\redis\redis.windows.conf
.\.venv\Scripts\python.exe -m flask --app wsgi email-worker
.\.venv\Scripts\python.exe -m flask --app wsgi run
```

Готовность: `GET /health/live` и `GET /health/ready`. Ready проверяет PostgreSQL и Redis.

Если заданы `ADMIN_EMAIL` и `ADMIN_PASSWORD`, запуск создаёт администратора или включает роль существующей почте, не меняя её пароль. Пустая пара никого не создаёт и никого не разжаловает. Пять неудачных входов блокируют почту на 60 секунд; следующие блокировки длятся 120, 240, 480 и 600 секунд. Вошедший автор меняет пароль на странице аккаунта: текущая сессия сохраняется, остальные удаляются.

Pytest читает `TEST_DATABASE_URL`. В рабочем `.env` эта переменная указывает на порт 5433, который не принимает соединения. Для прогона 29 ноября 2026 года использовалась база `surveys_test` на том же PostgreSQL, что и рабочая база, порт 5432. Рабочую базу `saas` в эту переменную подставлять нельзя.

Worker берёт строки `email_outbox` с `SELECT FOR UPDATE SKIP LOCKED`, держит lease 2 минуты и делает до 5 попыток. После успеха или окончательного сбоя зашифрованный payload очищается. Heartbeat пишется в `service_heartbeats`. Куда уходят письма, задают `SMTP_HOST` и `SMTP_PORT` в `.env`. В образце это `127.0.0.1:1025`.

В Compose web и worker стартуют из одного образа. Web — Gunicorn за Nginx. Сервер разработки Flask и `main.py` в production не используются.

## HTTPS

Файл `deploy/nginx/nginx.conf` — локальный HTTP. Файл `deploy/nginx/nginx-https.conf` — редирект 80 на 443, TLS и HSTS. Сертификат ожидается в `deploy/nginx/certs/fullchain.pem` и `privkey.pem`. Каталог сертификатов в git не входит.

Выпуск на сервере, когда домен будет направлен на него:

```bash
certbot certonly --webroot -w /var/www/certbot -d example.invalid
```

Домен `example.invalid` здесь — место для будущего имени, не купленный адрес. Обновление:

```bash
certbot renew --quiet
docker compose exec nginx nginx -s reload
```

Пока сертификата нет, `TLS_CERT_PATH` пустой, и проверка `flask --app wsgi ops-check` сообщает, что TLS не настроен.

## Резервные копии

Расписание на будущем сервере: ежедневно `pg_dump` в custom-формате, шифрование Fernet, копия файла вне VDS. На этой машине внешний перенос не выполнялся.

Локальная команда читает `DATABASE_URL`, `BACKUP_ENCRYPTION_KEY` и `BACKUP_STAMP_PATH`:

```powershell
.\.venv\Scripts\python.exe deploy\scripts\backup.py backup backups\surveys.dump.enc
.\.venv\Scripts\python.exe deploy\scripts\backup.py decrypt backups\surveys.dump.enc backups\surveys.dump
```

Репетиция на этой машине сделана прямым `pg_dump` базы `surveys` и `pg_restore` в пустую базу `surveys_restore`. В обеих базах 44 анкеты демоданных. Шифрование дампа скриптом на этой машине не выполнялось: команда читает ключ из `.env`. Файл `backups/surveys.dump` локальный и в git не входит. Метки `backups/LAST_SUCCESS` нет, поэтому внешний backup считается ненастроенным.

Восстановление на чистую базу:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" --dbname "postgresql://surveys@127.0.0.1:5433/surveys_restore" --no-owner backups\surveys.dump
```

После restore приложение должно смотреть на восстановленную базу только отдельным `DATABASE_URL`. Текущий образец и рабочий процесс смотрят на базу `saas` через `DATABASE_URL`, не на базу `surveys` с порта 5433.

## Данные и удаление

Сессии автора живут 7 суток и не продлеваются. Токен подтверждения email — 24 часа, токен сброса пароля — 30 минут. Сброс пароля удаляет все сессии. Форма респондента живёт 24 часа в подписанной cookie, отдельной от таблицы `sessions`.

Удаление опроса удаляет вопросы, варианты, анкеты и ответы. Удаление аккаунта требует повторный пароль и удаляет опросы владельца. Отдельного срока хранения ответов сверх жизни опроса нет.

## Наблюдение

Логи — JSON, без тел писем, токенов, паролей и адресов email. В путь запроса подставляется шаблон маршрута. `ops-check` смотрит очередь писем, heartbeat worker, метку backup, место и TLS. Webhook вызывается только если задан `ALERT_WEBHOOK_URL` и передан флаг `--notify`. Сейчас URL пустой, сообщения никуда не отправляются.

Нагрузка: `deploy/scripts/load_test.py`. Последний локальный прогон — `docs/load-test-report.md`. Это 200 запросов `GET /` с 20 потоками на Flask development server. Цели раздела 9 архитектуры этим прогоном не подтверждены.

## Релиз

1. Собрать образ из `Dockerfile`.
2. Применить миграции отдельной командой `flask --app wsgi db upgrade` до переключения трафика.
3. Запустить worker.
4. Проверить `/health/ready`.
5. Прогнать `pytest` на копии базы, не на рабочей.

CI в `.github/workflows/ci.yml` повторяет lint, миграцию чистой базы, тесты и сборку образа. На этой машине workflow не запускался.
