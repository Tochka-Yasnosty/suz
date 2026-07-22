"""Конфигурация логирования для Clear Docs."""

import logging
import sys
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.logging import RichHandler
from rich.theme import Theme

# Настройка Rich для красивого вывода
RICH_THEME = Theme(
    {
        "logging.level.debug": "dim blue",
        "logging.level.info": "green",
        "logging.level.warning": "yellow",
        "logging.level.error": "bold red",
        "logging.level.critical": "bold white on red",
    }
)

CONSOLE = Console(theme=RICH_THEME)

# Категории логов
LOG_CATEGORIES = ["app", "parser", "generator", "nlp"]

# Маппинг модулей на категории
MODULE_CATEGORY_MAP = {
    "medical_parser.nlp_models": "nlp",
    "main": "app",
}

# Размер файла лога и количество backup файлов
MAX_LOG_SIZE = 10 * 1024 * 1024  # 10 MB
BACKUP_COUNT = 5


def _is_frozen() -> bool:
    """True, если код исполняется из собранного exe (PyInstaller или Nuitka)."""
    return bool(getattr(sys, "frozen", False) or globals().get("__compiled__"))


def _writable_dir(path: Path) -> bool:
    """Проверяет, что в каталог реально можно писать (а не только создать)."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.touch()
        probe.unlink()
    except OSError:
        return False
    return True


def get_logs_dir() -> Path:
    """Возвращает директорию для логов.

    В собранном приложении логи кладём В ПАПКУ ПРИЛОЖЕНИЯ (рядом с exe): врач
    без консоли должен уметь просто открыть папку программы и прислать лог.
    Якорь — sys.executable, а НЕ __file__: в onefile-сборке __file__ указывает
    внутрь временного каталога распаковки, который удаляется при выходе, и
    логи исчезали вместе с закрытием приложения.

    Если папка exe недоступна на запись (установка в Program Files, запуск с
    флешки или из сетевой шары), откатываемся на ~/.cleardocs/logs — домашний
    каталог существует всегда и переживает переустановку.
    """
    if _is_frozen():
        app_logs = Path(sys.executable).resolve().parent / "logs"
        if _writable_dir(app_logs):
            return app_logs
    return Path.home() / ".cleardocs" / "logs"


def ensure_log_dirs(logs_dir: Path) -> None:
    """Создает структуру директорий для логов."""
    for category in LOG_CATEGORIES:
        (logs_dir / category).mkdir(parents=True, exist_ok=True)


def get_log_file_path(logs_dir: Path, category: str) -> Path:
    """Возвращает путь к файлу лога для категории."""
    date_str = datetime.now().strftime("%Y-%m-%d")
    return logs_dir / category / f"{date_str}.log"


def setup_logging(
    level: str = "INFO",
    log_file: Path | None = None,
    enable_rich: bool = True,
    logs_dir: Path | None = None,
) -> None:
    """Настраивает логирование для всего приложения.

    Args:
        level: Уровень логирования (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Путь к файлу для записи логов (legacy, для совместимости)
        enable_rich: Использовать Rich для красивого вывода в консоль
        logs_dir: Директория для логов (по умолчанию logs/)
    """
    # Определяем директорию логов
    if logs_dir is None:
        logs_dir = get_logs_dir()

    # Создаем структуру директорий
    ensure_log_dirs(logs_dir)

    # Очистка существующих обработчиков
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Установка уровня логирования
    log_level = getattr(logging, level.upper(), logging.INFO)
    root_logger.setLevel(log_level)

    # Форматтер для логов
    file_formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_formatter = logging.Formatter(
        fmt="%(name)s - %(levelname)s - %(message)s",
    )

    # Обработчик для консоли. В сборке с --windows-console-mode=disable
    # sys.stdout is None: StreamHandler(None) молча падает на sys.stderr,
    # которого там тоже нет, и каждый emit() кидает исключение в handleError.
    # Консоли нет — консольного обработчика тоже быть не должно, логи идут
    # только в файлы.
    console_handler: logging.Handler
    stdout = sys.stdout
    if stdout is not None:
        if enable_rich and hasattr(stdout, "isatty") and stdout.isatty():
            console_handler = RichHandler(
                console=CONSOLE,
                show_time=True,
                show_path=True,
                markup=True,
                rich_tracebacks=True,
            )
        else:
            console_handler = logging.StreamHandler(stdout)
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)

    # Создаем обработчики для каждой категории
    for category in LOG_CATEGORIES:
        log_path = get_log_file_path(logs_dir, category)

        # TimedRotatingFileHandler - ротация ежедневно
        file_handler = TimedRotatingFileHandler(
            log_path,
            when="midnight",
            interval=1,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(file_formatter)
        file_handler.setLevel(log_level)

        # Добавляем фильтр для категории
        file_handler.addFilter(CategoryFilter(category))

        root_logger.addHandler(file_handler)

    # Legacy: обработчик для конкретного файла (для совместимости)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        legacy_handler = RotatingFileHandler(
            log_file,
            maxBytes=MAX_LOG_SIZE,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        legacy_handler.setFormatter(file_formatter)
        root_logger.addHandler(legacy_handler)


class CategoryFilter(logging.Filter):
    """Фильтр для распределения логов по категориям."""

    def __init__(self, category: str) -> None:
        super().__init__()
        self.category = category

    def filter(self, record: logging.LogRecord) -> bool:
        """Проверяет, относится ли запись к данной категории."""
        # Получаем категорию из имени модуля
        module_name = record.name

        # Проверяем прямое соответствие
        if module_name in MODULE_CATEGORY_MAP:
            return MODULE_CATEGORY_MAP[module_name] == self.category

        # Проверяем по префиксу модуля
        for module_prefix, cat in MODULE_CATEGORY_MAP.items():
            if module_name.startswith(module_prefix):
                return cat == self.category

        # По умолчанию логи идут в app
        return self.category == "app"


def get_logger(name: str) -> logging.Logger:
    """Возвращает логгер для указанного модуля.

    Args:
        name: Имя модуля (обычно __name__)

    Returns:
        Настроенный логгер
    """
    return logging.getLogger(name)


class ErrorTracker:
    """Класс для отслеживания и нумерации ошибок."""

    def __init__(self) -> None:
        self._error_counter = 0
        self._lock = threading.Lock()
        self._seen_errors: set[int] = set()

    def get_next_error_code(self, error_description: str) -> str:
        """Возвращает уникальный код ошибки для поддержки."""
        with self._lock:
            error_hash = hash(error_description) % 1000000  # Ограничиваем длину
            self._error_counter += 1
            return f"E{self._error_counter:06d}_{error_hash:06d}"


# Глобальный трекер ошибок
error_tracker = ErrorTracker()


def log_error_with_code(
    logger: logging.Logger, message: str, *args: Any, **kwargs: Any
) -> str:
    """Логирует ошибку с уникальным кодом для поддержки."""
    error_code = error_tracker.get_next_error_code(message)
    full_message = f"[ERROR_CODE: {error_code}] {message}"
    logger.error(full_message, *args, **kwargs)
    return error_code


class LoggerMixin:
    """Миксин для удобного логирования в классах."""

    @property
    def logger(self) -> logging.Logger:
        """Возвращает логгер для текущего класса."""
        return get_logger(self.__class__.__module__ + "." + self.__class__.__name__)

    def log_error_with_code(self, message: str, *args: Any, **kwargs: Any) -> str:
        """Логирует ошибку с уникальным кодом для поддержки."""
        return log_error_with_code(self.logger, message, *args, **kwargs)
