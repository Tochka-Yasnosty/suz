"""Экстрактор имён пациентов из медицинских текстов."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Protocol

from natasha import Doc

from ..constants import (
    GENDER_TOKENS,
    INITIALS_COMPACT_PATTERN,
    INITIALS_DOTS_PATTERN,
    INITIALS_PATTERN,
    MAX_INITIALS_LENGTH,
    MAX_NAME_TOKENS,
    MIN_NAME_TOKENS,
    NAME_LIKE_PATTERN,
    TOKEN_SPLIT_PATTERN,
)
from ..logging_config import LoggerMixin
from ..nlp_models import NLPModelsManager
from .text_utils import contains_digit, strip_token


class _TokenLike(Protocol):
    start: int
    stop: int
    text: str


class _SpanLike(Protocol):
    start: int
    stop: int
    type: str
    text: str
    normal: str
    fact: object

    def normalize(self, morph_vocab: object) -> None: ...
    def extract_fact(self, extractor: object) -> None: ...


class NameExtractor(LoggerMixin):
    """Извлекает имена пациентов с помощью NLP."""

    def __init__(
        self,
        nlp_manager: NLPModelsManager,
        trash_words: set[str],
        keyword_map: dict[str, str],
        study_stop_words: set[str],
    ) -> None:
        """Инициализирует экстрактор имён.

        Args:
            nlp_manager: Менеджер NLP моделей
            trash_words: Множество мусорных слов
            keyword_map: Словарь ключевых слов исследований
            study_stop_words: Множество стоп-слов исследований
        """
        self._nlp_manager = nlp_manager
        self._trash_words = trash_words
        self._keyword_map = keyword_map
        self._study_stop_words = study_stop_words

    # Полное русское ФИО: три слова с заглавной, третье — отчество
    # (суффиксы -вич/-ич/-вна/-чна однозначно указывают на отчество,
    # что делает паттерн надёжнее NER на коротких текстах направлений)
    _FULL_FIO_PATTERN = re.compile(
        r"(?<![А-Яа-яЁё-])"
        r"(?P<last>[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\s+"
        r"(?P<first>[А-ЯЁ][а-яё]+)\s+"
        r"(?P<middle>[А-ЯЁ][а-яё]+(?:вич|ич|вна|чна))"
        r"(?![а-яё])"
    )

    def extract_patient_name(self, text: str) -> str | None:
        """Извлекает имя пациента с помощью NLP.

        Args:
            text: Входной текст

        Returns:
            Извлеченное имя или None
        """
        self.logger.debug("NameExtractor input: '%s'", text)

        # Попробуем сначала обработать возможные иностранные имена
        foreign_name = self._extract_foreign_name_format(text)
        if foreign_name:
            self.logger.debug("Matches foreign name format: %s", foreign_name)
            return foreign_name

        # Полное ФИО с отчеством — самый надёжный сигнал, NER не нужен.
        # NER (Natasha) на коротких направлениях нередко теряет фамилию
        # или не находит имя вовсе; регэксп с отчеством этим не страдает.
        full_fio = self._extract_full_fio(text)
        if full_fio:
            self.logger.debug("Matches full FIO pattern: %s", full_fio)
            return full_fio

        # Очищаем текст от мусора и ключевых слов перед NLP,
        # чтобы они не ломали синтаксис (например "брюшной полости" -> "полости")
        cleaned_text = self._clean_text_for_nlp(text)
        self.logger.debug("Cleaned text for NLP: '%s'", cleaned_text)

        doc = self._nlp_manager.create_doc(cleaned_text)

        for span in doc.spans:
            if span.type != "PER":
                continue

            self.logger.debug(f"Found PER span: {span.text}")

            # Попытка расширить спан имени
            extended = self._extend_name_span(doc, span)
            if extended:
                formatted = self._format_initials_name(extended)
                return formatted or extended

            # Нормализация и извлечение имени
            span.normalize(self._nlp_manager.get_morph_vocab())
            if not span.normal:
                formatted = self._format_initials_name(span.text)
                return formatted or span.text

            span.extract_fact(self._nlp_manager.get_names_extractor())
            cleaned = self._clean_name_text(span.text)

            if cleaned and len(cleaned.split()) >= MIN_NAME_TOKENS:
                formatted = self._format_initials_name(cleaned)
                return formatted or cleaned

            if span.fact:
                name_parts = self._collect_name_parts(span.fact)
                if len(name_parts) >= MIN_NAME_TOKENS:
                    return " ".join(name_parts)

            if cleaned:
                formatted = self._format_initials_name(cleaned)
                return formatted or cleaned

            formatted = self._format_initials_name(span.text)
            return formatted or span.text

        self.logger.debug("No PER span found, ensuring fallback to regex")
        result = self._extract_initials_fallback(text)
        if result:
            return result
        return self._extract_standalone_name_fallback(text)

    def _extract_full_fio(self, text: str) -> str | None:
        """Ищет полное ФИО (Фамилия Имя Отчество) по паттерну отчества.

        Каждое из трёх слов дополнительно проверяется по спискам мусорных
        и ключевых слов, чтобы не принять медицинскую фразу за имя.
        """
        for match in self._FULL_FIO_PATTERN.finditer(text):
            parts = [match.group("last"), match.group("first"), match.group("middle")]
            if any(
                part.lower() in self._trash_words
                or part.lower() in self._keyword_map
                or part.lower() in self._study_stop_words
                for part in parts
            ):
                continue
            return " ".join(parts)
        return None

    def _clean_text_for_nlp(self, text: str) -> str:
        """Очищает текст от известных ключевых слов и мусора.

        Это помогает Natasha NER лучше работать, так как удаляет лишние слова,
        которые могут нарушать синтаксическую структуру (например, "полости"
        оставшееся от "брюшной полости").
        """
        # Объединяем все слова для удаления (конвертируем списки в set)
        # НЕ включаем GENDER_TOKENS, чтобы не удалять инициалы "М" и "Д"
        words_to_remove = (
            set(self._trash_words)
            | set(self._study_stop_words)
            | set(self._keyword_map.keys())
        )

        # Разделяем на короткие (<=2) и длинные слова
        short_words = [w for w in words_to_remove if len(w) <= 2]
        long_words = [w for w in words_to_remove if len(w) > 2]

        result = text

        # Для коротких слов используем exact word matching с (?<!\S) и (?!\S)
        # чтобы избежать удаления части имени (например, 'кс' из 'Ксения')
        if short_words:
            short_pattern = re.compile(
                r"(?<!\S)("
                + "|".join(re.escape(word) for word in short_words if word)
                + r")(?!\S)",
                flags=re.IGNORECASE,
            )
            result = short_pattern.sub(" ", result)

        # Для длинных слов: prefix matching, но пропускаем слова которые выглядят
        # как имена собственные (начинаются с заглавной буквы и не являются аббревиатурами)
        if long_words:
            long_words_sorted = sorted(long_words, key=len, reverse=True)
            for kw in long_words_sorted:
                if not kw:
                    continue
                kw_len = len(kw)
                kw_pattern = re.compile(
                    r"(?<![А-Яа-яЁёA-Za-z0-9_])"
                    + re.escape(kw)
                    + r"[А-Яа-яЁёA-Za-z0-9_]*",
                    flags=re.IGNORECASE,
                )

                def _make_replacer(keyword_len: int) -> Callable[[re.Match[str]], str]:
                    def replacer(m: re.Match[str]) -> str:
                        matched = m.group(0)
                        # Если слово длиннее ключа И начинается с заглавной И не аббревиатура
                        # → вероятно имя собственное (фамилия), не трогаем
                        if (
                            len(matched) > keyword_len
                            and matched[0].isupper()
                            and not matched.isupper()
                        ):
                            return matched
                        return " "

                    return replacer

                result = kw_pattern.sub(_make_replacer(kw_len), result)

        return result

    def format_patient_short(self, patient_name: str | None) -> str | None:
        """Форматирует полное ФИО в сокращенную форму (Фамилия И.О.)."""
        if not patient_name:
            return None

        # Если уже в формате "Фамилия И.О."
        if re.match(r"^[А-ЯЁA-Z][а-яёa-z-]+\s+[А-ЯЁA-Z]\.[А-ЯЁA-Z]\.$", patient_name):
            return patient_name

        parts = patient_name.split()
        if len(parts) < 2:
            return patient_name

        surname = parts[0]
        initials = []

        for part in parts[1:3]:
            if part:
                # Убираем точки если есть
                clean = part.replace(".", "")
                if clean and clean[0].isupper():
                    initials.append(clean[0])

        if initials:
            return f"{surname} {'.'.join(initials)}."
        return patient_name

    def _extract_foreign_name_format(self, text: str) -> str | None:
        """Извлекает иностранные форматы имен (например, John Smith)."""
        # Формат "Имя Фамилия"
        name_surname_pattern = re.compile(
            r"\b([A-Z][a-z]+)\s+([A-Z][a-z]+)\b", re.UNICODE
        )
        match = name_surname_pattern.search(text)
        if match:
            name, surname = match.groups()
            # Пропускаем, если это похоже на ключевые слова
            if (
                name.lower() in self._keyword_map
                or surname.lower() in self._keyword_map
            ):
                return None
            return f"{name} {surname}"
        # ... остальные паттерны ...
        return None

    def _extend_name_span(self, doc: Doc, span: _SpanLike) -> str | None:
        """Расширяет спан имени дополнительными токенами."""
        span_text = span.text.strip()

        tokens = [
            strip_token(token)
            for token in TOKEN_SPLIT_PATTERN.split(span_text)
            if token
        ]

        # Точка в токене без цифр — инициалы ("Иванов И.И."), возвращаем спан.
        # Токены с цифрами (даты "12.02.2010", попавшие в PER-спан) — не имя,
        # отфильтровываем их
        if any("." in token and not contains_digit(token) for token in tokens):
            name_tokens = [t for t in tokens if not contains_digit(t)]
            return " ".join(name_tokens) if name_tokens else None

        span_tokens = []
        first_idx = None
        last_idx = None

        for idx, token in enumerate(doc.tokens):
            if token.start >= span.start and token.stop <= span.stop:
                span_tokens.append(token)
                if first_idx is None:
                    first_idx = idx
                last_idx = idx

        if not span_tokens:
            return None

        collected = []
        for token in span_tokens:
            clean = strip_token(token.text)
            lowered = clean.lower() if clean else ""

            if self._should_skip_token(clean, lowered):
                continue

            if self._is_name_like(clean) or self._is_initials_token(clean):
                collected.append(clean)

        if len(collected) < MIN_NAME_TOKENS and last_idx is not None:
            collected = self._try_extend_with_next_tokens(
                doc.tokens, last_idx, collected
            )

        # NER часто распознаёт «Имя Отчество», не включив фамилию перед ними
        # (или пометив её как LOC). Если спан заканчивается отчеством, а слева
        # стоит подходящее слово с заглавной — это почти наверняка фамилия.
        if (
            len(collected) == 2
            and collected[-1].lower().endswith(("вич", "ич", "вна", "чна"))
            and first_idx is not None
        ):
            collected = self._try_extend_with_prev_tokens(
                doc.tokens, first_idx, collected
            )

        if len(collected) >= MIN_NAME_TOKENS:
            return " ".join(collected)
        return None

    def _should_skip_token(self, clean: str, lowered: str) -> bool:
        """Проверяет, следует ли пропустить токен."""
        return (
            not clean
            or contains_digit(clean)
            or lowered in GENDER_TOKENS
            or lowered in self._trash_words
            or lowered in self._keyword_map
            or lowered in self._study_stop_words
        )

    def _try_extend_with_prev_tokens(
        self, tokens: list[_TokenLike], first_idx: int, collected: list[str]
    ) -> list[str]:
        """Пытается добавить фамилию, стоящую перед распознанным спаном."""
        look_idx = first_idx - 1
        result = list(collected)
        while look_idx >= 0 and len(result) < MAX_NAME_TOKENS:
            token = tokens[look_idx]
            clean = strip_token(token.text)
            lowered = clean.lower() if clean else ""

            if (
                self._should_skip_token(clean, lowered)
                or not self._is_name_like(clean)
                or not clean[0].isupper()
                or self._is_initials_token(clean)
            ):
                break

            result.insert(0, clean)
            look_idx -= 1
        return result

    def _try_extend_with_next_tokens(
        self, tokens: list[_TokenLike], last_idx: int, collected: list[str]
    ) -> list[str]:
        """Пытается расширить имя следующими токенами."""
        look_idx = last_idx + 1
        while look_idx < len(tokens) and len(collected) < MAX_NAME_TOKENS:
            token = tokens[look_idx]
            clean = strip_token(token.text)
            lowered = clean.lower() if clean else ""

            if self._should_skip_token(clean, lowered) or not (
                self._is_name_like(clean) or self._is_initials_token(clean)
            ):
                break

            collected.append(clean)
            look_idx += 1
        return collected

    def _collect_name_parts(self, fact: object) -> list[str]:
        """Собирает части имени из факта."""
        if not fact:
            return []

        name_obj = getattr(fact, "name", None)
        parts = self._parts_from_obj(name_obj)
        if parts:
            return parts

        parts = self._parts_from_obj(fact)
        if parts:
            return parts

        as_dict = getattr(fact, "as_dict", None)
        if callable(as_dict):
            data = as_dict()
        elif isinstance(as_dict, dict):
            data = as_dict
        else:
            data = None

        if isinstance(data, dict):
            name_data = data.get("name") if isinstance(data.get("name"), dict) else data
            if isinstance(name_data, dict):
                dict_parts: list[str | None] = [
                    name_data.get("last"),
                    name_data.get("first"),
                    name_data.get("middle"),
                ]
                return [part for part in dict_parts if part]
        return []

    def _clean_name_text(self, text: str) -> str | None:
        """Очищает текст имени от мусорных слов."""
        tokens = [token for token in TOKEN_SPLIT_PATTERN.split(text) if token]
        filtered = [
            token
            for token in tokens
            if token.lower() not in self._trash_words
            and token.lower() not in self._keyword_map
            and token.lower() not in self._study_stop_words
            and token.lower() not in GENDER_TOKENS
            and not contains_digit(token)
        ]
        if len(filtered) >= MIN_NAME_TOKENS:
            return " ".join(filtered)
        return None

    def _format_initials_name(self, text: str) -> str | None:
        """Форматирует имя с инициалами."""
        tokens = [
            strip_token(token) for token in TOKEN_SPLIT_PATTERN.split(text) if token
        ]

        if len(tokens) < MIN_NAME_TOKENS and len(tokens) == 1:
            token = tokens[0]
            if "." in token and token.count(".") >= 1:
                clean_token = token.replace(".", "")
                if (
                    clean_token.isalpha()
                    and clean_token.isupper()
                    and len(clean_token) >= 2
                ):
                    initials = list(clean_token)
                    return (
                        f"{initials[0]}.{initials[1]}."
                        if len(initials) >= 2
                        else f"{initials[0]}."
                    )

        if not tokens:
            return None

        surname = tokens[0]
        if not self._is_name_like(surname):
            return None

        # Собираем ВСЕ одиночные заглавные буквы после фамилии, не только первые 2
        initials = []
        for token in tokens[1:]:
            clean = token.replace(".", "")
            if clean.isalpha() and clean.isupper():
                if len(clean) == 1:
                    initials.append(clean)
                elif len(clean) == 2:
                    # Если это две заглавные буквы слитно (ИО), разбиваем
                    initials.extend(list(clean))
                elif len(clean) > 2:
                    # Если это полное имя заглавными буквами, берем только первую
                    initials.append(clean[0])
            elif not clean.isupper() and len(clean) > 1:
                # Если это нормальное слово (не инициал), прекращаем сбор инициалов
                break

        if len(initials) >= 1:
            return f"{surname} {'.'.join(initials)}."
        return None

    def _extract_initials_fallback(self, text: str) -> str | None:
        """Извлекает имя с инициалами в качестве запасного варианта."""
        match = INITIALS_PATTERN.search(text)
        if not match:
            match = INITIALS_DOTS_PATTERN.search(text)
        if not match:
            match = INITIALS_COMPACT_PATTERN.search(text)
        if not match:
            return None

        surname = match.group(1)
        if len(match.groups()) == 2:
            initials = list(match.group(2))
        else:
            initials = [match.group(2), match.group(3)]

        if surname.lower() in self._trash_words or surname.lower() in self._keyword_map:
            return None

        return f"{surname} {initials[0]}.{initials[1]}."

    def _extract_standalone_name_fallback(self, text: str) -> str | None:
        """Последний резерв: ищет одиночное капитализированное русское слово.

        Используется когда Natasha не нашла PER и нет формата 'Фамилия И.О.'.
        К этому моменту из текста уже удалены даты, пол, ключевые слова исследований.
        """
        standalone = re.compile(r"(?<!\S)([А-ЯЁ][а-яё]{2,}(?:-[А-ЯЁа-яё]+)*)(?!\S)")
        for match in standalone.finditer(text):
            word = match.group(1)
            if (
                word.lower() not in self._trash_words
                and word.lower() not in self._keyword_map
                and word.lower() not in self._study_stop_words
            ):
                return word
        return None

    def _parts_from_obj(self, obj: object) -> list[str]:
        """Извлекает части имени из объекта."""
        if not obj:
            return []
        parts: list[str | None] = [
            getattr(obj, "last", None),
            getattr(obj, "first", None),
            getattr(obj, "middle", None),
        ]
        return [part for part in parts if part]

    def _is_name_like(self, token: str) -> bool:
        """Проверяет, похож ли токен на имя."""
        return bool(NAME_LIKE_PATTERN.match(token))

    def _is_initials_token(self, token: str) -> bool:
        """Проверяет, является ли токен инициалами."""
        return token.isalpha() and token.isupper() and len(token) <= MAX_INITIALS_LENGTH
