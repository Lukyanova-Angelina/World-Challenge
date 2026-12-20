"""Пост-обработка финального ответа агента (Шаг 5.1).

Модуль приводит свободный текст модели к формату, ожидаемому сервером челленджа:

  * ``number`` — одно число (цифры, при необходимости ведущий минус);
  * ``word``   — одно слово без кавычек и хвостовой пунктуации;
  * ``binary`` — строка из 0 и 1 (не короче 4 бит);
  * ``char``   — одна буква (нижний регистр, если вопрос про lowercase);
  * ``unknown`` — только ``strip()``.

Правила консервативны: при любой неоднозначности возвращается исходный ответ,
поэтому нормализация не может испортить уже корректный ответ.
"""

from __future__ import annotations

import re
from typing import Literal

Format = Literal["number", "word", "binary", "char", "unknown"]

# Порядок важен: специфичные форматы проверяются раньше общих (binary -> char -> number -> word).
_BINARY_KEYWORDS = (
    "binary",
    "0s and 1s",
    "8-bit",
    "eight-bit",
    "bits",
    "encoded",
    "binary representation",
)
_CHAR_KEYWORDS = ("initial", "first letter", "lowercase initial")
# Фразы-конкатенации: ответ — несколько букв/символов вместе, а не одна буква.
# Подавляют char-детект (вопрос может содержать "first letter") и влекут word.
_CONCAT_KEYWORDS = (
    "letters together",
    "two letters",
    "three letters",
    "concatenate",
    "combined",
    "joined",
)
_NUMBER_KEYWORDS = (
    "how many",
    "how much",
    "what is the number",
    "what is the count",
    "sum of",
    "product of",
    "difference between",
    "by how many",
    "what year",
    "how old",
    "syllable count",
    "number of",
    "digit sum",
    "digit product",
    "total",
)
_WORD_KEYWORDS = (
    "what is the name",
    "last name",
    "first name",
    "who is",
    "which",
    "what day of the week",
    "what is the title",
)

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def detect_format(question: str) -> Format:
    """Определяет ожидаемый формат ответа по тексту вопроса (регистронезависимо)."""
    text = (question or "").lower()
    if any(keyword in text for keyword in _BINARY_KEYWORDS):
        return "binary"
    # Конкатенация букв важнее char: "first letter" не должен срабатывать,
    # когда ответ — несколько букв вместе ("...Give the two lowercase letters together").
    concat = any(keyword in text for keyword in _CONCAT_KEYWORDS)
    if not concat and any(keyword in text for keyword in _CHAR_KEYWORDS):
        return "char"
    if any(keyword in text for keyword in _NUMBER_KEYWORDS):
        return "number"
    if concat or any(keyword in text for keyword in _WORD_KEYWORDS):
        return "word"
    return "unknown"


def _normalize_number(answer: str) -> str:
    """Оставляет единственное число из ответа; при 0 или >1 числах — исходный ответ."""
    numbers = _NUMBER_RE.findall(answer)
    if len(numbers) != 1:
        return answer
    return numbers[0]


def _normalize_word(answer: str) -> str:
    """Снимает кавычки и хвостовую пунктуацию, оставляет первое слово."""
    text = answer.strip().strip("\"'").strip()
    text = text.rstrip(".,;:!? \t").rstrip()
    text = text.strip("\"'").strip()
    if not text:
        return answer
    words = text.split()
    if len(words) > 1:
        return words[0]
    return text


def _normalize_binary(answer: str) -> str:
    """Убирает префикс ``0b`` и оставляет только 0/1; короче 4 бит — исходный ответ."""
    text = answer.strip()
    if text[:2].lower() == "0b":
        text = text[2:]
    bits = "".join(char for char in text if char in "01")
    if len(bits) < 4:
        return answer
    return bits


def _normalize_char(answer: str, question: str) -> str:
    """Нормализует ответ-букву: ``strip`` + ``lower`` при ``lowercase``/``lower case``.

    Если после ``strip()`` остаётся ровно одна буква — понижаем регистр, когда вопрос
    про ``lowercase``, иначе возвращаем её. Во всех остальных случаях (длина != 1,
    не буква) ответ возвращается без изменений: не обрезаем и не вытаскиваем первую
    букву, чтобы не испортить составной ответ вроде ``"os"``.
    """
    text = answer.strip()
    if len(text) == 1 and text.isalpha():
        lowered = (question or "").lower()
        if "lowercase" in lowered or "lower case" in lowered:
            return text.lower()
        return text
    return answer


def normalize_answer(answer: str, question: str) -> str:
    """Нормализует финальный ответ под формат вопроса. При неоднозначности — исходный."""
    if not isinstance(answer, str):
        return answer
    fmt = detect_format(question)
    if fmt == "number":
        return _normalize_number(answer)
    if fmt == "word":
        return _normalize_word(answer)
    if fmt == "binary":
        return _normalize_binary(answer)
    if fmt == "char":
        return _normalize_char(answer, question)
    return answer.strip()
