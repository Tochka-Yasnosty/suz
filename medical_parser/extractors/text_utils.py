"""Утилиты для обработки текста."""

from __future__ import annotations

from ..constants import TEXT_CLEAN_PATTERN, WHITESPACE_PATTERN


def sanitize_text(text: str) -> str:
    """Очищает текст от лишних символов.

    Args:
        text: Входной текст

    Returns:
        Очищенный текст
    """
    if not text:
        return ""
    return TEXT_CLEAN_PATTERN.sub(" ", text)


def normalize_whitespace(text: str) -> str:
    """Нормализует пробельные символы.

    Args:
        text: Входной текст

    Returns:
        Текст с нормализованными пробелами
    """
    return WHITESPACE_PATTERN.sub(" ", text).strip()


def strip_token(token: str) -> str:
    """Очищает токен от пунктуации.

    Args:
        token: Входной токен

    Returns:
        Очищенный токен
    """
    return token.strip(",.;:()")


def contains_digit(token: str) -> bool:
    """Проверяет наличие цифр в токене.

    Args:
        token: Входной токен

    Returns:
        True если есть цифры
    """
    return any(char.isdigit() for char in token)
