"""Экстрактор ID и типов исследований из медицинских текстов."""

from __future__ import annotations

import contextlib
import re

from ..constants import (
    ALL_NUMBERS_PATTERN,
    STUDY_ID_MAX_LENGTH,
    STUDY_ID_MIN_LENGTH,
    STUDY_ID_SPACED_PATTERN,
    VOLUME_PATTERN,
)
from ..logging_config import LoggerMixin
from ..study_dictionary import _check_if_part_of_name
from .text_utils import normalize_whitespace


class StudyExtractor(LoggerMixin):
    """Извлекает информацию об исследовании."""

    def __init__(
        self,
        study_keywords: list[str],
        trash_words: set[str],
        study_stop_words: set[str],
    ) -> None:
        """Инициализирует экстрактор исследований.

        Args:
            study_keywords: Список ключевых слов для типов исследований
            trash_words: Множество слов для исключения
            study_stop_words: Множество стоп-слов для исследований
        """
        self._study_keywords = [(kw.lower(), kw) for kw in study_keywords]
        self._keyword_map = dict(self._study_keywords)
        self._study_patterns = self._build_keyword_patterns(study_keywords)
        self._trash_words = trash_words
        self._study_stop_words = study_stop_words

    def extract_study_id(
        self, text: str, birth_date: str | None
    ) -> tuple[str | None, str]:
        """Извлекает ID исследования.

        Новая логика v2.2:
        - ID может быть 3-6 цифр (слитно или через пробел: "16 045")
        - Исключаем числа, похожие на дату (день 1-31, месяц 1-12)
        - Исключаем год рождения

        Args:
            text: Входной текст
            birth_date: Дата рождения для исключения года

        Returns:
            Кортеж (ID исследования, оставшийся текст)
        """
        # Извлекаем год рождения для исключения
        birth_year = None
        if birth_date:
            with contextlib.suppress(IndexError, AttributeError):
                birth_year = birth_date.split(".")[-1]  # "1980" или "80"

        # Сначала ищем составные ID типа "16 045"
        spaced_match = STUDY_ID_SPACED_PATTERN.search(text)
        if spaced_match:
            # Собираем ID из двух частей
            study_id = spaced_match.group(1) + spaced_match.group(2)
            # Проверяем длину
            if STUDY_ID_MIN_LENGTH <= len(study_id) <= STUDY_ID_MAX_LENGTH:
                # Проверяем, что это не похоже на дату
                part1 = int(spaced_match.group(1))
                part2 = int(spaced_match.group(2))
                # Если первая часть 1-31 и вторая похожа на месяц (1-12) - это может быть дата
                if not (1 <= part1 <= 31 and 1 <= part2 <= 12):
                    reduced = (
                        f"{text[:spaced_match.start()]} {text[spaced_match.end():]}"
                    )
                    return study_id, normalize_whitespace(reduced)

        # Ищем все отдельные числа в тексте
        all_numbers = list(ALL_NUMBERS_PATTERN.finditer(text))

        for match in all_numbers:
            candidate = match.group()

            # Проверка длины ID (3-6 цифр)
            if not (STUDY_ID_MIN_LENGTH <= len(candidate) <= STUDY_ID_MAX_LENGTH):
                continue

            # Исключение года рождения (полного или сокращенного)
            if birth_year and candidate == birth_year:
                continue
            if birth_year and len(birth_year) == 4 and candidate == birth_year[-2:]:
                continue

            # Исключение 4-значных чисел, похожих на годы (1900-2099)
            if len(candidate) == 4:
                num_val = int(candidate)
                if 1900 <= num_val <= 2099:
                    continue

            # Исключение чисел, похожих на часть даты
            # Числа 1-31 могут быть днем, 1-12 - месяцем
            # Но одиночные 1-31 пропускаем только если рядом есть другие числа даты
            num_val = int(candidate)

            # Числа 1-12 могут быть месяцем, но если это не 3-6 значное число
            # Например, "12" само по себе не ID, а "123" уже ID
            if len(candidate) <= 2:
                # Короткие числа - проверяем контекст
                # Если это число 1-31, оно может быть частью даты, пропускаем
                continue

            # Проверка контекста - исключаем вес (числа после "вес", "кг")
            context_start = max(0, match.start() - 20)
            context_before = text[context_start : match.start()].lower()
            if (
                "вес" in context_before
                or "кг" in context_before
                or "kg" in context_before
            ):
                continue

            # Если число подходит под критерии - это study_id
            reduced = f"{text[: match.start()]} {text[match.end() :]}"
            return candidate, normalize_whitespace(reduced)

        return None, text

    def extract_volume(self, text: str) -> tuple[str | None, str]:
        """Извлекает объем в мл.

        Args:
            text: Входной текст

        Returns:
            Кортеж (объем, оставшийся текст)
        """
        match = VOLUME_PATTERN.search(text)
        if not match:
            return None, text
        volume = match.group()
        reduced = f"{text[: match.start()]} {text[match.end() :]}"
        return volume, normalize_whitespace(reduced)

    def extract_study_types(self, text: str) -> tuple[list[str], str]:
        """Извлекает типы исследований.

        Args:
            text: Входной текст

        Returns:
            Кортеж (список типов, оставшийся текст)
        """
        matches: list[tuple[int, int, str]] = []
        for pattern, keyword in self._study_patterns:
            for match in pattern.finditer(text):
                # Защита имён: "Попов" не должен давать тип "ПОП"
                if _check_if_part_of_name(text, match.start(), match.end(), keyword):
                    continue
                matches.append((match.start(), match.end(), keyword))

        if not matches:
            return [], text

        # Сортировка и фильтрация пересекающихся совпадений
        matches.sort(key=lambda item: (item[0], -(item[1] - item[0])))
        filtered = self._filter_overlapping_matches(matches)

        # Извлечение дополнительной информации о типе исследования
        study_details = []
        for start, end, keyword in filtered:
            # Ищем дополнительную информацию вблизи ключевого слова
            context_start = max(0, start - 50)
            context_end = min(len(text), end + 50)
            context = text[context_start:context_end]

            # Ищем информацию о контрасте и других деталях
            contrast_info = self._extract_contrast_info(context)

            if contrast_info:
                study_detail = f"{keyword} {contrast_info}".strip()
            else:
                study_detail = keyword

            study_details.append(study_detail)

        # Удаление совпадений из текста
        reduced = text
        for start, end, _ in reversed(filtered):
            reduced = f"{reduced[:start]} {reduced[end:]}"

        return study_details, normalize_whitespace(reduced)

    def get_keyword_map(self) -> dict[str, str]:
        """Возвращает словарь ключевых слов."""
        return self._keyword_map

    def _extract_contrast_info(self, context: str) -> str:
        """Извлекает информацию о контрасте и других деталях исследования.

        Args:
            context: Контекстный текст вокруг ключевого слова

        Returns:
            Строка с информацией о контрасте или пустая строка
        """
        contrast_keywords = [
            "с контрастированием",
            "с контрастом",
            "с болюсным усилением",
            "с болюсным контрастом",
            "с внутривенным контрастированием",
            "с в/в контрастированием",
            "с КУ",
            "bolus",
            "bolus enhancement",
        ]

        non_contrast_keywords = ["без контраста", "без контрастирования", "без КУ"]

        contrast_agents = [
            "омнискан",
            "гадовист",
            "магневист",
            "дотарем",
            "ультравист",
            "омнипак",
            "примовист",
        ]

        context_lower = context.lower()

        for keyword in contrast_keywords:
            if keyword in context_lower:
                for agent in contrast_agents:
                    if agent in context_lower:
                        return f"с {keyword} ({agent})"
                return f"с {keyword}"

        for keyword in non_contrast_keywords:
            if keyword in context_lower:
                return f"без {keyword.split()[1]}"

        for agent in contrast_agents:
            if agent in context_lower:
                return f"с {agent}"

        return ""

    def _filter_overlapping_matches(
        self, matches: list[tuple[int, int, str]]
    ) -> list[tuple[int, int, str]]:
        """Фильтрует пересекающиеся совпадения.

        Args:
            matches: Список совпадений

        Returns:
            Отфильтрованный список
        """
        filtered: list[tuple[int, int, str]] = []
        last_end = -1
        for start, end, keyword in matches:
            if start < last_end:
                continue
            filtered.append((start, end, keyword))
            last_end = end
        return filtered

    def _build_keyword_patterns(
        self, keywords: list[str]
    ) -> list[tuple[re.Pattern[str], str]]:
        """Строит паттерны для ключевых слов.

        Args:
            keywords: Список ключевых слов

        Returns:
            Список паттернов с ключевыми словами
        """
        sorted_keywords = sorted(keywords, key=len, reverse=True)
        patterns = []
        for keyword in sorted_keywords:
            escaped = re.escape(keyword)
            if len(keyword) <= 2:
                # Для коротких слов (≤2 символов) используем exact word matching
                # чтобы избежать ложных срабатываний (например, 'кс' в 'Ксения')
                # (?<!\S) - не предшествует не-пробел (т.е. пробел или начало строки)
                # (?!\S) - не следует не-пробел (т.е. пробел или конец строки)
                pattern = re.compile(rf"(?<!\S){escaped}(?!\S)", flags=re.IGNORECASE)
            else:
                # Prefix matching: допускаем русские окончания после ключевого слова
                pattern = re.compile(
                    rf"(?<![А-Яа-яЁёA-Za-z0-9_]){escaped}[А-Яа-яЁёA-Za-z0-9_]*",
                    flags=re.IGNORECASE,
                )
            patterns.append((pattern, keyword))
        return patterns
