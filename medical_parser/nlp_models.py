"""Singleton для управления NLP моделями."""

from __future__ import annotations

import threading
import warnings

from natasha import (
    Doc,
    NamesExtractor,
    NewsEmbedding,
    NewsNERTagger,
    Segmenter,
)
from natasha.morph.vocab import MorphVocab

from .logging_config import LoggerMixin

# Suppress pkg_resources deprecation warning from pymorphy2
warnings.filterwarnings(
    "ignore",
    category=UserWarning,
    message="pkg_resources is deprecated as an API",
)


class NLPModelsManager(LoggerMixin):
    """Менеджер NLP моделей с lazy loading и thread safety."""

    _instance: NLPModelsManager | None = None
    _lock = threading.Lock()
    _models_lock = threading.Lock()

    def __new__(cls) -> NLPModelsManager:
        """Создает singleton instance."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Инициализирует менеджер моделей."""
        if not hasattr(self, "_initialized"):
            self._models: dict[str, object] | None = None
            self._initialized = True
            self.logger.debug("NLPModelsManager initialized")

    @property
    def models(self) -> dict[str, object]:
        """Получает модели с ленивой загрузкой."""
        if self._models is None:
            with self._models_lock:
                if self._models is None:
                    self._load_models()
        assert self._models is not None
        return self._models

    def _load_models(self) -> None:
        """Загружает NLP модели."""
        self.logger.info("Loading NLP models (this may take a while)...")
        try:
            import time

            start_time = time.time()

            self.logger.info("Initializing MorphVocab...")
            # Создаем MorphVocab с pymorphy3 (совместим с pymorphy2 API)
            morph_vocab = MorphVocab()

            # Пробуем загрузить NER модели, но если не получится - работаем без них
            try:
                self.logger.info("Loading NewsEmbedding (heavy)...")
                embeddings = NewsEmbedding()

                self.logger.info("Initializing Segmenter and NER...")
                self._models = {
                    "segmenter": Segmenter(),
                    "morph_vocab": morph_vocab,
                    "embeddings": embeddings,
                    "ner_tagger": NewsNERTagger(embeddings),
                    "names_extractor": NamesExtractor(morph_vocab),
                    "ner_available": True,
                }
            except Exception as ner_exc:
                # Без NER распознавание ФИО возвращает пустоту, но исключения
                # не возникает: снаружи это выглядит как «программа не
                # распознаёт текст» вообще без ошибки. Поэтому — error с
                # трассировкой и раскладкой путей: в onefile-сборке веса
                # ищутся внутри распакованного _MEIPASS, и когда их там нет,
                # это единственный способ увидеть причину на машине врача.
                import sys as _sys
                from pathlib import Path as _Path

                try:
                    from natasha.data import NEWS_EMBEDDING as _emb_path

                    _emb_exists = _Path(_emb_path).is_file()
                except Exception:
                    _emb_path, _emb_exists = "<не определён>", False

                self.logger.error(
                    "NER НЕДОСТУПЕН — ФИО распознаваться не будет: %s\n"
                    "  frozen=%s _MEIPASS=%s\n"
                    "  navec=%s (существует: %s)",
                    ner_exc,
                    getattr(_sys, "frozen", False),
                    getattr(_sys, "_MEIPASS", "—"),
                    _emb_path,
                    _emb_exists,
                    exc_info=True,
                )
                # Работаем без NER
                self._models = {
                    "segmenter": Segmenter(),
                    "morph_vocab": morph_vocab,
                    "embeddings": None,
                    "ner_tagger": None,
                    "names_extractor": NamesExtractor(morph_vocab),
                    "ner_available": False,
                }

            duration = time.time() - start_time
            ner_available = self._models.get("ner_available", False)
            self.logger.info(
                "NLP models loaded successfully in %.2fs (NER: %s)",
                duration,
                ner_available,
            )
        except Exception as exc:
            self.logger.error("Failed to load NLP models: %s", exc, exc_info=True)
            raise

    def get_segmenter(self) -> Segmenter:
        """Получает сегментер."""
        return self.models["segmenter"]

    def get_morph_vocab(self) -> MorphVocab:
        """Получает морфологический словарь."""
        return self.models["morph_vocab"]

    def get_ner_tagger(self) -> NewsNERTagger | None:
        """Получает NER теггер (может быть None если NER недоступен)."""
        return self.models.get("ner_tagger")

    def get_names_extractor(self) -> NamesExtractor:
        """Получает экстрактор имен."""
        return self.models["names_extractor"]

    def create_doc(self, text: str) -> Doc:
        """Создает и настраивает документ NLP."""
        doc = Doc(text)
        doc.segment(self.get_segmenter())
        # Используем NER только если он доступен
        ner_tagger = self.get_ner_tagger()
        if ner_tagger is not None:
            doc.tag_ner(ner_tagger)
        return doc
