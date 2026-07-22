"""Экстрактор дат из медицинских текстов."""

from __future__ import annotations

from datetime import datetime

from ..constants import (
    ALL_MONTH_NAMES,
    DATE_PATTERN,
    DATE_PATTERN_MONTH_NAME,
    DATE_PATTERN_SPACED,
    TWO_DIGIT_YEAR_NOW,
)
from ..logging_config import LoggerMixin
from .text_utils import normalize_whitespace


class DateExtractor(LoggerMixin):
    """Извлекает и валидирует даты из текста."""

    def extract_date(self, text: str) -> tuple[str | None, str]:
        """Извлекает первую дату (считаем датой рождения).

        Поддерживаются форматы:
        - 28.07.1963, 05-05-1985 и т.п.
        - 10 07 2009г, 24 09 1988 г. и т.п.
        - 15 января 2020, 23 December 2021 и т.п.

        Args:
            text: Входной текст

        Returns:
            Кортеж (извлеченная дата, оставшийся текст)
        """
        # Проверяем стандартные форматы дат
        match = DATE_PATTERN.search(text)
        spaced_match = DATE_PATTERN_SPACED.search(text) if not match else None

        # Проверяем формат с месяцем словом
        month_name_match = DATE_PATTERN_MONTH_NAME.search(text)

        # Определяем приоритет: сначала ищем самое раннее совпадение
        earliest_match = None
        earliest_pos = float("inf")

        for m, _pos in [
            (match, match.start() if match else float("inf")),
            (spaced_match, spaced_match.start() if spaced_match else float("inf")),
            (
                month_name_match,
                month_name_match.start() if month_name_match else float("inf"),
            ),
        ]:
            if m and m.start() < earliest_pos:
                earliest_match = m
                earliest_pos = m.start()

        if not earliest_match:
            return None, text

        # Обработка даты в зависимости от типа паттерна
        if earliest_match.re == DATE_PATTERN_MONTH_NAME:
            # Обработка даты с месяцем словом
            day = earliest_match.group("day")
            month_name = earliest_match.group("month_name").lower()
            year = earliest_match.group("year")

            month_num = ALL_MONTH_NAMES.get(month_name, 0)
            if month_num == 0:
                # Если не нашли месяц, возвращаем None
                remaining_text = (
                    f"{text[: earliest_match.start()]} {text[earliest_match.end() :]}"
                )
                return self.extract_date(normalize_whitespace(remaining_text))

            date_value = self._normalize_date(day, str(month_num), year)
        else:
            # Обработка стандартных форматов дат
            date_value = self._normalize_date(
                earliest_match.group("day"),
                earliest_match.group("month"),
                earliest_match.group("year"),
            )

        # Проверяем, что дата не является сегодняшней датой (это может быть ошибка)
        today = datetime.now().strftime("%d.%m.%Y")
        if date_value == today:
            # Если дата совпадает с сегодняшней, ищем следующую дату
            remaining_text = (
                f"{text[: earliest_match.start()]} {text[earliest_match.end() :]}"
            )
            next_date, remaining_text = self.extract_date(remaining_text)
            if next_date:
                return next_date, remaining_text
            else:
                # Если нет другой даты, возвращаем None
                return None, normalize_whitespace(remaining_text)

        reduced = f"{text[: earliest_match.start()]} {text[earliest_match.end() :]}"
        return date_value, normalize_whitespace(reduced)

    def validate_date(self, date_str: str | None) -> str | None:
        """Валидирует дату рождения.

        Проверяет:
        - Корректность дня/месяца (не 35 мая, не 30 февраля)
        - Год в разумном диапазоне (1920 - текущий)

        Args:
            date_str: Дата в формате DD.MM.YYYY

        Returns:
            Валидная дата или None если невалидна
        """
        if not date_str:
            return None

        try:
            dt = datetime.strptime(date_str, "%d.%m.%Y")
            current_year = datetime.now().year

            # Проверяем разумный диапазон года
            if not (1920 < dt.year <= current_year):
                return None

            # Дата не должна быть в будущем
            if dt > datetime.now():
                return None

            return date_str
        except ValueError:
            # Невалидная дата (35 мая и т.п.)
            return None

    def calculate_age(self, birth_date: str | None) -> str | None:
        """Вычисляет возраст по дате рождения.

        Args:
            birth_date: Дата рождения в формате DD.MM.YYYY

        Returns:
            Возраст в годах или None
        """
        if not birth_date:
            return None

        try:
            birth = datetime.strptime(birth_date, "%d.%m.%Y")
            today = datetime.now()
            age = today.year - birth.year
            # Корректировка если день рождения еще не наступил в этом году
            if (today.month, today.day) < (birth.month, birth.day):
                age -= 1
            return str(age) if age >= 0 else None
        except ValueError:
            return None

    def _normalize_date(self, day: str, month: str, year: str) -> str:
        """Нормализует дату в формат DD.MM.YYYY.

        Args:
            day: День
            month: Месяц
            year: Год

        Returns:
            Нормализованная дата
        """
        day = day.zfill(2)
        month = month.zfill(2)
        if len(year) == 2:
            year_int = int(year)
            pivot = TWO_DIGIT_YEAR_NOW
            century = 2000 if year_int <= pivot else 1900
            year = f"{century + year_int:04d}"
        else:
            year = year.zfill(4)
        return f"{day}.{month}.{year}"
