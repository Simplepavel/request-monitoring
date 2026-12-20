# Запуск проекта

Запустите Docker Desktop и откройте терминал в папке с `docker-compose.yml`. Если файл `.env` уже настроен, весь проект запускается одной командой.

```bash
docker compose up -d --build
```

Откройте [http://127.0.0.1:5001](http://127.0.0.1:5001) и зарегистрируйтесь. При первом запуске сборка может занять несколько минут.

## Первый запуск

**1. Скачайте проект.** Если он уже открыт, переходите к шагу 2.

```bash
git clone https://github.com/Simplepavel/request-monitoring.git
cd request-monitoring
```

**2. Настройте `.env`.** Если файла еще нет, скопируйте шаблон.

```bash
test -f .env || cp .env.example .env
```

В новой копии замените значения `POSTGRES_PASSWORD`, `JWT_SECRET` и `FLASK_SECRET_KEY`. Для каждого выполните `openssl rand -hex 32` и вставьте полученную строку после знака `=`. Если база уже создана, сохраните ее пароль.

Проверьте в `.env` следующие строки, чтобы сайт открылся по адресу из инструкции.

```dotenv
POSTGRES_PORT=5433
FRONTEND_PORT=5001
FRONTEND_ORIGIN=http://127.0.0.1:5001
API_PORT=8080
PRIORITY_PORT=8091
```

Для автоматической оценки приоритета укажите `LLM_API_KEY`. Без ключа заявки принимаются с предварительным приоритетом 3.

**3. Запустите проект** командой `docker compose up -d --build`. Docker запустит PostgreSQL, применит миграции, заполнит справочники и запустит Go API, сервис приоритизации и сайт. Устанавливать Go, Python и C++ отдельно не нужно.

## Как проверить запуск

```bash
docker compose ps -a
```

У `postgres` должен быть статус `healthy`, у `frontend`, `go-api` и `priority-service` — `Up`. Статус `Exited (0)` у `migrations` означает, что миграции завершились успешно.

## Как остановить проект

```bash
docker compose down
```

Данные сохранятся. Для повторного запуска используйте команду в начале инструкции.

## Дополнительно

<details>
<summary>Как назначить первого суперадминистратора</summary>

Зарегистрируйтесь на сайте. Замените `super@example.test` на почту зарегистрированного пользователя и выполните команду один раз для новой базы.

```bash
docker compose exec -T -e SUPER_ADMIN_EMAIL=super@example.test go-api /usr/local/bin/bootstrap-super-admin
```

Войдите заново и откройте профиль. Суперадминистратор назначает администраторов общежитий, а они назначают исполнителей.

</details>

<details>
<summary>Миграции и начальные данные</summary>

| Файл в корне репозитория или подкаталоге | Результат |
|---|---|
| `docker-compose.yml` | Создание сети, именованного тома PostgreSQL и контейнеров. Мигратор ждет готовности БД. Go API ждет успешного завершения миграций |
| `migrations/000001_init.up.sql` | Таблицы, ключи, индексы, начальные роли, общежития, специальности, состояния и переходы |
| `migrations/000002_ticket_priority_reason.up.sql` | Диапазон 1–4, начальная оценка 3, поле причины |
| `migrations/000003_ticket_workflow.up.sql` | Фоновая оценка, защита от дубля отправки, отмена и новые переходы |
| `migrations/000004_admin_assignment_history.up.sql` | Журнал назначений администраторов и индекс по времени |
| `go-api/Dockerfile`, `cpp-service/Dockerfile`, `frontend/Dockerfile` | Сборка API и команды начальной настройки, сервиса приоритета, Flask с Gunicorn |

```bash
docker compose exec -T postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
TABLE schema_migrations;
SELECT (SELECT count(*) FROM roles) AS roles,
       (SELECT count(*) FROM dormitories) AS dormitories,
       (SELECT count(*) FROM positions) AS positions,
       (SELECT count(*) FROM ticket_statuses) AS statuses,
       (SELECT count(*) FROM status_transitions) AS transitions;
SQL
```

Для новой базы ожидаются версия 4, `dirty = false` и соответственно 4 роли, 10 общежитий, 3 специальности, 7 состояний, 13 переходов

</details>

<details>
<summary>Как проверить заявки и историю в PostgreSQL</summary>

Эти запросы только читают данные. Последний вывод показывает до 20 последних событий с именами статусов.

```bash
docker compose exec -T postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT t.id, d.number, p.name, s.name AS status, t.assignee_id,
       t.priority, t.priority_state, t.finished_at
FROM tickets t
JOIN dormitories d ON d.id = t.dormitory_id
JOIN positions p ON p.id = t.position_id
JOIN ticket_statuses s ON s.id = t.status_id
ORDER BY t.id DESC LIMIT 20;

SELECT h.ticket_id, a.name AS old_status, b.name AS new_status,
       h.changed_by, h.changed_at
FROM ticket_status_history h
LEFT JOIN ticket_statuses a ON a.id = h.from_status_id
JOIN ticket_statuses b ON b.id = h.to_status_id
ORDER BY h.changed_at DESC, h.id DESC LIMIT 20;
SQL
```

</details>

