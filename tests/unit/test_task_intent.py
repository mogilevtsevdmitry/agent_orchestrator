"""Tests for task intent classification."""

from libs.domain.task_intent import allows_validation_without_implementation, classify_task_intent


def test_classify_task_intent_treats_review_without_fixes_as_review() -> None:
    task = (
        "Проведи код-ревью вложенного файла. Пусть этим занимается один код-ревьюер. "
        "Нужен только анализ файла и отчет, ничего исправлять не нужно."
    )

    assert classify_task_intent(task) == "review"
    assert allows_validation_without_implementation(task) is True


def test_classify_task_intent_treats_improved_review_prompt_as_review() -> None:
    task = """
## Цель
- Провести код-ревью одного файла.

## Область анализа
- Анализ одного вложенного файла.

## Ограничения
- Использовать только одного агента-код-ревьюера.
- Только анализ, без внесения изменений.

## Ожидаемый результат
- Отчет по результатам код-ревью.

## Что не делать
- Не исправлять код, не генерировать патчи.
- Не добавлять реализацию или новые шаги.
"""

    assert classify_task_intent(task) == "review"
    assert allows_validation_without_implementation(task) is True
