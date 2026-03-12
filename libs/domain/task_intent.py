"""Helpers for classifying the primary execution intent of a task."""

from __future__ import annotations

import re
from typing import Literal

TaskIntent = Literal["general", "implementation", "review", "qa", "mixed"]


NEGATED_IMPLEMENTATION_PATTERNS = (
    r"\bбез\s+реализа\w*\b",
    r"\bбез\s+внедрен\w*\b",
    r"\bбез\s+доработ\w*\b",
    r"\bбез\s+исправл\w*\b",
    r"\bбез\s+изменени\w*\b",
    r"\bне\s+исправля\w*\b",
    r"\bне\s+нужно\s+исправля\w*\b",
    r"\bне\s+надо\s+исправля\w*\b",
    r"\bисправля\w*\s+не\s+нужн\w*\b",
    r"\bисправля\w*\s+не\s+надо\b",
    r"\bисправлен\w*\s+не\s+нужн\w*\b",
    r"\bне\s+добавля\w*\s+реализа\w*\b",
    r"\bне\s+добавля\w*\s+нов\w*\s+шаг\w*\b",
    r"\bне\s+генерир\w*\s+патч\w*\b",
    r"\bне\s+вносит\w*\s+изменени\w*\b",
    r"\bтолько\s+анализ\b",
    r"\bтолько\s+ревью\b",
    r"\bтолько\s+review\b",
)


def classify_task_intent(task_text: str) -> TaskIntent:
    normalized = " " + re.sub(r"[^a-zа-яё0-9]+", " ", (task_text or "").strip().lower()) + " "
    if not normalized.strip():
        return "general"

    normalized_without_negations = normalized
    for pattern in NEGATED_IMPLEMENTATION_PATTERNS:
        normalized_without_negations = re.sub(pattern, " ", normalized_without_negations, flags=re.IGNORECASE)
    normalized_without_negations = re.sub(r"\s+", " ", normalized_without_negations)

    review_markers = (
        " code review ",
        " review ",
        " reviewer ",
        " ревью ",
        " код-ревью ",
        " код ревью ",
        " audit ",
        " аудит ",
    )
    qa_markers = (
        " qa ",
        " test ",
        " tester ",
        " тест ",
        " verify ",
        " validation ",
        " провер",
        " валидац",
    )
    implementation_markers = (
        "реализ",
        "внедр",
        "доработ",
        "исправ",
        "устран",
        "integrat",
        " implement ",
        " build ",
        " create ",
        " develop ",
        "добав",
        " fix ",
        " refactor ",
    )
    validation_only_markers = (
        " review only ",
        " qa only ",
        " test only ",
        " только ревью ",
        " только review ",
        " только тест ",
        " только qa ",
        " без реализации ",
        " без внедрения ",
        " без доработ",
        " без исправл",
        " без изменений ",
        " ничего исправлять не нужно ",
        " ничего исправлять не надо ",
        " исправления не нужны ",
        " исправлять не нужно ",
        " исправлять не надо ",
        " не нужно исправлять ",
        " не надо исправлять ",
    )

    has_review = any(marker in normalized for marker in review_markers)
    has_qa = any(marker in normalized for marker in qa_markers)
    has_validation = has_review or has_qa
    has_implementation = any(marker in normalized_without_negations for marker in implementation_markers)
    validation_only = has_validation and any(marker in normalized for marker in validation_only_markers)

    if validation_only:
        if has_review:
            return "review"
        if has_qa:
            return "qa"
        return "general"

    if has_validation and has_implementation:
        return "mixed"
    if has_review:
        return "review"
    if has_qa:
        return "qa"
    if has_implementation:
        return "implementation"
    return "general"


def allows_validation_without_implementation(task_text: str) -> bool:
    return classify_task_intent(task_text) in {"review", "qa"}
