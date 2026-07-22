"""Парсер медицинских сообщений из неструктурированного текста.

Рефакторинг v2.2: Логика извлечения вынесена в модуль extractors.
MedicalParser теперь является оркестратором, делегируя работу специализированным экстракторам.
"""

from __future__ import annotations

import re
from typing import NotRequired, TypedDict

from .extractors import (
    DateExtractor,
    GenderExtractor,
    NameExtractor,
    StudyExtractor,
    normalize_whitespace,
    sanitize_text,
)
from .logging_config import LoggerMixin
from .nlp_models import NLPModelsManager
from .study_dictionary import (
    STUDY_MAP,
    StudyResources,
    classify_study,
    extract_anamnesis,
)


class ParseResult(TypedDict):
    """Результат парсинга медицинского текста.

    Единственный источник истины по набору ключей — parse() и
    _create_empty_result() обязаны возвращать одинаковую структуру.
    """

    # Patient info
    patient_name: str | None
    patient_short: str | None
    birth_date: str | None
    age: str | None
    sex: str | None
    gender: str | None  # Backward compatibility (== sex)
    sex_suffix: str | None
    # Study info
    study_id: str | None
    study_type: str | None
    main_template_key: str | None
    study_internal_id: str | None
    modifiers: list[str]
    is_contrast: bool
    detected_modality: str | None
    # Resources
    resources: StudyResources | None
    # Text
    anamnesis: str | None
    description: str | None
    conclusion: str | None
    # Код ошибки для поддержки (только при сбое парсинга)
    error_code: NotRequired[str]


# ✅ ИСПРАВЛЕНИЕ #4: Custom exceptions для парсинга
class ParsingError(Exception):
    """Базовое исключение при ошибке парсинга."""

    pass


class ParserValidationError(ParsingError):
    """Ошибка валидации входных данных парсера."""

    pass


# Паттерны подозрительного ввода: логируются, но не прерывают парсинг
_SUSPICIOUS_PATTERNS = [
    (
        re.compile(
            r"(?:union|select|insert|delete|drop|exec|script|javascript)", re.IGNORECASE
        ),
        "SQL-like injection",
    ),
    (re.compile(r"[<>\"'`]"), "HTML/SQL special chars"),
]


class MedicalParser(LoggerMixin):
    """Извлекает ключевые данные пациента из строки.

    Оркестрирует работу специализированных экстракторов:
    - DateExtractor: даты рождения, возраст
    - GenderExtractor: пол пациента
    - StudyExtractor: ID и типы исследований
    - NameExtractor: ФИО пациента
    """

    def __init__(
        self,
        study_keywords: list[str],
        trash_words: list[str],
        study_stop_words: list[str] | None = None,
    ) -> None:
        """✅ СРЕДНЕЕ ИСПРАВЛЕНИЕ #15: Инициализирует парсер с валидацией входных данных.

        Args:
            study_keywords: Список ключевых слов для типов исследований
            trash_words: Список слов для исключения из обработки
            study_stop_words: Список стоп-слов для исследований

        Raises:
            ValueError: Если study_keywords пусто или имеет неверный формат
        """
        # ✅ Валидация входных параметров
        if not study_keywords:
            raise ValueError("❌ study_keywords cannot be empty")

        if not isinstance(study_keywords, list):
            raise ValueError("❌ study_keywords must be a list")

        if not all(isinstance(kw, str) for kw in study_keywords):
            raise ValueError("❌ All study_keywords must be strings")

        if not trash_words:
            self.logger.warning("⚠️ trash_words is empty, using default")
            trash_words = ["пациент", "дата"]

        # Преобразуем списки в множества для экстракторов
        trash_words_set = {
            word.lower() for word in trash_words if isinstance(word, str)
        }
        study_stop_words_set = {
            word.lower() for word in (study_stop_words or []) if isinstance(word, str)
        }

        # NLPModelsManager — thread-safe singleton с lazy loading:
        # модели загружаются один раз при первом обращении
        self._nlp_manager = NLPModelsManager()

        # Инициализация экстракторов
        self._date_extractor = DateExtractor()
        self._gender_extractor = GenderExtractor()
        self._study_extractor = StudyExtractor(
            study_keywords, trash_words_set, study_stop_words_set
        )
        self._name_extractor = NameExtractor(
            self._nlp_manager,
            trash_words_set,
            self._study_extractor.get_keyword_map(),
            study_stop_words_set,
        )

        self.logger.info(
            "✅ MedicalParser initialized with %d keywords", len(study_keywords)
        )

    def parse(self, text: str, default_modality: str = "МРТ") -> ParseResult:
        """Возвращает словарь с полями пациента с валидацией входных данных.

        ✅ ИСПРАВЛЕНИЕ #4: Добавлена валидация для защиты от атак и ошибок ввода.

        Args:
            text: Входной текст для парсинга
            default_modality: Модальность по умолчанию (из тумблера UI)

        Returns:
            Словарь с извлеченными полями

        Raises:
            ParserValidationError: Если входные данные невалидны
            ParsingError: Если произошла ошибка при парсинге
        """
        # ✅ ИСПРАВЛЕНИЕ #4: TYPE VALIDATION
        if not isinstance(text, str):
            raise ParserValidationError(f"text must be str, got {type(text).__name__}")

        # ✅ ИСПРАВЛЕНИЕ #4: LENGTH VALIDATION
        MAX_TEXT_LENGTH = 10000  # 10KB максимум
        if len(text) > MAX_TEXT_LENGTH:
            raise ParserValidationError(
                f"Text length {len(text)} exceeds maximum {MAX_TEXT_LENGTH}"
            )

        # ✅ ИСПРАВЛЕНИЕ #4: EMPTY CHECK
        if not text or not text.strip():
            self.logger.warning("Empty text provided to parser")
            return self._create_empty_result()

        # ✅ ИСПРАВЛЕНИЕ #4: ENCODING CHECK
        try:
            text.encode("utf-8")
        except UnicodeEncodeError as e:
            raise ParserValidationError(f"Invalid UTF-8 encoding: {e}") from e

        # ✅ ИСПРАВЛЕНИЕ #4: NULL BYTE CHECK
        if "\x00" in text:
            raise ParserValidationError("Null bytes detected in input")

        # ✅ ИСПРАВЛЕНИЕ #4: NORMALIZE
        text = text.strip()

        # ✅ ИСПРАВЛЕНИЕ #4: LOG BUT CONTINUE FOR SUSPICIOUS PATTERNS
        # (Парсер должен быть resilient к ошибочному вводу)
        for pattern, pattern_label in _SUSPICIOUS_PATTERNS:
            if pattern.search(text):
                self.logger.warning(
                    "⚠️ Suspicious pattern detected (%s) but continuing parsing",
                    pattern_label,
                )
                # Не выбрасываем исключение, парсер должен быть устойчивым

        self.logger.debug(
            "Starting text parsing: %s", text[:100] + "..." if len(text) > 100 else text
        )

        # Step 1: Normalize
        normalized = normalize_whitespace(sanitize_text(text))

        # Step 2: Extract date with validation (DESTRUCTION)
        birth_date, normalized = self._date_extractor.extract_date(normalized)
        birth_date = self._date_extractor.validate_date(birth_date)

        # Calculate age from birth date
        age = self._date_extractor.calculate_age(birth_date) if birth_date else None

        # Step 3: Extract gender (before name to avoid conflicts)
        gender, normalized = self._gender_extractor.extract_gender(normalized)
        sex_suffix = self._gender_extractor.get_sex_suffix(gender)

        # Step 4: Extract study ID (DESTRUCTION)
        study_id, normalized = self._study_extractor.extract_study_id(
            normalized, birth_date
        )

        # Step 5: Extract volume (if present)
        _, normalized = self._study_extractor.extract_volume(normalized)

        # Step 6: Study classification via STUDY_MAP (includes contrast detection)
        study_result, normalized = classify_study(normalized, default_modality)

        # Also run legacy keyword extraction for backward compatibility
        study_types, normalized = self._study_extractor.extract_study_types(normalized)

        # Build display_title with legacy keywords if needed.
        # Синонимы уже найденных зон не дублируем: "МРТ крестца и копчика"
        # не должен давать "..., Копчик" от легаси-экстрактора
        found_zone_keywords = {
            kw
            for zone_id in study_result["all_zones"] + study_result["modifiers"]
            for kw in STUDY_MAP[zone_id]["keywords"]
        }
        display_title = study_result["display_title"]
        for st in study_types:
            if not st or st in display_title:
                continue
            if any(st.lower().startswith(kw) for kw in found_zone_keywords):
                continue
            display_title = f"{display_title}, {st}" if display_title else st

        # Step 7: Extract patient name (after study types removed)
        patient_name = self._name_extractor.extract_patient_name(normalized)

        # Generate short name (Фамилия И.О.)
        patient_short = (
            self._name_extractor.format_patient_short(patient_name)
            if patient_name
            else None
        )

        # Fallback: вывод пола из отчества, если явного маркера не было
        if gender is None and patient_name:
            gender = self._gender_extractor.infer_gender_from_name(patient_name)
            sex_suffix = self._gender_extractor.get_sex_suffix(gender)

        # Step 8: Anamnesis extraction (Blacklist approach on remaining text)
        remaining_for_anamnesis = self._remove_patient_name_from_text(
            normalized, patient_name
        )
        anamnesis = extract_anamnesis(remaining_for_anamnesis)

        # Загружаем описание и заключение из соответствующих ресурсов
        # Приоритет: DOCX > TXT
        template_key = study_result["main_template_key"]
        description = self._load_fragment_text(template_key, "description")
        conclusion = self._load_fragment_text(template_key, "conclusion")

        result: ParseResult = {
            # Patient info
            "patient_name": patient_name,
            "patient_short": patient_short,
            "birth_date": birth_date,
            "age": age,
            "sex": gender,
            "gender": gender,  # Backward compatibility
            "sex_suffix": sex_suffix,
            # Study info
            "study_id": study_id,
            "study_type": display_title if display_title else None,
            "main_template_key": study_result["main_template_key"],
            "study_internal_id": (
                ",".join(study_result["all_zones"])
                if study_result["all_zones"]
                else None
            ),
            "modifiers": study_result["modifiers"],
            "is_contrast": study_result["is_contrast"],
            "detected_modality": study_result["detected_modality"],
            # Resources
            "resources": (
                study_result["resources"] if study_result["resources"]["desc"] else None
            ),
            # Anamnesis
            "anamnesis": anamnesis,
            "description": description,  # Используем только шаблонное описание
            "conclusion": conclusion,  # Используем шаблонное заключение, если доступно
        }

        self.logger.debug("Parsing completed: %s", result)
        return result

    def _load_fragment_text(self, template_key: str | None, kind: str) -> str | None:
        """Загружает текст фрагмента (description/conclusion) для ключа шаблона.

        Приоритет: DOCX (извлекается plain text) > TXT.

        Args:
            template_key: Ключ шаблона (например 'brain') или None
            kind: 'description' или 'conclusion'

        Returns:
            Текст фрагмента или None если ключ не задан
        """
        if not template_key:
            return None

        # Commercial report templates are intentionally excluded from this repository.
        return None
    def _remove_patient_name_from_text(
        self, text: str, patient_name: str | None
    ) -> str:
        """Удаляет имя пациента из текста для извлечения анамнеза.

        Args:
            text: Текст для обработки
            patient_name: Имя пациента для удаления

        Returns:
            Текст без имени пациента
        """
        if not patient_name:
            return text

        # Удаляем форматированное имя
        result = text.replace(patient_name, " ")

        # Удаляем также отдельные части имени
        for part in patient_name.replace(".", "").split():
            if len(part) > 1:  # Не удаляем одиночные инициалы
                result = re.sub(
                    rf"\b{re.escape(part)}\b", " ", result, flags=re.IGNORECASE
                )

        return result

    def _create_empty_result(self) -> ParseResult:
        """✅ ИСПРАВЛЕНИЕ #4: Создает пустой результат парсинга.

        Используется когда парсинг не удался или текст пуст.
        """
        return {
            "patient_name": None,
            "patient_short": None,
            "birth_date": None,
            "age": None,
            "sex": None,
            "gender": None,
            "sex_suffix": None,
            "study_id": None,
            "study_type": None,
            "main_template_key": None,
            "study_internal_id": None,
            "modifiers": [],
            "is_contrast": False,
            "detected_modality": None,
            "resources": None,
            "anamnesis": None,
            "description": None,
            "conclusion": None,
        }
