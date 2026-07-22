from .parser_engine import MedicalParser
from .study_dictionary import STUDY_MAP

DEFAULT_STUDY_KEYWORDS = [keyword for entry in STUDY_MAP.values() for keyword in entry["keywords"]]
DEFAULT_TRASH_WORDS = ["пациент", "дата", "рождения", "исследование", "номер", "тел", "возраст", "лет", "id", "описание"]
DEFAULT_STUDY_STOP_WORDS = ["id", "ид", "исследование", "номер", "описание", "протокол", "полости"]

def create_parser() -> MedicalParser:
    """Create a parser configured with the bundled medical dictionary."""
    return MedicalParser(DEFAULT_STUDY_KEYWORDS, DEFAULT_TRASH_WORDS, DEFAULT_STUDY_STOP_WORDS)
