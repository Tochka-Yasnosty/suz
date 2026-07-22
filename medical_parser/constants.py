"""Константы для парсера медицинских сообщений."""

import re
from datetime import datetime
from re import Pattern
from typing import Final

# Регулярные выражения для дат
# Поддержка форматов: 01.08.2007, 01.08.2007г, 01.08.2007 г., 01-08-2007 и т.д.
DATE_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b(?P<day>0?[1-9]|[12][0-9]|3[01])(?P<sep>[./-])(?P<month>0?[1-9]|1[0-2])(?P=sep)(?P<year>\d{2,4})\s*г?\.?\b",
    flags=re.IGNORECASE,
)

DATE_PATTERN_SPACED: Final[Pattern[str]] = re.compile(
    r"\b(?P<day>0?[1-9]|[12][0-9]|3[01])\s+"
    r"(?P<month>0?[1-9]|1[0-2])\s+"
    r"(?P<year>\d{2,4})\s*г?\.?(?=\b)",
    flags=re.IGNORECASE,
)

# Паттерн для дат с месяцами словами
MONTH_NAMES_RU = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}

MONTH_NAMES_EN = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

# Объединяем все названия месяцев
ALL_MONTH_NAMES = {**MONTH_NAMES_RU, **MONTH_NAMES_EN}

# Паттерн для дат с месяцем словом
DATE_PATTERN_MONTH_NAME: Final[Pattern[str]] = re.compile(
    r"\b(?P<day>0?[1-9]|[12][0-9]|3[01])\s+(?P<month_name>"
    + "|".join(ALL_MONTH_NAMES.keys())
    + r")\s+(?P<year>\d{2,4})\b",
    flags=re.IGNORECASE,
)

# Регулярные выражения для медицинских данных
VOLUME_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b\d{1,3}\s*(?:мл|ml)\b", flags=re.IGNORECASE
)

# Паттерны для пола и имен
GENDER_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b(муж|жен|м|ж)\b", flags=re.IGNORECASE
)
INITIALS_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b([А-ЯЁ][а-яё-]+)\s+([А-ЯЁ])\s+([А-ЯЁ])\b"
)
INITIALS_DOTS_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b([А-ЯЁ][а-яё-]+)\s+([А-ЯЁ])\.\s*([А-ЯЁ])\.\b"
)
INITIALS_COMPACT_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b([А-ЯЁ][а-яё-]+)\s+([А-ЯЁ]{2})\b"
)
NAME_LIKE_PATTERN: Final[Pattern[str]] = re.compile(r"^[А-ЯЁ][а-яёА-ЯЁ-]+$")

# Константы для имен
GENDER_TOKENS: Final[set[str]] = {"муж", "жен", "м", "ж"}
MAX_NAME_TOKENS: Final[int] = 3
MIN_NAME_TOKENS: Final[int] = 2
MAX_INITIALS_LENGTH: Final[int] = 2

# Константы для обработки данных
TWO_DIGIT_YEAR_NOW: Final[int] = datetime.now().year % 100
STUDY_ID_MIN_LENGTH: Final[int] = 3
STUDY_ID_MAX_LENGTH: Final[int] = 6

# Паттерн для поиска всех числовых последовательностей (включая с пробелами)
STUDY_ID_SPACED_PATTERN: Final[Pattern[str]] = re.compile(
    r"\b(\d{1,2})\s+(\d{3,5})\b"  # Паттерн "16 045" - число с пробелом
)
# Паттерн для поиска всех чисел в тексте
ALL_NUMBERS_PATTERN: Final[Pattern[str]] = re.compile(r"\b\d+\b")

# Символы для очистки текста
TEXT_CLEAN_PATTERN: Final[Pattern[str]] = re.compile(r"[,:;]+")
WHITESPACE_PATTERN: Final[Pattern[str]] = re.compile(r"\s+")
TOKEN_SPLIT_PATTERN: Final[Pattern[str]] = re.compile(r"\s+")

# Безопасные символы для имен файлов
# Ё/ё указаны явно: в Unicode они вне непрерывного диапазона А-я,
# без них «Королёва» превращалась в «Королва»
SAFE_FILENAME_PATTERN: Final[Pattern[str]] = re.compile(r"[^А-Яа-яЁёA-Za-z0-9_\-]")
