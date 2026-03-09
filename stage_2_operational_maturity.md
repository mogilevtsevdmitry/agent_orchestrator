
# Stage 2 — Operational Maturity (Подробное техническое описание)

## Контекст

После завершения Sprint 1 система получает фундаментальную платформенную модель:

- Workspace
- Agent Registry
- Provider Registry
- Permission Profiles
- Run Detail

Однако система всё ещё остаётся **управляемой конфигурацией**, а не полноценной операционной системой для агентов.

Stage 2 превращает платформу в **Execution Platform**, где можно:

- управлять исполнением pipeline
- наблюдать выполнение
- управлять approvals
- анализировать результаты
- контролировать ресурсы
- работать с артефактами

Именно Stage 2 делает систему **операционно пригодной**.

---

# Цели Stage 2

Stage 2 должен добавить пять ключевых системных возможностей:

1. Step Execution Visibility
2. Artifact Management
3. Approval Workflows
4. Retry / Resume / Replan
5. Logs Explorer
6. Usage & Cost Tracking

---

# Epic 1 — Step Detail & Execution Visibility

## Проблема

Run показывает только общий статус, но не даёт полноценной картины выполнения.

Нужно видеть:

- какие шаги существуют
- какой шаг выполняется
- какой агент его выполняет
- какой input был передан
- какой output был получен

---

## Step Model

Добавляется сущность Step Execution.

### Поля Step

- id
- run_id
- step_order
- title
- description
- agent_id
- input_context
- output_summary
- status
- started_at
- finished_at
- retry_count
- validation_status
- failure_reason

---

## UI Step Visualization

### Step List

Каждый Run должен показывать список шагов:

Step | Agent | Status | Duration | Retries

---

### Step Detail

При клике на шаг отображается:

- Step Overview
- Agent
- Input Context
- Output Summary
- Artifacts
- Logs

---

# Epic 2 — Artifact Management

## Проблема

Агенты генерируют файлы:

- отчёты
- код
- json
- markdown
- изображения
- pdf

Но без системы хранения артефактов их невозможно анализировать.

---

## Artifact Model

### Поля

- id
- run_id
- step_id
- agent_id
- type
- path
- mime_type
- metadata_json
- created_at

---

## Artifact Storage

MVP варианты:

Filesystem или Object Storage (S3 / Supabase Storage / MinIO)

---

## UI Artifact Browser

Run Detail должен иметь вкладку Artifacts.

Поля:

- Name
- Step
- Type
- Size
- Created
- Download
- Preview

---

# Epic 3 — Approval Workflows

## Проблема

Некоторые действия агента должны требовать подтверждения:

- запись файлов
- публикация результатов
- выполнение shell команд

---

## Approval Model

### Поля

- id
- run_id
- step_id
- agent_id
- approval_type
- request_payload
- status
- created_at
- approved_at
- rejected_at

---

# Epic 4 — Retry / Resume / Replan

## Retry

Позволяет повторить текущий шаг.

POST /runs/:id/retry

---

## Resume

POST /runs/:id/resume

---

## Replan

POST /runs/:id/replan

---

# Epic 5 — Logs Explorer

## Log Model

- id
- run_id
- step_id
- agent_id
- level
- event_type
- message
- payload_json
- created_at

---

# Epic 6 — Usage & Cost Tracking

## Usage Model

- run_id
- step_id
- agent_id
- provider_id
- model
- prompt_tokens
- completion_tokens
- total_tokens
- estimated_cost

---

# Definition of Done

Stage 2 считается завершённым если:

- Run имеет шаги
- шаги имеют детали
- артефакты отображаются
- approvals работают
- retry/resume работают
- logs доступны
- usage tracking работает

---

# Результат Stage 2

После Stage 2 система превращается из

Agent Config Panel

в

Agent Execution Platform
