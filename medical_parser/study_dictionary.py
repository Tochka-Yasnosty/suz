"""Словарь типов медицинских исследований для Clear Docs v2.1.

Содержит STUDY_MAP с ключевыми словами, весами, типами (zone/modifier) и ресурсами.
Реализует систему приоритетов для определения основного шаблона.
"""

from __future__ import annotations

import re
from typing import Literal, TypedDict


class StudyResources(TypedDict):
    """Пути к файлам описания и заключения."""

    desc: str
    concl: str


class StudyEntry(TypedDict):
    """Запись типа исследования с системой весов."""

    display_name: str  # "МРТ гипофиза" (полное название с модальностью)
    keywords: list[str]  # Ключевые слова для поиска
    resources: StudyResources  # Пути к txt шаблонам
    study_type: Literal[
        "zone", "modifier"
    ]  # zone = зона тела, modifier = режим/добавка
    weight: int  # Приоритет (больше = важнее)
    region: str  # Область тела для логики поглощения


# Ключевые слова для определения модальности (МРТ/КТ)
# МРТ - основной тип исследования, КТ - только если явно указано
MODALITY_KEYWORDS: dict[str, list[str]] = {
    "МРТ": ["мрт", "mr", "mri", "магнитн", "томограф"],
    "КТ": ["кт", "ct", "мскт", "скт"],  # Только явные указания КТ, без "компьютерн"
}

# Ключевые слова для контраста
CONTRAST_KEYWORDS: list[str] = [
    "контраст",
    "контрастир",
    "гадовист",
    "омнискан",
    "магневист",
    "дотарем",
    "ультравист",
    "омнипак",
    "примовист",
    "в/в",
    "+к",
    "усилен",
    "болюс",
    "с ку",
    "с к/у",
]

# Ключевые слова-показания: определяют зону, но остаются в тексте
# (это диагноз/цель исследования — должны попасть в анамнез, а не удалиться)
NON_CONSUMING_KEYWORDS: frozenset[str] = frozenset(
    {
        "сакроилеит",
        "сакроилиит",
    }
)

# Стоп-слова для анамнеза (бюрократия)
ANAMNESIS_STOP_WORDS: list[str] = [
    "cito",
    "urgens",
    "срочно",
    "пациент",
    "фио",
    "направлен",
    "цель",
    "обследование",
    "тел",
    "диск",
    "пленка",
    "архив",
    "номер",
    "протокол",
    "описание",
    "заключение",
    "врач",
    "доктор",
    "кабинет",
    "прием",
    "регистратур",
    "поликлиник",
    "больниц",
    "клиник",
]


# Глобальный словарь исследований v2.1 с весами
STUDY_MAP: dict[str, StudyEntry] = {
    # =================== ГОЛОВА И ШЕЯ ===================
    # Базовая зона - головной мозг (низкий приоритет)
    "brain": {
        "display_name": "МРТ головного мозга",
        "keywords": [
            "гм",
            "головн мозг",  # "головной мозг", "головного мозга"
            "голову",
            "мозга",
            "интракраниальн",
            "церебральн",
            "brain",
            "head",
        ],
        "resources": {"desc": "brain_desc.txt", "concl": "brain_concl.txt"},
        "study_type": "zone",
        "weight": 10,
        "region": "head",
    },
    # Специфичные зоны головы (высокий приоритет - поглощают brain)
    "pituitary": {
        "display_name": "МРТ гипофиза",
        "keywords": ["гипофиз", "турецк", "седл", "хиазм", "селярн", "sella", "хсо"],
        "resources": {"desc": "pituitary_desc.txt", "concl": "pituitary_concl.txt"},
        "study_type": "zone",
        "weight": 50,
        "region": "head",
    },
    "orbits": {
        "display_name": "МРТ орбит",
        "keywords": ["орбит", "глазниц", "зрительн", "глазн"],
        "resources": {"desc": "orbits_desc.txt", "concl": "orbits_concl.txt"},
        "study_type": "zone",
        "weight": 50,
        "region": "head",
    },
    "sinuses": {
        "display_name": "МРТ придаточных пазух носа",
        "keywords": ["ппн", "пазух", "синус", "гаймор"],
        "resources": {"desc": "sinuses_desc.txt", "concl": "sinuses_concl.txt"},
        "study_type": "zone",
        "weight": 50,
        "region": "head",
    },
    "inner_ear": {
        "display_name": "МРТ мосто-мозжечковых углов",
        "keywords": ["мму", "мосто", "мозжечков", "слухов", "проход", "улитк"],
        "resources": {"desc": "inner_ear_desc.txt", "concl": "inner_ear_concl.txt"},
        "study_type": "zone",
        "weight": 50,
        "region": "head",
    },
    # Ангиография (отдельная зона - самостоятельное исследование)
    "angiography": {
        "display_name": "МР-ангиография",
        "keywords": ["мра", "ангио", "angio", "артерии", "вены", "сосуды", "бца"],
        "resources": {"desc": "angio_desc.txt", "concl": "angio_concl.txt"},
        "study_type": "zone",  # Теперь зона, а не модификатор
        "weight": 45,  # Высокий приоритет, но ниже специфичных зон
        "region": "any",  # Может быть в любом регионе
    },
    # =================== ПОЗВОНОЧНИК ===================
    "spine_cervical": {
        "display_name": "МРТ шейного отдела позвоночника",
        "keywords": [
            "шоп",
            "шейн отдел позвоночн",
            "шейн отдел",
            "шейн",
            "шеи",
            "с1",
            "c1",
            "цервикальн",
            "cervical",
        ],
        "resources": {
            "desc": "spine_cervical_desc.txt",
            "concl": "spine_cervical_concl.txt",
        },
        "study_type": "zone",
        "weight": 30,
        "region": "spine",
    },
    "spine_thoracic": {
        "display_name": "МРТ грудного отдела позвоночника",
        "keywords": [
            "гоп",
            "грудн отдел позвоночн",
            "грудн отдел",
            "грудн",
            "th1",
            "thoracic",
        ],
        "resources": {
            "desc": "spine_thoracic_desc.txt",
            "concl": "spine_thoracic_concl.txt",
        },
        "study_type": "zone",
        "weight": 30,
        "region": "spine",
    },
    "spine_lumbar": {
        "display_name": "МРТ пояснично-крестцового отдела позвоночника",
        "keywords": [
            "поп",
            "пкоп",
            "пояснично-крестцов отдел позвоночн",
            "пояснично-крестцов отдел",
            "пояснично-крестцов",  # длиннее "крестц" — не даёт ложный sacrum
            "поясничн отдел позвоночн",
            "поясничн отдел",
            "поясниц",
            "поясничн",
            "l1",
            "lumbar",
            "l-s",
        ],
        "resources": {
            "desc": "spine_lumbar_desc.txt",
            "concl": "spine_lumbar_concl.txt",
        },
        "study_type": "zone",
        "weight": 30,
        "region": "spine",
    },
    "sacrum": {
        "display_name": "МРТ крестца и копчика",
        "keywords": [
            "коп",
            "копчик",
            "крестц отдел позвоночн",
            "крестц отдел",
            "крестец",
            "крестц",  # покрывает "крестца", "крестцовый", "крестцово..."
            "sacrum",
            "coccyx",
        ],
        "resources": {"desc": "sacrum_desc.txt", "concl": "sacrum_concl.txt"},
        "study_type": "zone",
        "weight": 40,
        "region": "spine",
    },
    "sacroiliac": {
        "display_name": "МРТ крестцово-подвздошных сочленений",
        "keywords": [
            "кпс",
            "крестцово-подвздош сочленен",
            "крестцово-повздош сочленен",  # частая опечатка в направлениях
            "крестцово-подвздош",
            "крестцово-повздош",
            "илеосакральн сочленен",
            "илиосакральн сочленен",
            "илеосакральн",
            "илиосакральн",
            "сакроилеит",
            "сакроилиит",
            "sacroiliac",
        ],
        "resources": {"desc": "sacroiliac_desc.txt", "concl": "sacroiliac_concl.txt"},
        "study_type": "zone",
        # Отдельный регион: КПС не поглощается позвоночником и не поглощает его,
        # "ПОП и КПС" должны давать обе зоны
        "weight": 40,
        "region": "sacroiliac",
    },
    "whole_spine": {
        "display_name": "МРТ всего позвоночника",
        "keywords": [
            "весь позвоночник",
            "всего позвоночник",
            "тотальн",
            "онкопоиск позвоночн",
        ],
        "resources": {"desc": "whole_spine_desc.txt", "concl": "whole_spine_concl.txt"},
        "study_type": "zone",
        "weight": 60,  # Поглощает отдельные отделы
        "region": "spine",
    },
    # =================== СУСТАВЫ ===================
    "knee": {
        "display_name": "МРТ коленного сустава",
        "keywords": [
            "кс",
            "колен",
            "коленк",
            "knee",
            "лкс",
            "пкс",
            "левого колен",
            "правого колен",
            "левое колено",
            "правое колено",
            "левый коленн",
            "правый коленн",
        ],
        "resources": {"desc": "knee_desc.txt", "concl": "knee_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_lower",
    },
    "shoulder": {
        "display_name": "МРТ плечевого сустава",
        "keywords": ["плеч", "плечевог", "shoulder", "пс"],
        "resources": {"desc": "shoulder_desc.txt", "concl": "shoulder_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_upper",
    },
    "hip": {
        "display_name": "МРТ тазобедренных суставов",
        "keywords": ["тбс", "тазобедр", "hip"],
        "resources": {"desc": "hip_desc.txt", "concl": "hip_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_lower",
    },
    "ankle": {
        "display_name": "МРТ голеностопного сустава",
        "keywords": ["гсс", "голеностоп", "лодыжк", "ankle"],
        "resources": {"desc": "ankle_desc.txt", "concl": "ankle_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_lower",
    },
    "foot": {
        "display_name": "МРТ стопы",
        "keywords": ["стоп", "плюсн", "foot"],
        "resources": {"desc": "foot_desc.txt", "concl": "foot_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_lower",
    },
    "elbow": {
        "display_name": "МРТ локтевого сустава",
        "keywords": ["локт", "локтев", "elbow", "лс"],
        "resources": {"desc": "elbow_desc.txt", "concl": "elbow_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_upper",
    },
    "wrist": {
        "display_name": "МРТ лучезапястного сустава и кисти",
        "keywords": ["лзс", "лучезапяст", "кист", "запясть", "wrist", "hand"],
        "resources": {"desc": "wrist_desc.txt", "concl": "wrist_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "joint_upper",
    },
    # =================== ЖИВОТ И ТАЗ ===================
    "abdomen": {
        "display_name": "МРТ органов брюшной полости",
        "keywords": [
            "обп",
            "брюшн",
            "живот",
            "печен",
            "поджелудочн",
            "селезенк",
            "abdomen",
        ],
        "resources": {"desc": "abdomen_desc.txt", "concl": "abdomen_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "abdomen",
    },
    "pelvis": {
        "display_name": "МРТ органов малого таза",
        "keywords": [
            "омт",
            "малог",
            "таз",
            "матк",
            "простат",
            "яичник",
            "мочевой",
            "pelvis",
        ],
        "resources": {"desc": "pelvis_desc.txt", "concl": "pelvis_concl.txt"},
        "study_type": "zone",
        "weight": 30,
        "region": "pelvis",
    },
    "rectum": {
        "display_name": "МРТ прямой кишки",
        "keywords": ["прям", "кишк", "rectum"],
        "resources": {"desc": "rectum_desc.txt", "concl": "rectum_concl.txt"},
        "study_type": "zone",
        "weight": 50,  # Специфичнее чем таз
        "region": "pelvis",
    },
    "soft_tissues": {
        "display_name": "МРТ мягких тканей",
        "keywords": ["мт", "мягк", "ткан", "soft"],
        "resources": {
            "desc": "soft_tissues_desc.txt",
            "concl": "soft_tissues_concl.txt",
        },
        "study_type": "zone",
        "weight": 20,
        "region": "any",
    },
    # Нервные сплетения. Ключи длиннее, чем "плеч" (shoulder) и "крестцов"
    # (sacrum), поэтому занимают фразу первыми — "плечевое сплетение" не
    # уезжает в плечевой сустав, а "пояснично-крестцовые сплетения" в крестец.
    "plexus": {
        "display_name": "МРТ сплетений",
        "keywords": [
            "пояснично-крестцов сплетен",
            "плечев сплетен",
            "поясничн сплетен",
            "крестцов сплетен",
            "сплетен",
            "плексопат",
            "plexus",
        ],
        "resources": {"desc": "plexus_desc.txt", "concl": "plexus_concl.txt"},
        "study_type": "zone",
        "weight": 40,
        "region": "any",
    },
}


def _build_keyword_patterns() -> list[tuple[re.Pattern[str], str, StudyEntry, str]]:
    """Строит отсортированные паттерны для поиска ключевых слов.

    Использует prefix matching для русских слов - 'гипофиз' совпадет с
    'гипофиза', 'гипофизом' и т.д.
    Для коротких слов (<= 2 символов) использует exact word matching,
    чтобы избежать ложных срабатываний (например, 'кс' в 'Ксения').
    """
    patterns: list[tuple[re.Pattern[str], str, StudyEntry, str]] = []
    keyword_pairs: list[tuple[str, str, StudyEntry]] = []

    for internal_id, entry in STUDY_MAP.items():
        for keyword in entry["keywords"]:
            keyword_pairs.append((keyword, internal_id, entry))

    # Сортируем по длине (longer first)
    keyword_pairs.sort(key=lambda x: len(x[0]), reverse=True)

    for keyword, internal_id, entry in keyword_pairs:
        escaped = re.escape(keyword)
        if len(keyword) <= 2:
            # Для коротких слов: не должно быть букв/цифр вокруг.
            # Пунктуация и пробелы допустимы — "КС." или "КС," тоже распознаётся.
            # При этом "кс" внутри "Ксения" не срабатывает (после "с" идёт буква "е").
            pattern = re.compile(
                rf"(?<![А-Яа-яЁёA-Za-z0-9]){escaped}(?![А-Яа-яЁёA-Za-z0-9])",
                flags=re.IGNORECASE,
            )
        else:
            # Prefix matching: допускаем русские окончания после ключевого слова.
            # Для многословных ключей окончания допустимы у каждого слова:
            # "крестцово-подвздош сочленен" -> "крестцово-подвздошных сочленений"
            body = r"\s+".join(
                re.escape(token) + r"[А-Яа-яЁёA-Za-z0-9_]*" for token in keyword.split()
            )
            pattern = re.compile(
                rf"(?<![А-Яа-яЁёA-Za-z0-9_]){body}",
                flags=re.IGNORECASE,
            )
        patterns.append((pattern, internal_id, entry, keyword))

    return patterns


_KEYWORD_PATTERNS = _build_keyword_patterns()


class StudyClassificationResult(TypedDict):
    """Результат классификации исследования."""

    main_template_key: str | None  # Основной шаблон (победитель по весу)
    display_title: str  # "МРТ гипофиза, МР-ангиография"
    all_zones: list[str]  # Все найденные зоны
    modifiers: list[str]  # Режимы/добавки
    is_contrast: bool  # Наличие контраста
    detected_modality: str  # МРТ (по умолчанию) или КТ
    resources: StudyResources  # Ресурсы основного шаблона


def detect_contrast(text: str) -> tuple[bool, str]:
    """Определяет наличие контраста.

    Returns:
        Кортеж (is_contrast, текст без слов контраста)
    """
    text_lower = text.lower()
    is_contrast = False
    remaining = text

    for kw in CONTRAST_KEYWORDS:
        if kw in text_lower:
            is_contrast = True
            # Удаляем ключевое слово из текста
            pattern = re.compile(re.escape(kw), flags=re.IGNORECASE)
            remaining = pattern.sub(" ", remaining)

    return is_contrast, re.sub(r"\s+", " ", remaining).strip()


def classify_study(
    text: str, default_modality: str = "МРТ"
) -> tuple[StudyClassificationResult, str]:
    """Классифицирует тип исследования с системой приоритетов.

    Args:
        text: Текст для классификации
        default_modality: Модальность по умолчанию (из тумблера UI)

    Returns:
        Кортеж (результат классификации, оставшийся текст)
    """
    # Тумблер МРТ/КТ — мастер-контроль. Текстовое детектирование не перебивает выбор врача.
    modality = default_modality

    # Определяем контраст
    is_contrast, text = detect_contrast(text)

    found_zones: dict[str, StudyEntry] = {}
    found_modifiers: dict[str, StudyEntry] = {}
    to_remove: list[tuple[int, int]] = []

    # Шаг 1. Кандидаты: для каждого ключевого слова — первое валидное вхождение.
    # _KEYWORD_PATTERNS отсортированы длинными вперёд, поэтому порядок зон в
    # candidate_order отражает специфичность их самого длинного найденного ключа.
    candidates: dict[str, list[tuple[int, int, str]]] = {}
    candidate_order: list[str] = []

    for pattern, internal_id, _entry, keyword in _KEYWORD_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.start(), match.end()

            # Проверяем, не является ли найденное слово частью имени
            # Если вокруг слова заглавные буквы - это имя, пропускаем
            if _check_if_part_of_name(text, start, end, keyword):
                continue

            candidates.setdefault(internal_id, []).append((start, end, keyword))
            if internal_id not in candidate_order:
                candidate_order.append(internal_id)
            break

    # Шаг 2. Клеймим по одному вхождению на зону. Специфичные зоны первыми:
    # их длинные ключи занимают участок, и "крестцов" не срабатывает внутри
    # "крестцово-подвздошных". Внутри зоны берём самое раннее вхождение —
    # назначение стоит в начале строки, а совпадения в анамнезе
    # ("гемангиома печени" при ОБП) остаются нетронутыми.
    for internal_id in candidate_order:
        entry = STUDY_MAP[internal_id]
        registered = False

        # При равном старте длинное совпадение приоритетнее короткого
        for start, end, keyword in sorted(
            candidates[internal_id], key=lambda c: (c[0], -c[1])
        ):
            # Участок уже занят более специфичной зоной
            if any(start < e and s < end for s, e in to_remove):
                continue

            registered = True
            if keyword in NON_CONSUMING_KEYWORDS:
                # Показание (сакроилеит): определяет зону, но остаётся
                # в тексте и уходит в анамнез — ищем дальше удаляемый ключ
                continue

            to_remove.append((start, end))
            break

        if registered:
            if entry["study_type"] == "zone":
                found_zones[internal_id] = entry
            else:
                found_modifiers[internal_id] = entry

    # Применяем логику поглощения для зон одного региона
    main_zones = _apply_absorption_logic(found_zones)

    # Определяем основной шаблон
    main_template_key = None
    main_resources: StudyResources = {"desc": "", "concl": ""}

    if main_zones:
        # Берем зону с максимальным весом
        main_template_key = max(
            main_zones.keys(), key=lambda k: main_zones[k]["weight"]
        )
        main_resources = STUDY_MAP[main_template_key]["resources"]

    # Формируем заголовок
    display_parts = []
    for zone_id in main_zones:
        name = STUDY_MAP[zone_id]["display_name"]
        # Заменяем модальность если известна
        if modality and name.startswith("МРТ "):
            name = f"{modality} " + name[4:]
        display_parts.append(name)

    for mod_id in found_modifiers:
        display_parts.append(STUDY_MAP[mod_id]["display_name"])

    display_title = ", ".join(display_parts) if display_parts else ""

    # Удаляем найденные слова из текста
    to_remove.sort(key=lambda x: x[0], reverse=True)
    remaining = text
    for start, end in to_remove:
        remaining = remaining[:start] + " " * (end - start) + remaining[end:]
    remaining = re.sub(r"\s+", " ", remaining).strip()

    result: StudyClassificationResult = {
        "main_template_key": main_template_key,
        "display_title": display_title,
        "all_zones": list(main_zones.keys()),
        "modifiers": list(found_modifiers.keys()),
        "is_contrast": is_contrast,
        "detected_modality": modality,
        "resources": main_resources,
    }

    return result, remaining


def _apply_absorption_logic(zones: dict[str, StudyEntry]) -> dict[str, StudyEntry]:
    """Применяет логику поглощения: специфичные зоны поглощают общие.

    Например, pituitary (weight=50) поглощает brain (weight=10) в регионе head.
    """
    if not zones:
        return zones

    # Группируем по регионам
    by_region: dict[str, dict[str, StudyEntry]] = {}
    for zone_id, entry in zones.items():
        region = entry["region"]
        if region not in by_region:
            by_region[region] = {}
        by_region[region][zone_id] = entry

    result: dict[str, StudyEntry] = {}

    for region, region_zones in by_region.items():
        if region == "any":
            # "any" регион не участвует в поглощении
            result.update(region_zones)
            continue

        if len(region_zones) == 1:
            result.update(region_zones)
        else:
            # Специфичная зона (больший вес) поглощает общую (меньший вес).
            # Равновесные зоны равноправны: "ШОП ГОП ПОП" — три отдела, не один
            max_weight = max(entry["weight"] for entry in region_zones.values())
            for zone_id, entry in region_zones.items():
                if entry["weight"] == max_weight:
                    result[zone_id] = entry

    return result


def extract_anamnesis(text: str) -> str | None:
    """Извлекает анамнез из оставшегося текста (Blacklist подход).

    Удаляет телефоны, стоп-слова. Всё что осталось - это анамнез.
    """
    if not text:
        return None

    # 1. Удаляем телефоны
    text = re.sub(r"[\+\(]?[0-9][0-9\-\(\)\s]{8,}[0-9]", "", text)

    # 2. Удаляем стоп-слова
    stop_pattern = (
        r"\b(" + "|".join(re.escape(w) for w in ANAMNESIS_STOP_WORDS) + r")\b"
    )
    text = re.sub(stop_pattern, " ", text, flags=re.IGNORECASE)

    # 3. Чистим спецсимволы, но оставляем важные для медицины знаки
    # Разрешаем: буквы, цифры, пробелы, точки, запятые, дефисы, слеши
    # А также: %, °, ", ', (, ), +, №
    text = re.sub(r'[^\w\s\.,\-\/%°"\'\(\)\+№]', "", text)

    # 4. Удаляем остаточные фрагменты (одиночные заглавные буквы, изолированные +)
    # Это остатки после удаления ключевых слов и имен
    clean_text = " ".join(text.split())

    # Удаляем одиночные заглавные буквы (А, В, Д и т.д. - остатки инициалов)
    clean_text = re.sub(r"\b[А-ЯЁA-Z]\b", "", clean_text)

    # Удаляем изолированные символы + (остатки от ШОП+ГОП)
    clean_text = re.sub(r"\s*\+\s*", " ", clean_text)

    # 5. Финальная схлопка пробелов
    clean_text = " ".join(clean_text.split())

    # 6. Проверка минимальной длины
    if len(clean_text) < 3:
        return None

    return clean_text


def _check_if_part_of_name(text: str, start: int, end: int, keyword: str) -> bool:
    """Проверяет, является ли найденное слово частью имени.

    Два критерия:
    1. Prefix matching нашёл слово длиннее ключевого слова, которое начинается с
       заглавной буквы и не является аббревиатурой — вероятно имя/фамилия.
       Пример: "поп" + "ов" → "Попов" (фамилия, не мед. термин).
    2. После или перед найденным словом идёт буква, указывающая на вхождение в слово.
    """
    matched = text[start:end]

    # Критерий 1: совпадение длиннее ключевого слова (prefix matching добавил суффикс)
    # + начинается с заглавной буквы + не полностью заглавное (не аббревиатура)
    # → это скорее всего имя собственное (фамилия/имя с окончанием)
    if len(matched) > len(keyword) and matched[0].isupper() and not matched.isupper():
        return True

    # Критерий 2: после совпадения идёт буква (совпадение — часть более длинного слова)
    if end < len(text):
        char_after = text[end]
        if char_after.isalpha():
            return True

    # Критерий 3: ключевое слово идёт сразу после заглавной буквы (внутри слова)
    # Пропуск пробелов НЕ делаем — нас интересует только непосредственное предшествие
    if start > 0 and not text[start - 1].isspace():
        char_before = text[start - 1]
        if char_before.isalpha() and char_before.isupper():
            return True

    return False
