"""Юнит-тесты пост-обработки финального ответа (Шаг 5.1).

Запуск:  uv run python test_normalize.py

Проверяются все обязательные кейсы для ``detect_format`` и ``normalize_answer``:
каждый кейс — это (ответ, вопрос, ожидаемый формат-метка, ожидаемый результат).
Метка формата носит описательный характер (некоторые вопросы в тестах сокращены),
поэтому для ``normalize_answer`` проверяется только итоговый результат.
Дополнительно проверяются распознавание формата на полных вопросах и консервативность.
"""

from __future__ import annotations

import sys

from normalize import detect_format, normalize_answer

# (answer, question, format_label, expected)
CASES = [
    ("2?", "How many syllables are there in the last name?", "number", "2"),
    ("5 letters", "By how many do vowels outnumber consonants?", "number", "5"),
    ("2", "How many syllables are there?", "number", "2"),
    ("The answer is 42.", "How many times does the letter appear?", "number", "42"),
    ("-3", "By how many do vowels outnumber consonants?", "number", "-3"),
    ("3.14", "What is the number?", "number", "3.14"),
    ("Westbrook", "What is the last name of the grandfather?", "word", "Westbrook"),
    ('"Westbrook"', "What is the last name of the grandfather?", "word", "Westbrook"),
    ("Westbrook.", "What is the last name of the grandfather?", "word", "Westbrook"),
    ("01010101", "What is the binary code of the letter?", "binary", "01010101"),
    ("0b01010101", "What is the binary code of the letter?", "binary", "01010101"),
    ("k", "What is the lowercase initial of the father?", "char", "k"),
    ("K", "What is the lowercase initial of the father?", "char", "k"),
    ("K", "What is the initial of the father?", "char", "K"),
    # Шаг 6.1: одна буква -> strip/lower; составной ответ ("os") не трогаем.
    ("K", "What is the lowercase initial of the first name of the father?", "char", "k"),
    ("k", "What is the lowercase initial of the first name of the father?", "char", "k"),
    ("K ", "What is the lowercase initial of the first name of the father?", "char", "k"),
    ("K.", "What is the lowercase initial of the first name of the father?", "char", "K."),
    (
        "os",
        "What are the last letter of the first name and the first letter of the surname "
        "of the father of the actress who plays Linn in The Islet of Lanterns? "
        "Give the two lowercase letters together.",
        "char",
        "os",
    ),
    ("os", "Give the two lowercase letters together.", "char", "os"),
    # Меньше 4 бит — ответ не трогаем.
    ("42", "What is the binary code of the letter?", "binary", "42"),
]

# (question, expected_format) — распознавание формата на полных вопросах.
DETECT_CASES = [
    ("What is the eight-bit ASCII binary code of the last letter?", "binary"),
    ("What is the binary representation of the number?", "binary"),
    ("What is the lowercase initial of the first name?", "char"),
    ("What is the first letter of the last name in lowercase?", "char"),
    ("How many syllables are there in the last name?", "number"),
    ("How many additional letters does the last name have?", "number"),
    ("What is the product of the digits of the birth year?", "number"),
    ("What is the sum of the digits in the launch year?", "number"),
    ("What is the last name of the spouse of the director?", "word"),
    ("What is the title of the film?", "word"),
    ("On which day of the week did the father die?", "word"),
    # Шаг 6.2: фраза-конкатенация подавляет char-детект ("first letter") -> word.
    (
        "What are the last letter of the first name and the first letter of the surname "
        "of the father of the actress who plays Linn in The Islet of Lanterns? "
        "Give the two lowercase letters together.",
        "word",
    ),
    ("Give the two lowercase letters together.", "word"),
    ("How many additional letters does the last name have?", "number"),
    ("Explain everything about the universe.", "unknown"),
]


def main() -> int:
    failures = 0

    print("normalize_answer cases:")
    for answer, question, label, expected in CASES:
        try:
            got = normalize_answer(answer, question)
            assert got == expected, (
                f"normalize_answer({answer!r}, {question!r}) == {got!r}, "
                f"expected {expected!r}"
            )
            print(f"[PASS] {label:8} {answer!r:>16} -> {got!r}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] {label:8} {answer!r:>16}: {type(exc).__name__}: {exc}")

    print("\ndetect_format cases:")
    for question, expected in DETECT_CASES:
        try:
            got = detect_format(question)
            assert got == expected, f"detect_format({question!r}) == {got!r}, expected {expected!r}"
            print(f"[PASS] {expected:8} {question!r}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] {expected:8} {question!r}: {type(exc).__name__}: {exc}")

    print("\nRESULT:", "ALL PASSED" if failures == 0 else f"{failures} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
