"""Экстрактор пола пациента из медицинских текстов."""

from __future__ import annotations

from ..constants import GENDER_PATTERN
from .text_utils import normalize_whitespace


class GenderExtractor:
    """Извлекает информацию о поле пациента."""

    def extract_gender(self, text: str) -> tuple[str | None, str]:
        """Извлекает пол пациента (муж/жен).

        Пол не критичен, но может использоваться в некоторых шаблонах.
        Извлекается первое вхождение и вырезается из текста, чтобы не мешать
        определению ФИО и других полей.

        Args:
            text: Входной текст

        Returns:
            Кортеж (пол, оставшийся текст)
        """
        # Ищем все совпадения паттерна пола
        for match in GENDER_PATTERN.finditer(text):
            value = match.group(1).lower()

            # Проверяем контекст для одиночных "м" и "ж"
            if value in ("м", "ж"):
                # Если это одиночная буква, проверяем, не является ли она инициалом
                start = match.start()
                end = match.end()

                # Смотрим на контекст: что перед и после
                before = text[:start].rstrip()
                after = text[end:].lstrip()

                # Если перед есть слово, похожее на фамилию (начинается с заглавной)
                # и после есть одиночная заглавная буква - это скорее всего инициал
                if before:
                    last_word_before = before.split()[-1] if before.split() else ""
                    # Проверяем: фамилия-подобное слово (Михалин) и после идет инициал
                    next_char = after.split()[0] if after and after.split() else ""
                    if (
                        last_word_before
                        and last_word_before[0].isupper()
                        and len(last_word_before) > 1
                        and next_char
                        and len(next_char) == 1
                        and next_char.isupper()
                    ):
                        # Это инициал в формате "Фамилия М Д" - пропускаем
                        continue

            # Нашли подходящее совпадение - извлекаем пол
            gender = "муж" if value.startswith("м") else "жен"
            reduced = f"{text[: match.start()]} {text[match.end() :]}"
            return gender, normalize_whitespace(reduced)

        # Не нашли пол
        return None, text

    def get_sex_suffix(self, gender: str | None) -> str:
        """Возвращает суффикс для глаголов в зависимости от пола.

        Для фраз типа "направлен{{sex_suffix}}" -> "направлена" для женщин.

        Args:
            gender: Пол ('муж' или 'жен')

        Returns:
            'а' для женского пола, '' для мужского или None
        """
        if gender and gender.lower().startswith("ж"):
            return "а"
        return ""

    def infer_gender_from_name(self, name: str | None) -> str | None:
        """Определяет пол по окончанию отчества в ФИО.

        Надёжные маркеры в русском языке:
        - отчество оканчивается на "ович/евич/ич" → муж
        - отчество оканчивается на "овна/евна/ична" → жен

        Args:
            name: Полное имя пациента

        Returns:
            'муж', 'жен' или None если не удалось определить
        """
        if not name:
            return None
        parts = name.split()
        for part in parts:
            p = part.lower()
            if p.endswith(("ович", "евич")) or (p.endswith("ич") and len(p) > 4):
                return "муж"
            if p.endswith(("овна", "евна", "ична")):
                return "жен"

        # Отчества нет — направления часто приходят как «Иванов И.И.» или
        # «Шулика Д А». Тогда пол берём из фамилии: без него sex_suffix пуст,
        # и в заключении женщине пишется «направлен» вместо «направлена».
        return self._infer_gender_from_surname(parts[0] if parts else None)

    # Признаки надёжны только для склоняемых фамилий. Несклоняемые
    # (Шевченко, Черных, Шулика, Онищук) намеренно не трогаем: там пол по
    # фамилии не определяется в принципе, и угадывать опаснее, чем вернуть
    # None — неверный род в медицинском заключении хуже отсутствующего.
    _FEMALE_SURNAME_ENDINGS = ("ова", "ева", "ёва", "ина", "ына", "ская", "цкая")
    _MALE_SURNAME_ENDINGS = ("ов", "ев", "ёв", "ин", "ын", "ский", "цкий")

    def _infer_gender_from_surname(self, surname: str | None) -> str | None:
        """Пол по окончанию склоняемой русской фамилии или None."""
        if not surname:
            return None
        s = surname.lower().strip(".,")
        if len(s) < 4 or "." in s:  # инициал, а не фамилия
            return None
        # Женские окончания проверяем первыми: «Иванова» подходит и под
        # мужское «ов», если сравнивать без учёта финальной «а».
        if s.endswith(self._FEMALE_SURNAME_ENDINGS):
            return "жен"
        if s.endswith(self._MALE_SURNAME_ENDINGS):
            return "муж"
        return None
