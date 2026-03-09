# Ops Quickstart

Короткий сценарий релиза: `pre -> deploy -> verify -> rollback`.

## 1. Pre-deploy

```bash
# 1) Проверка готовности (локально/в CI-окружении)
scripts/ops/readiness_check.sh --base-url http://localhost:8000

# 2) Снять backup перед релизом
scripts/ops/backup_db.sh --output-dir backups/pre_release
```

## 2. Deploy

```bash
# 1) Обновить код и зависимости
git pull
uv sync --extra dev

# 2) Применить миграции
uv run alembic upgrade head

# 3) Перезапустить API/worker/scheduler (по вашей схеме запуска)
```

## 3. Verify

```bash
# 1) Smoke-check
scripts/ops/smoke_check.sh

# 2) Проверка health
curl -sS http://localhost:8000/health
curl -sS http://localhost:8000/health/details
curl -sS http://localhost:8000/health/metrics
```

## 4. Rollback (если релиз неудачный)

```bash
# 1) Откатить приложение на предыдущую стабильную ревизию

# 2) При необходимости восстановить БД из backup
scripts/ops/restore_db.sh --file backups/pre_release/<backup>.dump --db-name agent_orchestrator

# 3) Повторить verify-этап
scripts/ops/smoke_check.sh
```

## Минимальный критерий успешного релиза

- smoke-check проходит;
- `/health/details` возвращает `status=ok`;
- новые `run` успешно переходят `ready -> running`;
- нет устойчивого роста 5xx и backlog очереди.
