# Runtime Evolution Plan

Этот документ фиксирует согласованный порядок доработок платформы до состояния,
пригодного для автоматизированной сборки больших проектов.

## Этап 1. Контроль и управляемость

1. Встроить `permission profiles` в runtime executor для всех чувствительных actions.
2. Разделить `executor` на модули `policy`, `actions`, `github`, `knowledge`, `governance`, `recovery`.

## Этап 2. Планирование больших проектов

3. Подключить `PlannerService` в основной runtime и replan flow.
4. Добавить иерархию работ: `program -> epic -> task -> run -> step`, а также `sub-runs`.

## Этап 3. Исполнение и память

5. Перевести execution на queue-native orchestration c fan-out/fan-in и отдельными очередями.
6. Завершить knowledge layer: embeddings, vector retrieval, repo/artifact ingestion, long-term memory.

## Этап 4. Delivery и quality gates

7. Расширить GitHub lifecycle до полноценного change/delivery flow.
8. Ввести обязательные quality gates: lint/build/test/contracts/evidence.

## Порядок выполнения

1. Runtime policy enforcement
2. Executor modularization
3. Planner integration
4. Work hierarchy and sub-runs
5. Queue-native execution
6. Knowledge layer
7. GitHub delivery flow
8. Quality gates
