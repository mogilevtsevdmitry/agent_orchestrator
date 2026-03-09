# Sprint 1 — Подробное техническое описание

## Контекст

Sprint 1 нужен не для “косметического улучшения интерфейса”, а для перехода от демонстрационного UI к управляемой платформе оркестрации AI-агентов.  
Сейчас система уже имеет базовые страницы Dashboard, Agents, Runs, Approvals и Settings, но эти страницы ещё не образуют полноценную операционную модель.  
Поэтому Sprint 1 должен закрыть фундаментальные пробелы:

- ввести **workspace model** как верхний уровень изоляции и конфигурации;
- превратить страницу агента из карточки в **управляемую runtime-сущность**;
- выделить **provider registry** как независимый слой управления LLM-провайдерами;
- ввести **permission profiles** и заложить backend enforcement;
- превратить Runs из списка запусков в **execution center** с деталями по шагам, логам и артефактам.

Это фундамент. Без него любые следующие этапы — RAG, memory layer, approval risk engine, DAG, marketplace — будут строиться на слабом основании.

---

## Цель Sprint 1

Построить минимально достаточный платформенный слой, в котором:

1. система знает, **в каком workspace** работает;
2. агенты можно **не только обнаружить, но и полноценно настраивать**;
3. модели и провайдеры являются **отдельными управляемыми сущностями**;
4. права агентов описываются не произвольно, а через **структурированные permission profiles**;
5. каждый run можно анализировать как процесс исполнения, а не как одну строчку в таблице.

---

## Общий результат Sprint 1

По завершении Sprint 1 система должна уметь:

- хранить и редактировать рабочие пространства;
- привязывать агентов к workspace;
- задавать агенту рабочую директорию, модель, провайдера, параметры выполнения;
- задавать агенту профиль прав доступа;
- отображать run с шагами, статусами, логами и артефактами;
- обеспечивать в backend применение базовых permission-ограничений;
- быть готовой к следующему этапу — knowledge layer и RAG.

---

# Epic 1. Workspace Model

## Зачем нужен Workspace

Сейчас логика системы неявно предполагает один общий корень, где лежат все агенты и данные. Это удобно только на уровне прототипа.  
Как только появятся:

- несколько проектов;
- разные директории с агентами;
- отдельные хранилища знаний;
- разные индексы;
- разные правила безопасности;
- разные команды или среды;

одного глобального пути станет недостаточно.

Workspace — это верхний контейнер изоляции. Он определяет:

- где живут агенты;
- где лежат документы и артефакты;
- какие источники разрешены;
- какие политики применяются по умолчанию;
- какие провайдеры и knowledge sources доступны.

То есть workspace — это не “настройка пути”, а граница организационной и технической изоляции.

---

## Что должно входить в Workspace Model

### Основная сущность Workspace

Нужно ввести отдельную доменную сущность `Workspace`.

### Поля Workspace

Минимальный состав:

- `id`
- `name`
- `slug`
- `description`
- `status`
- `root_directory`
- `agents_directory`
- `documents_directory`
- `artifacts_directory`
- `logs_directory`
- `default_provider_id`
- `default_permission_profile_id`
- `created_at`
- `updated_at`

### Семантика полей

#### `root_directory`
Корневой путь workspace. Все остальные каталоги должны быть относительны ему либо явно проверяться на принадлежность этому корню.

#### `agents_directory`
Путь, в котором система ищет агентские директории, их конфиги и промпты.

#### `documents_directory`
Каталог для пользовательских и системных источников знаний, которые позже будут участвовать в RAG ingestion pipeline.

#### `artifacts_directory`
Папка для результатов run, outputs, generated files, reports, промежуточных артефактов.

#### `logs_directory`
Опциональный каталог для экспортируемых логов, если ты захочешь хранить часть логов в файловой системе дополнительно к БД.

#### `default_provider_id`
Провайдер по умолчанию для агентов этого workspace, если у агента не выбран свой.

#### `default_permission_profile_id`
Базовый профиль прав по умолчанию, если агент не имеет персонального.

---

## Поведение Workspace

### Создание workspace

Система должна позволять:

- создать workspace из UI;
- задать имя и описание;
- указать root path;
- указать поддиректории;
- проверить корректность путей;
- проверить доступность файловой системы;
- сохранить конфигурацию.

### Валидация путей

При сохранении workspace нужно проверять:

- существует ли root path;
- можно ли его читать;
- не выходят ли вложенные пути за пределы root;
- не пересекается ли workspace с запрещёнными системными путями;
- не конфликтует ли root_directory с уже существующим workspace.

### Сканирование workspace

После создания или обновления workspace система должна уметь:

- сканировать директорию агентов;
- находить допустимые агентские папки;
- регистрировать найденных агентов;
- помечать невалидные директории;
- обновлять metadata cache.

---

## UI для Workspace

### Где должен жить интерфейс

Внутри Settings нужно добавить секцию **Workspaces**.

### Что должно быть на странице Workspaces

#### Список workspace
Таблица или карточки со следующими полями:

- name
- status
- root path
- agents path
- documents path
- artifacts path
- agents count
- last scan time

#### Действия
- create workspace
- edit workspace
- activate/deactivate workspace
- scan workspace
- validate directories
- set default workspace

### Детальная страница workspace

Внутри детальной страницы:

#### Вкладка Overview
- имя
- описание
- статус
- активность
- количество агентов
- количество run
- last scan

#### Вкладка Paths
- root path
- agents path
- documents path
- artifacts path
- logs path

#### Вкладка Policies
- default provider
- default permission profile
- allowed providers
- future: knowledge access defaults

#### Вкладка Activity
- последние сканы
- ошибки валидации
- изменения структуры
- предупреждения

---

## Backend для Workspace

### API endpoints

Минимальный набор:

- `GET /workspaces`
- `POST /workspaces`
- `GET /workspaces/:id`
- `PATCH /workspaces/:id`
- `POST /workspaces/:id/scan`
- `POST /workspaces/:id/validate`
- `POST /workspaces/:id/set-default`

### Бизнес-правила

1. Только один workspace может быть default.
2. Workspace нельзя удалить, если к нему привязаны агенты или незавершённые runs, без явного подтверждения.
3. Все файловые операции агента должны проверять принадлежность пути разрешённому workspace.
4. Root path должен быть канонизирован и нормализован до сохранения.

---

## База данных Workspace

Нужна таблица `workspaces`:

- id
- name
- slug
- description
- status
- root_directory
- agents_directory
- documents_directory
- artifacts_directory
- logs_directory
- default_provider_id
- default_permission_profile_id
- is_default
- created_at
- updated_at

---

## Acceptance Criteria по Workspace

Sprint 1 считается выполненным по этому пункту, если:

- можно создать минимум один workspace;
- можно задать корневую и служебные директории;
- система умеет провалидировать пути;
- агенты могут быть связаны с workspace;
- система умеет сканировать workspace и обновлять список агентов;
- все пути, связанные с агентами и run, проверяются в рамках workspace.

---

# Epic 2. Agent Detail / Agent Edit

## Зачем нужен полноценный Agent Detail

Сейчас агент в UI выглядит как карточка. Этого достаточно, чтобы показать, что агент “существует”, но недостаточно, чтобы им управлять.  
В платформенной модели агент — это не папка и не просто system prompt. Это комбинация:

- идентичности;
- настроек модели;
- ограничений;
- рабочего окружения;
- прав доступа;
- инструментов;
- истории исполнения;
- знаний.

Sprint 1 не должен сразу делать весь этот уровень полностью, но обязан заложить его структуру.

---

## Что должно стать сущностью Agent

### Поля Agent

Минимальный состав для Sprint 1:

- `id`
- `workspace_id`
- `name`
- `slug`
- `description`
- `role`
- `status`
- `working_directory`
- `system_prompt`
- `provider_id`
- `model_name`
- `temperature`
- `max_tokens`
- `enabled`
- `permission_profile_id`
- `tags`
- `version`
- `created_at`
- `updated_at`

---

## Как понимать поля агента

### `working_directory`
Рабочая директория конкретного агента. Она не обязана совпадать с `agents_directory`.  
Это путь, в рамках которого агент читает и, если разрешено, пишет файлы.

### `system_prompt`
Основной системный промпт, который можно:
- загрузить из файла;
- отредактировать в UI;
- сохранить обратно в БД и/или на диск;
- позже версионировать.

### `provider_id` и `model_name`
Агент должен использовать не “какую-то модель”, а конкретную связку провайдер + модель.

### `permission_profile_id`
Агент не должен сам по себе получать права. Он должен быть привязан к профильной политике.

### `version`
Нужна хотя бы базовая версия конфигурации агента, чтобы потом можно было версионировать prompt/config/runtime changes.

---

## UI: страница Agents

### 1. Agents List

Текущий список нужно расширить.

#### Колонки / элементы карточки
- name
- role
- status
- workspace
- provider / model
- prompt source
- permission profile
- last run
- success rate placeholder
- version

#### Фильтры
- by workspace
- by status
- by provider
- by permission profile
- by tag

#### Действия
- view
- edit
- enable / disable
- rescan
- duplicate
- archive

---

## UI: Agent Detail Page

Нужна полноценная страница агента с вкладками.

### Вкладка Overview

Должна показывать:

- имя агента
- роль
- описание
- workspace
- статус
- working directory
- provider / model
- permission profile
- enabled/disabled
- версия
- дата последнего изменения

### Вкладка Prompt

Должна содержать:

- редактор system prompt
- индикатор источника prompt:
  - loaded from file
  - overridden in UI
- кнопки:
  - save
  - reset from file
  - export
- preview rendered prompt metadata

На Sprint 1 достаточно простого редактора без diff/version history, но структура должна предполагать развитие.

### Вкладка Model

Должна содержать:

- выбранный provider
- model name
- temperature
- max tokens
- future placeholders:
  - top_p
  - frequency penalty
  - reasoning mode
  - fallback provider

Важно: если выбран provider, система должна валидировать допустимость выбранной модели для этого provider.

### Вкладка Permissions

Должна содержать:

- текущий permission profile
- краткое описание доступов
- список разрешённых директорий
- read/write режим
- network policy summary
- shell policy summary
- tool policy summary

На Sprint 1 можно сделать read-only детальный вывод + выбор profile.  
Тонкая настройка policy может быть на следующем этапе, но уже сейчас UI должен показывать, чем агент реально ограничен.

### Вкладка Runs

Нужен список последних запусков агента:

- run id
- task
- status
- started at
- duration
- last step
- outcome

Это даст понимание реальной работы агента.

### Вкладка Logs

Минимально:
- последние ошибки;
- важные события;
- prompt/load/update events;
- execution failures.

---

## Форма Create / Edit Agent

### Что пользователь должен иметь возможность менять

- name
- description
- role
- workspace
- working directory
- system prompt
- provider
- model
- temperature
- max tokens
- enabled
- permission profile
- tags

### Что нельзя оставлять без валидации

#### Workspace
Должен существовать.

#### Working directory
Должна быть:
- либо внутри workspace root;
- либо явно разрешена policy/allowed paths.

#### Provider
Должен быть активным и доступным.

#### Model
Должна существовать в выбранном provider registry.

#### Temperature
Число в допустимых границах.

#### Max tokens
Целое число в допустимых границах.

#### Permission profile
Должен существовать.

---

## Поведение при scan directory

Кнопка Scan Directory не должна просто “читать папки”.  
Она должна:

1. брать активный workspace;
2. искать потенциальных агентов;
3. валидировать наличие обязательных файлов;
4. если агент уже зарегистрирован — обновлять metadata;
5. если новый — создавать draft registration;
6. если структура невалидна — выводить ошибки.

То есть scan — это **процесс регистрации**, а не только чтение файловой системы.

---

## Backend для Agent Management

### API endpoints

Минимально:

- `GET /agents`
- `POST /agents`
- `GET /agents/:id`
- `PATCH /agents/:id`
- `POST /agents/:id/enable`
- `POST /agents/:id/disable`
- `POST /agents/:id/rescan`
- `GET /agents/:id/runs`
- `GET /agents/:id/logs`

### Важные backend-правила

1. Агент не может быть активирован без provider и permission profile.
2. Агент не может иметь working directory вне допустимого scope.
3. Агент без system prompt может существовать только в draft/invalid состоянии.
4. Все изменения агента должны логироваться как audit event.
5. При изменении model/provider runtime-связки должны обновляться атомарно.

---

## База данных для Agent

Таблица `agents` должна включать:

- id
- workspace_id
- name
- slug
- description
- role
- status
- working_directory
- system_prompt
- prompt_source
- provider_id
- model_name
- temperature
- max_tokens
- permission_profile_id
- tags_json
- version
- enabled
- created_at
- updated_at

---

## Acceptance Criteria по Agent Management

Условие выполнения Sprint 1:

- можно открыть отдельную страницу агента;
- можно редактировать основные параметры агента;
- можно менять provider/model;
- можно менять permission profile;
- можно задавать working directory;
- система валидирует критичные поля;
- изменения сохраняются и отображаются в UI;
- агент можно включать и выключать;
- есть список последних run и базовых логов агента.

---

# Epic 3. Provider Registry

## Зачем нужен отдельный Provider Registry

Если провайдеры останутся “параметрами в агенте”, система быстро потеряет управляемость.  
Провайдеры должны стать отдельными объектами платформы, потому что у них есть:

- настройки подключения;
- health state;
- лимиты;
- список моделей;
- статусы доступности;
- fallback-логика;
- стоимость и usage semantics.

Provider Registry нужен, чтобы:

- централизованно управлять интеграциями;
- переиспользовать провайдеры между агентами;
- контролировать health;
- в будущем учитывать rate limits и costs.

---

## Сущность Provider

Минимальные поля:

- `id`
- `name`
- `slug`
- `type`
- `base_url`
- `auth_mode`
- `api_key_ref`
- `status`
- `is_default`
- `enabled`
- `health_status`
- `supported_models`
- `created_at`
- `updated_at`

### Примеры type
- openai
- anthropic
- openrouter
- ollama
- custom

---

## Что должно уметь Provider Registry в Sprint 1

### 1. Хранить провайдеры
Можно добавить несколько провайдеров и выбрать активный.

### 2. Хранить доступные модели
Даже если список задаётся вручную, он должен быть централизован.

### 3. Проверять доступность
Нужна кнопка “Test connection”.

### 4. Давать провайдеры в выпадающий список агенту
Agent form должна выбирать provider только из registry.

### 5. Давать health summary в Settings и Dashboard
Чтобы видеть, какой provider доступен, а какой нет.

---

## UI для Providers

### Где должен жить интерфейс

В Settings добавить секцию **Providers** или отдельную страницу Providers.

### Страница Providers должна показывать

- name
- type
- base url
- enabled
- health status
- default flag
- models count
- last checked at

### Действия

- create provider
- edit provider
- disable provider
- test connection
- set default
- manage models

---

## Provider Detail Page

### Вкладка Overview
- имя
- тип
- статус
- base url
- enabled
- default
- health

### Вкладка Auth
- режим авторизации
- секретный ключ через reference
- masked preview
- update secret

### Вкладка Models
- список моделей
- enabled / disabled
- model aliases
- default model
- metadata placeholder

### Вкладка Health
- last successful check
- last error
- health history placeholder

---

## Backend для Providers

### API endpoints

- `GET /providers`
- `POST /providers`
- `GET /providers/:id`
- `PATCH /providers/:id`
- `POST /providers/:id/test`
- `POST /providers/:id/enable`
- `POST /providers/:id/disable`
- `POST /providers/:id/set-default`
- `GET /providers/:id/models`
- `PATCH /providers/:id/models`

---

## Бизнес-правила Provider Registry

1. Только один provider может быть default глобально или в рамках workspace policy.
2. Отключённый provider нельзя назначить агенту.
3. Если provider удалён или недоступен, агент ссылающийся на него должен перейти в warning/degraded state.
4. Секреты нельзя хранить в открытом виде в UI.
5. Provider должен иметь минимальный health-check контракт.

---

## Data model для Providers

Таблица `providers`:

- id
- name
- slug
- type
- base_url
- auth_mode
- api_key_ref
- enabled
- is_default
- health_status
- last_health_check_at
- last_health_error
- created_at
- updated_at

Таблица `provider_models`:

- id
- provider_id
- model_name
- enabled
- is_default
- metadata_json
- created_at
- updated_at

---

## Acceptance Criteria по Provider Registry

Sprint 1 выполнен по этому блоку, если:

- можно создавать и редактировать провайдеров;
- можно хранить список моделей провайдера;
- агент может выбирать провайдера только из registry;
- есть health-check;
- в UI видно состояние провайдера;
- провайдер можно назначать как default.

---

# Epic 4. Permission Profiles

## Зачем нужны Permission Profiles

Это один из самых критичных блоков всего проекта.  
Как только агент получает:

- доступ к файлам;
- рабочую директорию;
- возможность записи;
- network;
- shell;
- tools;

без permission layer система становится опасной и непредсказуемой.

Главный принцип:  
**права не должны задаваться случайным JSON у агента.**  
Они должны быть вынесены в управляемые профили.

---

## Что такое Permission Profile

Это предопределённый или кастомный набор правил, который определяет, что агенту разрешено делать.

Пример профилей:

- read-only agent
- workspace-reader
- artifact-writer
- restricted-network-agent
- local-executor
- approval-required-writer

На Sprint 1 нужна не вся сложность policy engine, а базовая работающая модель.

---

## Структура Permission Profile

Минимальные поля:

- `id`
- `name`
- `slug`
- `description`
- `file_read_scope`
- `file_write_scope`
- `allowed_directories`
- `network_access_mode`
- `allowed_domains`
- `shell_access`
- `tool_access_mode`
- `allowed_tools`
- `requires_approval_for_write`
- `requires_approval_for_network`
- `enabled`
- `created_at`
- `updated_at`

---

## Семантика полей

### `file_read_scope`
Варианты:
- none
- workspace_only
- allowed_directories_only
- unrestricted_future_disabled_for_now

### `file_write_scope`
Варианты:
- none
- artifacts_only
- allowed_directories_only

### `allowed_directories`
Список директорий, в которых разрешены чтение/запись в соответствии с профилем.

### `network_access_mode`
Варианты:
- denied
- whitelist_only

### `allowed_domains`
Список разрешённых доменов, если выбран whitelist режим.

### `shell_access`
На Sprint 1 лучше сделать boolean, но в будущем перевести в policy levels.

### `tool_access_mode`
Варианты:
- none
- whitelist_only

### `allowed_tools`
Список инструментов, которые агент может вызывать.

### `requires_approval_for_write`
Если true, агент может инициировать действие записи только через approval gate.

---

## UI для Permission Profiles

### Где разместить
В Settings добавить секцию **Permissions**.

### Страница списка профилей
Показывает:

- name
- description
- read scope
- write scope
- network mode
- shell access
- tools mode
- enabled

### Действия
- create profile
- edit profile
- duplicate profile
- disable profile

---

## Детальная форма Permission Profile

Поля с группировкой:

### File Access
- read scope
- write scope
- allowed directories

### Network
- access mode
- allowed domains

### Shell
- shell allowed

### Tools
- tools mode
- allowed tools

### Approvals
- requires approval for write
- requires approval for network

---

## Backend enforcement

Это ключевой момент: UI без enforcement бесполезен.

Sprint 1 должен включать минимальный backend policy enforcement:

### Для файлов
Перед любой файловой операцией backend обязан проверить:

- есть ли у агента permission profile;
- разрешён ли read/write тип операции;
- входит ли путь в допустимый scope;
- не происходит ли path traversal;
- не выходит ли путь за workspace root.

### Для network
Если network disabled — любые сетевые вызовы блокируются.

### Для shell / tools
Даже если UI только хранит настройки, runtime layer должен уметь отклонить запрещённый tool/shell вызов.

---

## API для Permission Profiles

- `GET /permission-profiles`
- `POST /permission-profiles`
- `GET /permission-profiles/:id`
- `PATCH /permission-profiles/:id`
- `POST /permission-profiles/:id/enable`
- `POST /permission-profiles/:id/disable`

---

## Таблица БД Permission Profiles

- id
- name
- slug
- description
- file_read_scope
- file_write_scope
- allowed_directories_json
- network_access_mode
- allowed_domains_json
- shell_access
- tool_access_mode
- allowed_tools_json
- requires_approval_for_write
- requires_approval_for_network
- enabled
- created_at
- updated_at

---

## Acceptance Criteria по Permission Profiles

Sprint 1 выполнен по этому пункту, если:

- можно создать и редактировать permission profile;
- агент может быть привязан к конкретному профилю;
- UI показывает активные ограничения агента;
- backend отклоняет файловые операции вне допустимого scope;
- backend отклоняет запрещённые network/tool действия;
- профиль прав реально влияет на выполнение, а не просто хранится в таблице.

---

# Epic 5. Run Detail with Steps / Logs / Artifacts

## Зачем нужен Run Detail

Сейчас Runs выглядят как список с task и status. Для платформы orchestration этого недостаточно.  
Run должен стать основным объектом мониторинга выполнения.

Нужно видеть:

- какой pipeline был создан;
- на каком шаге система находится;
- какой агент работает;
- почему run paused/failed;
- какие логи были собраны;
- какие артефакты созданы.

Без этого ты не сможешь:
- нормально отлаживать pipelines;
- анализировать ошибки;
- внедрять approvals;
- диагностировать rate limits;
- улучшать planner и runner.

---

## Что должен содержать Run Detail Page

### Вкладка Overview

Показывать:

- run id
- task
- status
- workspace
- pipeline id
- created at
- started at
- finished at
- duration
- current step
- current agent
- blocked reason
- resume_at
- retry count

### Вкладка Steps

Нужен список шагов run с деталями.

Для каждого шага:

- order
- title
- assigned agent
- status
- started at
- finished at
- duration
- retry count
- validation status
- output summary

### Вкладка Logs

Лог-эксплорер, хотя бы минимальный.

Отображать:

- timestamp
- level
- event_type
- step
- agent
- message

Фильтры:
- by level
- by step
- by event_type

### Вкладка Artifacts

Показывать все артефакты run:

- file name
- artifact type
- step
- created at
- size placeholder
- download / preview action

На Sprint 1 достаточно markdown/text/json preview.

---

## Step Detail

Очень желательно добавить раскрытие шага или отдельную страницу step detail.

### Что показывать
- step title
- agent
- input summary
- status
- started / finished
- retries
- output summary
- produced artifacts
- relevant logs
- failure reason
- rate limit info if applicable

---

## Действия на Run Detail

На Sprint 1 нужны как минимум:

- resume run
- cancel run
- retry current step
- refresh
- open artifacts
- view logs

Если часть действий ещё не реализована на backend, UI всё равно стоит спроектировать под них.

---

## Backend для Run Detail

### API endpoints

- `GET /runs`
- `POST /runs`
- `GET /runs/:id`
- `GET /runs/:id/steps`
- `GET /runs/:id/logs`
- `GET /runs/:id/artifacts`
- `POST /runs/:id/resume`
- `POST /runs/:id/cancel`
- `POST /runs/:id/retry-current-step`

### Data loading

Важно разделить загрузку:
- summary отдельно;
- steps отдельно;
- logs отдельно;
- artifacts отдельно.

Иначе страница начнёт тормозить при росте run history.

---

## База данных для Run detail

Таблица `runs`:
- id
- workspace_id
- task
- status
- pipeline_id
- current_step_order
- current_agent_id
- blocked_reason
- retry_count
- resume_at
- created_at
- started_at
- finished_at
- updated_at

Таблица `run_steps` или `pipeline_steps`:
- id
- run_id
- step_order
- title
- agent_id
- status
- started_at
- finished_at
- duration_ms
- retry_count
- validation_status
- output_summary
- failure_reason

Таблица `artifacts`:
- id
- run_id
- step_id
- agent_id
- type
- path
- mime_type
- metadata_json
- created_at

Таблица `log_events`:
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

## UX-требования к Run Detail

1. Пользователь должен понять текущее состояние run за несколько секунд.
2. Должно быть видно, какой шаг активен и почему следующий не стартовал.
3. Если шаг упал — должна быть видна причина.
4. Если run paused по rate limit — это должно быть явно видно.
5. Артефакты должны быть доступны без похода в файловую систему.

---

## Acceptance Criteria по Run Detail

Sprint 1 выполнен по этому блоку, если:

- можно открыть детальную страницу run;
- видно overview, steps, logs и artifacts;
- шаги имеют отдельные статусы и метаданные;
- ошибки и paused states видимы;
- артефакты доступны к просмотру;
- действия resume/cancel/retry предусмотрены на UI и частично или полностью поддержаны backend.

---

# Техническая реализация Sprint 1

## Backend Modules

Sprint 1 должен включать следующие backend-модули:

### 1. Workspace Module
- CRUD workspace
- validation
- scanning

### 2. Agents Module
- CRUD agents
- agent detail
- agent edit
- agent logs
- agent runs

### 3. Providers Module
- CRUD providers
- provider models
- health-check

### 4. Permission Profiles Module
- CRUD permission profiles
- policy validation
- enforcement hooks

### 5. Runs Module
- run detail
- steps
- logs
- artifacts
- basic actions

---

## Frontend Modules

### 1. Workspaces UI
- list
- detail
- edit modal/page

### 2. Agents UI
- list filters
- detail tabs
- edit form

### 3. Providers UI
- list
- detail
- edit

### 4. Permission Profiles UI
- list
- detail
- edit

### 5. Runs UI
- run detail
- step list
- logs tab
- artifacts tab

---

## Migration / Data evolution

Sprint 1 должен включать миграции БД для:

- workspaces
- providers
- provider_models
- permission_profiles
- agents extended schema
- runs extended schema
- artifacts
- log_events

Если часть таблиц уже есть — нужно сделать schema evolution, а не ручные хаки.

---

## Нефункциональные требования Sprint 1

### Надёжность
- все критичные обновления конфигурации должны быть атомарными;
- агент не должен попадать в enabled state при невалидной конфигурации;
- provider и permission profile должны валидироваться до сохранения.

### Безопасность
- пути нормализуются;
- path traversal блокируется;
- секреты провайдеров маскируются;
- policy enforcement работает в backend, а не только в UI.

### Наблюдаемость
- все изменения конфигураций логируются;
- ошибки валидации сохраняются;
- health checks провайдеров фиксируются.

### Расширяемость
- поля и UI должны закладывать будущие разделы Knowledge, Tools, Versioning, Cost, Memory.

---

# Рекомендуемая последовательность внутри Sprint 1

## Шаг 1. Workspace foundation
Сначала внедрить workspace model, потому что она определит контекст для всех остальных сущностей.

## Шаг 2. Provider registry
Потом выделить providers, потому что агент не должен хранить интеграции произвольно.

## Шаг 3. Permission profiles
Далее ввести профили прав, чтобы agent edit уже строился поверх ограничений.

## Шаг 4. Agent detail/edit
После этого делать детальную конфигурацию агентов.

## Шаг 5. Run detail
Затем разворачивать execution center и детальный просмотр run.

Такой порядок уменьшает техдолг и снижает риск переделок.

---

# Риски Sprint 1

## 1. Попытка сделать слишком много визуально и слишком мало доменно
Если сделать красивые формы, но не закрепить backend rules, получится иллюзия управления.

## 2. Отсутствие policy enforcement
Это самый опасный риск. Нельзя откладывать enforcement на “потом”.

## 3. Смешивание workspace и agent scope
Это создаст путаницу в путях, правах и RAG-источниках.

## 4. Провайдеры как строки вместо registry
Потом придётся делать painful migration.

## 5. Run detail без step-level model
Тогда не получится нормально строить approvals и DAG позже.

---

# Definition of Done для Sprint 1

Sprint 1 считается завершённым, если одновременно выполнены все условия:

1. В системе существует сущность workspace с CRUD и валидацией путей.
2. Агенты привязаны к workspace и имеют working directory.
3. Существует provider registry с моделями и health-check.
4. Существует permission profile registry.
5. Права агента применяются на backend при файловых и runtime-операциях.
6. Агент имеет полноценную detail/edit страницу.
7. Run имеет detail страницу с шагами, логами и артефактами.
8. Все новые сущности отражены в БД и API.
9. UI и backend используют одну и ту же доменную модель.
10. Платформа готова к Sprint 2, где начнётся knowledge layer и RAG.

---

# Что Sprint 1 даёт бизнесу и архитектуре

## MVP-ценность
Sprint 1 превращает интерфейс из демонстрации в рабочую админку платформы.

## Архитектурная ценность
После Sprint 1 у тебя появится реальный фундамент для:

- knowledge layer;
- ingestion pipeline;
- retrieval profiles;
- approvals;
- billing;
- multi-workspace;
- multi-tenant;
- marketplace агентов.

## ROI
Самый высокий ROI в Sprint 1 даёт не одна отдельная фича, а то, что ты создаёшь **управляемую платформенную основу**, на которую потом можно безопасно насаживать RAG, automation и monetization.
