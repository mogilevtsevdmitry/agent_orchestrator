# Stage 3 — Knowledge Layer + RAG Platform (Подробное техническое описание)

## Контекст

После завершения Stage 1 и Stage 2 платформа получает два критически важных слоя:

### Stage 1 дал фундамент управления
- Workspace model
- Agent Registry
- Provider Registry
- Permission Profiles
- Run Detail

### Stage 2 дал операционный слой исполнения
- Step visibility
- Artifacts
- Approvals
- Retry / Resume / Replan
- Logs Explorer
- Usage & Cost Tracking

Но система всё ещё не умеет качественно работать со знаниями. Даже если агент хорошо настроен, ограничен правами и управляется через execution platform, без управляемого knowledge layer он остаётся слабо контекстным, зависит от короткого prompt context и быстро упирается в потолок качества.

Именно поэтому Stage 3 должен ввести **Knowledge Layer + RAG Platform**.

Это не “добавить поиск по документам”. Это построить **полноценную инфраструктуру знаний**, где:

- источники данных управляются как сущности;
- документы проходят ingestion pipeline;
- контент нормализуется, режется на chunks и индексируется;
- embeddings хранятся в vector store;
- retrieval контролируется через policy и scope;
- context builder собирает безопасный и полезный контекст для агента;
- всё это наблюдаемо, переиндексируемо и масштабируемо.

---

# Цель Stage 3

Построить в платформе полноценный слой работы со знаниями, чтобы:

1. агенты получали контекст не только из prompt, но и из структурированного knowledge layer;
2. документы, заметки, репозитории и файлы могли быть проиндексированы и переиспользованы;
3. retrieval был управляемым, объяснимым и ограниченным политиками доступа;
4. можно было безопасно и эффективно внедрить Supabase / pgvector или другой vector backend;
5. база знаний стала платформенной возможностью, а не локальной импровизацией.

---

# Что Stage 3 должен дать системе

После завершения Stage 3 платформа должна уметь:

- подключать и хранить источники знаний;
- запускать ingestion jobs;
- определять изменения в источниках;
- парсить документы разных типов;
- нормализовать контент;
- выполнять chunking по профилям;
- строить embeddings;
- сохранять chunks и embeddings;
- выполнять retrieval под конкретный workspace / agent / step;
- логировать retrieval и usage контекста;
- собирать context package перед вызовом агента;
- управлять knowledge profiles на уровне агентов.

---

# Архитектурная идея Stage 3

Нужно ввести 6 отдельных подсистем:

1. **Knowledge Sources Registry**
2. **Ingestion Pipeline**
3. **Document Processing Layer**
4. **Vector / Metadata Storage**
5. **Retrieval Layer**
6. **Context Builder**

Это важно. Если смешать все эти части в одну “фичу поиска”, система станет хрупкой, неуправляемой и плохо масштабируемой.

---

# Epic 1 — Knowledge Sources Registry

## Проблема

Сейчас платформа не имеет явной модели для источников знаний. Файлы, папки, markdown-заметки, pdf, репозитории или URL пока существуют только как внешняя реальность, но не как сущности платформы.

Без этого невозможно:

- управлять областью индексации;
- видеть, что проиндексировано;
- переиндексировать изменения;
- ограничивать доступ;
- связывать агентов с knowledge source;
- строить retrieval audit trail.

---

## Что такое Knowledge Source

Knowledge Source — это управляемый источник данных, который можно:

- подключить;
- провалидировать;
- просканировать;
- обработать;
- индексировать;
- переиндексировать;
- ограничить политиками доступа.

---

## Типы Knowledge Source

На Stage 3 нужно предусмотреть следующие типы:

### 1. Local Directory
Папка внутри workspace или разрешённого scope.

Примеры:
- Obsidian vault folder
- docs/
- specs/
- knowledge/
- notes/

### 2. Local Files
Одиночные файлы:
- `.md`
- `.txt`
- `.json`
- `.pdf`
- `.docx`
- `.csv`

### 3. Git Repository
Локальный clone или удалённый репозиторий, если в будущем разрешён доступ.

### 4. URLs / Web Pages
Для Stage 3 можно сделать как future-ready модель, но не обязательно полноценно реализовать сразу.

### 5. Structured Data
Таблицы / rows / exports из базы данных.

### 6. Generated Artifacts
Артефакты, созданные самой платформой:
- markdown reports
- generated specs
- output summaries
- run artifacts

Это особенно важно, потому что платформа должна со временем уметь использовать **собственные результаты как knowledge source**.

---

## Сущность Knowledge Source

### Поля

- `id`
- `workspace_id`
- `name`
- `slug`
- `type`
- `status`
- `root_path`
- `source_uri`
- `description`
- `is_enabled`
- `sync_mode`
- `last_scanned_at`
- `last_indexed_at`
- `last_error`
- `content_policy_id`
- `created_at`
- `updated_at`

---

## Семантика полей

### `type`
Тип источника:
- local_directory
- local_file
- git_repo
- web_source
- database_export
- artifact_source

### `status`
Текущее состояние:
- draft
- valid
- invalid
- indexing
- indexed
- error
- disabled

### `sync_mode`
Как источник должен обновляться:
- manual
- on_scan
- scheduled
- event_driven_future

### `content_policy_id`
Связь с политикой обработки контента:
- что индексировать
- что исключать
- какие расширения разрешены
- какие файлы пропускать
- max file size
- hidden files allowed or not

---

## UI: Knowledge Sources

Нужно добавить новый раздел в sidebar:

- Knowledge
  - Sources
  - Index Jobs
  - Retrieval Logs
  - Profiles
  - Settings

### Страница Sources

Должна показывать таблицу:

- source name
- type
- workspace
- status
- sync mode
- indexed docs count
- chunks count
- last scanned
- last indexed
- last error

### Действия

- add source
- edit source
- validate source
- scan source
- start indexing
- disable source
- view documents
- view chunks

---

## Форма Create / Edit Source

Поля:

- name
- type
- workspace
- path / URI
- description
- sync mode
- include patterns
- exclude patterns
- file type allowlist
- max file size
- hidden files policy
- enabled

---

## Бизнес-правила Knowledge Sources

1. Source должен принадлежать одному workspace.
2. Source не может выходить за пределы разрешённого directory scope.
3. Отключённый source не участвует в indexing и retrieval.
4. Source должен проходить validation перед indexing.
5. Source может иметь частичную ошибку, но не должен ломать весь pipeline ingestion.

---

## Acceptance Criteria по Knowledge Sources Registry

Stage 3 выполнен по этому блоку, если:

- можно создать источник знаний;
- можно валидировать источник;
- можно запустить scan/index для источника;
- источник связан с workspace;
- состояние источника отображается в UI;
- ошибки источника сохраняются и видимы.

---

# Epic 2 — Ingestion Pipeline

## Проблема

Если просто взять директорию и положить её в vector DB, ничего качественного не получится. Нужен отдельный ingestion pipeline, который отвечает за перевод сырых данных в индексируемое знание.

---

## Задачи Ingestion Pipeline

Ingestion должен уметь:

1. находить документы;
2. понимать, изменились ли они;
3. парсить содержимое;
4. нормализовать текст;
5. резать на chunks;
6. enrich metadata;
7. строить embeddings;
8. сохранять chunks и embeddings;
9. логировать результат;
10. уметь повторять обработку.

---

## Стадии Ingestion Pipeline

### Stage A — Discovery
Сканирование источника и обнаружение документов.

Что делается:
- рекурсивный обход директорий;
- фильтрация по include/exclude;
- фильтрация по типам файлов;
- вычисление checksum / hash;
- сравнение с предыдущим состоянием.

### Stage B — Change Detection
Определение, что изменилось.

Статусы документа:
- new
- updated
- unchanged
- deleted
- skipped

Важно: не нужно переиндексировать весь source при каждом запуске.

### Stage C — Parsing
Извлечение текста и структуры.

Поддержка на Stage 3:
- markdown
- txt
- json
- csv basic
- pdf basic text extraction
- docx basic extraction

### Stage D — Normalization
Очистка и нормализация контента:
- удаление мусорных символов;
- унификация переносов;
- нормализация пробелов;
- сохранение заголовков;
- фиксация section hierarchy;
- отделение code blocks.

### Stage E — Chunking
Разбиение документа на логические части.

### Stage F — Embedding
Построение embeddings для chunks.

### Stage G — Storage
Сохранение:
- source metadata
- document metadata
- chunks
- embeddings
- ingestion logs

### Stage H — Finalization
Обновление статусов:
- indexed
- partial_failure
- failed
- completed_with_warnings

---

## Ingestion Jobs

Ingestion должен работать через отдельную сущность **Index Job / Ingestion Job**.

### Поля Ingestion Job

- `id`
- `workspace_id`
- `source_id`
- `status`
- `job_type`
- `started_at`
- `finished_at`
- `documents_discovered`
- `documents_processed`
- `documents_failed`
- `chunks_created`
- `chunks_updated`
- `embeddings_created`
- `error_summary`
- `triggered_by`
- `created_at`

### Типы job
- validate
- scan_only
- full_index
- incremental_index
- reindex_source
- reindex_document

---

## UI: Index Jobs

Нужна страница **Knowledge → Index Jobs**

Поля:
- job id
- source
- workspace
- type
- status
- started at
- duration
- docs processed
- chunks created
- errors

### Действия
- view job
- retry failed
- re-run
- cancel if running

---

## Acceptance Criteria по Ingestion Pipeline

- источник можно просканировать;
- изменения документов детектируются;
- создаётся ingestion job;
- job отображает прогресс и результат;
- full index и incremental index различаются;
- ошибки на отдельных документах не валят весь ingestion.

---

# Epic 3 — Document Processing Layer

## Проблема

Retrieval quality напрямую зависит от качества подготовки документа. Если не выделить отдельный document processing layer, потом всё будет завязано на случайные parser/chunker костыли.

---

## Что включает Document Processing Layer

1. File type detection
2. Parser selection
3. Content extraction
4. Normalization
5. Structural enrichment
6. Chunking
7. Metadata generation

---

## Document Model

Нужна сущность `KnowledgeDocument`.

### Поля

- `id`
- `source_id`
- `workspace_id`
- `path`
- `relative_path`
- `name`
- `extension`
- `mime_type`
- `checksum`
- `size_bytes`
- `status`
- `title`
- `raw_text_length`
- `normalized_text_length`
- `section_count`
- `last_seen_at`
- `last_indexed_at`
- `created_at`
- `updated_at`

---

## Chunk Model

Нужна сущность `KnowledgeChunk`.

### Поля

- `id`
- `document_id`
- `workspace_id`
- `source_id`
- `chunk_index`
- `content`
- `token_count`
- `char_count`
- `section_path`
- `heading_context`
- `language`
- `metadata_json`
- `embedding_status`
- `created_at`
- `updated_at`

---

## Chunking Strategy

Это критично. Нельзя просто резать текст “по 1000 символов”.

Нужен **chunking profile**.

### На Stage 3 поддержать минимум:

#### 1. Paragraph-based chunking
Для markdown и текстовых заметок.

#### 2. Heading-aware chunking
Для документов со структурой.

#### 3. Fixed-size with overlap
Для простых текстов, когда структура не выявлена.

#### 4. Code-aware chunking
Как future-ready модель, хотя можно пока не реализовывать полностью.

---

## Chunking Profile

Сущность `ChunkingProfile`:

- `id`
- `name`
- `strategy`
- `chunk_size_tokens`
- `chunk_overlap_tokens`
- `preserve_headings`
- `preserve_code_blocks`
- `max_heading_depth`
- `created_at`
- `updated_at`

### Примеры профилей
- Markdown Notes
- Product Specs
- Long Reports
- Code Docs

---

## Metadata Enrichment

Для каждого chunk желательно сохранить:
- workspace
- source
- document path
- title
- section hierarchy
- tags if extracted
- file extension
- chunk index
- parser version
- chunking profile version

Это даст качество при retrieval filtering и audit.

---

## Acceptance Criteria по Document Processing Layer

- документ выделяется как отдельная сущность;
- chunking работает не хаотично, а через profile;
- chunks сохраняют metadata;
- повторная обработка обновляет chunks корректно;
- документ можно открыть и увидеть его chunks.

---

# Epic 4 — Vector / Metadata Storage

## Проблема

RAG требует одновременно два типа хранения:

1. реляционное и metadata-хранилище;
2. vector storage для semantic search.

Нельзя всё запихнуть только в vector DB. И нельзя всё оставить только в Postgres без vector layer.

---

## Что нужно хранить отдельно

### В реляционной БД
- workspaces
- sources
- documents
- chunks metadata
- jobs
- retrieval logs
- knowledge profiles
- indexing config

### В vector storage
- embeddings chunks
- similarity search indices

---

## Варианты хранения

### MVP-вариант
**Supabase Postgres + pgvector**

Плюсы:
- быстрый старт;
- один стек;
- удобно администрировать;
- подходит для MVP;
- легко связать metadata и embeddings.

### Архитектурный вариант
- PostgreSQL отдельно
- pgvector отдельно или внутри
- S3 / object storage для raw files
- отдельный ingestion worker
- отдельный retrieval service

---

## Рекомендуемая схема для Stage 3

### Если нужен быстрый запуск
Использовать:
- Supabase Postgres
- pgvector
- Supabase Storage для крупных исходных файлов и артефактов

### Но архитектурно строить так, будто можно заменить backend хранения без переписывания доменной логики.

То есть:
- storage adapter
- vector store adapter
- metadata repository abstraction

---

## Таблицы

### `knowledge_sources`
- id
- workspace_id
- name
- slug
- type
- status
- source_uri
- root_path
- sync_mode
- last_scanned_at
- last_indexed_at
- last_error
- is_enabled
- created_at
- updated_at

### `knowledge_documents`
- id
- source_id
- workspace_id
- path
- relative_path
- checksum
- size_bytes
- extension
- mime_type
- status
- title
- raw_text_length
- normalized_text_length
- section_count
- last_seen_at
- last_indexed_at
- created_at
- updated_at

### `knowledge_chunks`
- id
- document_id
- source_id
- workspace_id
- chunk_index
- content
- token_count
- char_count
- section_path
- heading_context
- metadata_json
- embedding_status
- created_at
- updated_at

### `knowledge_embeddings`
- id
- chunk_id
- embedding_model
- embedding_vector
- vector_dimensions
- created_at
- updated_at

### `ingestion_jobs`
- id
- workspace_id
- source_id
- job_type
- status
- documents_discovered
- documents_processed
- documents_failed
- chunks_created
- chunks_updated
- embeddings_created
- error_summary
- started_at
- finished_at
- triggered_by
- created_at

---

## Acceptance Criteria по Storage

- metadata и embeddings сохраняются отдельно, но связаны;
- можно открыть source → documents → chunks;
- vector search физически поддерживается;
- система не завязана жёстко на одного вендора на уровне домена.

---

# Epic 5 — Retrieval Layer

## Проблема

Даже если документы уже проиндексированы, retrieval сам по себе ещё не решён. Нужен слой, который выбирает релевантные chunks под конкретный run/step/agent.

Без этого будет:
- слишком шумный контекст;
- слишком много лишнего текста;
- утечка знаний между workspace;
- отсутствие объяснимости.

---

## Что должен делать Retrieval Layer

1. принимать retrieval query;
2. учитывать scope доступа;
3. учитывать workspace;
4. учитывать agent permissions;
5. учитывать source filters;
6. делать semantic search;
7. ограничивать top-k;
8. optionally rerank;
9. отдавать explainable retrieval result.

---

## Retrieval Request Model

### Поля

- `workspace_id`
- `agent_id`
- `run_id`
- `step_id`
- `query_text`
- `source_filters`
- `document_filters`
- `tags`
- `top_k`
- `max_tokens_budget`
- `retrieval_profile_id`

---

## Retrieval Response Model

- `query_text`
- `matched_chunks[]`
- `retrieval_latency_ms`
- `total_candidates`
- `final_selected_count`
- `applied_filters`
- `debug_info`

---

## Retrieval Profiles

Нужна сущность `RetrievalProfile`, чтобы разные агенты и шаги могли искать по-разному.

### Поля
- `id`
- `name`
- `search_mode`
- `top_k`
- `max_context_tokens`
- `source_scope_mode`
- `allowed_source_ids`
- `reranking_enabled`
- `diversity_mode`
- `chunk_priority_strategy`
- `created_at`
- `updated_at`

### Примеры профилей
- Fast Semantic Lookup
- Deep Research Context
- Strict Workspace Notes
- Artifact-Augmented Retrieval

---

## Scope & Security в Retrieval

Это критически важно.

Retrieval обязательно должен учитывать:

### Workspace isolation
Агент из workspace A не должен видеть chunks workspace B.

### Source-level ACL
Даже внутри workspace агент может иметь доступ не ко всем источникам.

### Permission Profile constraints
Если policy агента запрещает certain source namespaces, retrieval должен их исключить.

### Future approval/risk hooks
Некоторые источники позже могут требовать approval-level access.

---

## Retrieval Strategy MVP

На Stage 3 достаточно:

1. Dense semantic search
2. Filter by workspace/source
3. Top-k selection
4. Basic deduplication

### Необязательное, но желательно future-ready:
- hybrid retrieval
- reranking
- recency boost
- title boost
- section boost

---

## API для Retrieval

- `POST /knowledge/retrieve`
- `GET /knowledge/sources`
- `GET /knowledge/sources/:id/documents`
- `GET /knowledge/documents/:id/chunks`
- `GET /knowledge/retrieval-logs`
- `GET /knowledge/profiles`
- `POST /knowledge/profiles`
- `PATCH /knowledge/profiles/:id`

---

## Acceptance Criteria по Retrieval Layer

- retrieval можно вызвать из backend для run/step;
- retrieval учитывает workspace и source filters;
- retrieval возвращает релевантные chunks;
- результат retrieval логируется;
- можно настроить retrieval profile для агента.

---

# Epic 6 — Context Builder

## Проблема

Даже хорошие retrieval results нельзя просто склеить в одну строку и отправить модели. Нужен context builder, который превращает retrieval result в безопасный, компактный и полезный контекст для LLM.

---

## Что должен делать Context Builder

1. принимать matched chunks;
2. удалять дубликаты;
3. следить за token budget;
4. соблюдать приоритет источников;
5. группировать chunks по документам и разделам;
6. добавлять атрибуцию источников;
7. формировать structured context package.

---

## Структура Context Package

### Поля
- `query_summary`
- `selected_chunks`
- `sources_used`
- `documents_used`
- `estimated_tokens`
- `truncated`
- `build_strategy`
- `citations_map`

---

## Правила сборки контекста

### 1. Token Budget First
Context builder не должен превышать допустимый бюджет контекста для step/agent/model.

### 2. Diversity Control
Нельзя отдавать 10 почти одинаковых chunks из одного и того же документа, если есть релевантные chunks из других источников.

### 3. Source Attribution
Каждый chunk должен сохранять ссылку на source/document/section.

### 4. Priority Rules
Например:
- manual notes > generated artifacts > old docs
или
- latest artifacts > workspace docs > external docs

### 5. Truncation Awareness
Если контекст был урезан, это должно логироваться.

---

## Context Builder Profiles

Можно ввести `ContextBuildProfile`:

- `id`
- `name`
- `max_tokens`
- `diversity_limit_per_document`
- `group_by_document`
- `preserve_headings`
- `include_citations`
- `priority_order_json`

---

## Acceptance Criteria по Context Builder

- retrieval results превращаются в structured context package;
- контекст ограничивается budget;
- источники не теряются;
- формируется понятная структура для передачи в LLM bridge.

---

# Epic 7 — Agent Knowledge Profiles

## Проблема

Не все агенты должны работать с knowledge одинаково. Кто-то должен читать только internal notes, кто-то — только artifacts, кто-то — всё в пределах workspace.

Значит, knowledge behavior должен задаваться не вручную на каждый step, а через профиль.

---

## Что такое Agent Knowledge Profile

Это связка правил, которая определяет:

- какие источники доступны агенту;
- какой retrieval profile используется;
- какой chunking-sensitive context style нужен;
- можно ли агенту использовать artifacts как knowledge source;
- может ли агент писать retrieval logs в shared history;
- может ли агент инициировать reindex.

---

## Поля Agent Knowledge Profile

- `id`
- `name`
- `description`
- `allowed_source_ids`
- `allowed_source_types`
- `retrieval_profile_id`
- `context_build_profile_id`
- `artifacts_access_mode`
- `can_trigger_reindex`
- `created_at`
- `updated_at`

---

## Где это должно жить в UI

### В Agent Detail
Новая вкладка **Knowledge**

Показывать:
- attached knowledge profile
- accessible sources
- retrieval profile
- context profile
- indexed docs count
- recent retrieval usage

---

## Acceptance Criteria по Agent Knowledge Profiles

- агент можно связать с knowledge profile;
- knowledge profile ограничивает доступные sources;
- retrieval вызывается с учётом knowledge profile;
- в UI видно, с какими источниками агент работает.

---

# Epic 8 — Retrieval Logs & Explainability

## Проблема

Без retrieval logs невозможно понять:

- почему агент получил именно такой контекст;
- какие chunks были выбраны;
- были ли полезны найденные данные;
- где retrieval деградирует.

---

## Retrieval Log Model

### Поля

- `id`
- `workspace_id`
- `run_id`
- `step_id`
- `agent_id`
- `query_text`
- `retrieval_profile_id`
- `matched_chunk_ids`
- `selected_chunk_ids`
- `total_candidates`
- `selected_count`
- `latency_ms`
- `estimated_context_tokens`
- `truncated`
- `created_at`

---

## UI: Retrieval Logs

Страница **Knowledge → Retrieval Logs**

Поля:
- timestamp
- agent
- run
- step
- query
- selected chunks count
- sources used
- latency
- truncated

### Drill-down
По клику:
- original query
- matched chunks
- selected chunks
- applied filters
- source attribution

---

## Acceptance Criteria по Retrieval Logs

- каждый retrieval логируется;
- логи можно смотреть в UI;
- можно понять, какие chunks были использованы;
- есть связка retrieval → run → step → agent.

---

# Epic 9 — Knowledge Settings

## Проблема

Параметры embeddings, chunking и indexing нельзя раскидывать по разным местам без центра управления.

---

## Что должно быть в Knowledge Settings

### Embeddings
- embedding provider
- embedding model
- dimensions
- batch size
- retry policy

### Chunking Defaults
- default chunk size
- overlap
- default strategy
- heading preservation
- code block preservation

### Indexing
- default sync mode
- scheduled scan interval
- incremental index enabled
- delete missing documents policy

### Retrieval Defaults
- default top_k
- default max context tokens
- default reranking toggle
- default diversity policy

### Storage
- vector backend
- metadata backend
- artifacts as knowledge enabled/disabled

---

## Acceptance Criteria по Knowledge Settings

- knowledge layer имеет централизованный settings section;
- chunking / embeddings / retrieval defaults можно менять;
- эти настройки применяются при новых ingestion jobs и retrieval requests.

---

# Backend Architecture для Stage 3

## Новые сервисы

### 1. `knowledge_source_service`
Управление источниками знаний.

### 2. `ingestion_service`
Оркестрация scan / parse / chunk / embed / save pipeline.

### 3. `document_processing_service`
Парсеры, нормализация, chunking.

### 4. `vector_store_service`
Работа с embeddings и similarity search.

### 5. `retrieval_service`
Запрос и отбор релевантных chunks.

### 6. `context_builder_service`
Сборка final context package.

### 7. `knowledge_profile_service`
Связка агентов и профилей знаний.

### 8. `retrieval_logs_service`
Хранение и аналитика retrieval.

---

# Frontend Modules для Stage 3

## Новый раздел Knowledge

### 1. Sources Page
- list
- create/edit
- validation
- indexing actions

### 2. Source Detail Page
- overview
- documents
- jobs
- errors

### 3. Documents / Chunks Viewer
- documents list
- chunk inspection
- metadata inspection

### 4. Index Jobs Page
- jobs table
- job detail
- retry

### 5. Retrieval Logs Page
- log list
- drill-down

### 6. Profiles Page
- retrieval profiles
- context profiles
- knowledge profiles

### 7. Knowledge Settings Page
- embeddings
- chunking
- retrieval
- storage

---

# Database Changes для Stage 3

Нужно добавить миграции для:

- knowledge_sources
- knowledge_documents
- knowledge_chunks
- knowledge_embeddings
- ingestion_jobs
- retrieval_profiles
- context_build_profiles
- agent_knowledge_profiles
- retrieval_logs

---

# Нефункциональные требования Stage 3

## Надёжность
- ingestion job не должен терять прогресс;
- ошибки отдельных документов не валят весь source;
- reindex должен быть безопасным и повторяемым.

## Производительность
- incremental indexing должен быть основным режимом после первого full index;
- retrieval latency должна быть управляемой;
- большие документы не должны взрывать память.

## Безопасность
- источники ограничены workspace и policy scope;
- retrieval учитывает ACL;
- секреты storage/embedding providers не раскрываются.

## Наблюдаемость
- есть jobs, статусы, ошибки, logs и retrieval audit trail;
- видно, когда документ был последний раз индексирован;
- видно, какие данные реально используются агентами.

## Масштабируемость
- storage и vector backend абстрагированы;
- ingestion можно вынести в background workers;
- retrieval можно масштабировать отдельно.

---

# Рекомендуемый порядок реализации внутри Stage 3

## Шаг 1. Knowledge Sources Registry
Сначала сделать источники как сущности.

## Шаг 2. Ingestion Jobs + Scan/Detect
Потом discovery и change detection.

## Шаг 3. Document Processing Layer
Далее parsing, normalization, chunking.

## Шаг 4. Storage Layer
Потом сохранение metadata + embeddings.

## Шаг 5. Retrieval Layer
Затем semantic search с фильтрами.

## Шаг 6. Context Builder
После этого — сборка контекста для LLM.

## Шаг 7. Agent Knowledge Profiles
Затем связать knowledge с агентами.

## Шаг 8. Retrieval Logs
В конце сделать explainability и качество.

---

# Риски Stage 3

## 1. Слишком быстро завязаться на конкретный storage
Если Supabase протечёт в домен, потом будет дорогая миграция.

## 2. Плохой chunking
Это главный технический риск для качества retrieval.

## 3. Отсутствие retrieval ACL
Это риск утечки данных между workspace и агентами.

## 4. Переиндексация всего при каждом запуске
Это убьёт производительность и стоимость.

## 5. Отсутствие retrieval logs
Без этого невозможно улучшать качество knowledge layer.

## 6. Смешивание artifacts и documents без правил
Нужна явная политика, какие artifacts попадают в knowledge layer и когда.

---

# Definition of Done для Stage 3

Stage 3 считается завершённым, если одновременно выполнены все условия:

1. В платформе существует раздел Knowledge.
2. Можно создавать и настраивать Knowledge Sources.
3. Можно запускать ingestion jobs и видеть их статус.
4. Документы проходят parsing, normalization и chunking.
5. Chunks и embeddings сохраняются в storage.
6. Retrieval можно вызвать для run/step/agent.
7. Retrieval учитывает workspace, source filters и policy constraints.
8. Context Builder собирает final context package.
9. Агент можно связать с knowledge profile.
10. Retrieval logs доступны и позволяют объяснить, какой контекст был подан агенту.

---

# Что Stage 3 даёт бизнесу и архитектуре

## MVP-ценность
Stage 3 резко повышает качество ответов и артефактов агентов, потому что они начинают работать не только из памяти модели, но и из управляемых данных проекта.

## Архитектурная ценность
После Stage 3 платформа перестаёт быть просто orchestration UI и становится **knowledge-aware agent platform**.

## ROI
Самый высокий ROI здесь дают:
- переиспользование знаний;
- повышение качества output;
- ускорение сложных задач;
- возможность строить domain-specific agents;
- фундамент для enterprise-уровня и marketplace с интеллектуальными агентами.

---

# Что логично пойдёт после Stage 3

Следующий естественный слой — **Stage 4: Smart Orchestration & Adaptive Planning**, где появятся:

- retrieval-aware planner
- dynamic routing между агентами
- memory layer
- self-critique loops
- quality scoring
- adaptive retry/replan
- risk-aware approvals
- knowledge-driven orchestration

Именно там платформа начнёт вести себя не как статический runner, а как настоящая интеллектуальная система управления агентами.
