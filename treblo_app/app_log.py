from __future__ import annotations

"""Logging do Treblo Automator.

Níveis de verbosidade (persistidos em QSettings):
  baixo  → WARNING+ e eventos de ciclo de vida
  medio  → INFO+
  alto   → DEBUG+ (diagnóstico)

Arquivo padrão:
  %LOCALAPPDATA%\\TrebloAutomator\\logs\\treblo-automator.log
"""

import faulthandler
import logging
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

LOG_LEVEL_LOW = "baixo"
LOG_LEVEL_MEDIUM = "medio"
LOG_LEVEL_HIGH = "alto"
DEFAULT_LOG_LEVEL = LOG_LEVEL_LOW
# Diagnóstico do fechamento espontâneo: sobe o piso atual para alto.
DIAGNOSTIC_FORCE_HIGH = True

_LEVEL_MAP = {
    LOG_LEVEL_LOW: logging.WARNING,
    LOG_LEVEL_MEDIUM: logging.INFO,
    LOG_LEVEL_HIGH: logging.DEBUG,
    # aliases
    "low": logging.WARNING,
    "medium": logging.INFO,
    "high": logging.DEBUG,
    "debug": logging.DEBUG,
}

_configured = False
_log_path: Path | None = None
_current_level_name = DEFAULT_LOG_LEVEL


def normalize_log_level(value: str | None) -> str:
    raw = str(value or DEFAULT_LOG_LEVEL).strip().lower()
    aliases = {
        "low": LOG_LEVEL_LOW,
        "baixo": LOG_LEVEL_LOW,
        "medium": LOG_LEVEL_MEDIUM,
        "medio": LOG_LEVEL_MEDIUM,
        "médio": LOG_LEVEL_MEDIUM,
        "high": LOG_LEVEL_HIGH,
        "alto": LOG_LEVEL_HIGH,
        "debug": LOG_LEVEL_HIGH,
    }
    return aliases.get(raw, DEFAULT_LOG_LEVEL)


def log_path() -> Path:
    global _log_path
    if _log_path is not None:
        return _log_path
    base = Path.home() / "AppData" / "Local" / "TrebloAutomator" / "logs"
    base.mkdir(parents=True, exist_ok=True)
    _log_path = base / "treblo-automator.log"
    return _log_path


def get_logger(name: str = "treblo") -> logging.Logger:
    return logging.getLogger(name)


def current_level_name() -> str:
    return _current_level_name


def setup_logging(level_name: str | None = None, *, force_high: bool | None = None) -> Path:
    """Configura logging para arquivo + stderr. Idempotente."""
    global _configured, _current_level_name

    chosen = normalize_log_level(level_name)
    if force_high is None:
        force_high = DIAGNOSTIC_FORCE_HIGH
    if force_high:
        chosen = LOG_LEVEL_HIGH
    _current_level_name = chosen
    py_level = _LEVEL_MAP[chosen]

    root = logging.getLogger()
    path = log_path()

    # Reconfigura handlers a cada setup (permite mudar nível em runtime).
    for handler in list(root.handlers):
        root.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(threadName)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        path,
        maxBytes=5 * 1024 * 1024,
        backupCount=8,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(py_level)

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    stream_handler.setLevel(py_level)

    root.setLevel(py_level)
    root.addHandler(file_handler)
    root.addHandler(stream_handler)

    # Fault handler: stack em crashes nativos / hard faults.
    try:
        fault_path = path.with_name("treblo-automator-fault.log")
        fault_file = open(fault_path, "a", encoding="utf-8")  # noqa: SIM115
        faulthandler.enable(file=fault_file, all_threads=True)
    except Exception:
        try:
            faulthandler.enable(all_threads=True)
        except Exception:
            pass

    if not _configured:
        _install_exception_hooks()
        _configured = True

    log = get_logger("treblo.boot")
    log.warning(
        "Logging iniciado | nível=%s | force_high=%s | arquivo=%s",
        chosen,
        force_high,
        path,
    )
    return path


def _install_exception_hooks() -> None:
    def _hook(exc_type, exc, tb) -> None:
        log = get_logger("treblo.crash")
        log.critical(
            "Exceção não tratada: %s: %s",
            getattr(exc_type, "__name__", exc_type),
            exc,
        )
        log.critical(
            "Traceback:\n%s",
            "".join(traceback.format_exception(exc_type, exc, tb)),
        )
        # Mantém comportamento padrão depois de registrar.
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _hook

    if hasattr(threading, "excepthook"):
        def _thread_hook(args) -> None:  # type: ignore[no-untyped-def]
            log = get_logger("treblo.crash")
            log.critical(
                "Exceção em thread %s: %s: %s",
                getattr(args.thread, "name", "?"),
                getattr(args.exc_type, "__name__", args.exc_type),
                args.exc_value,
            )
            if args.exc_traceback is not None:
                log.critical(
                    "Traceback:\n%s",
                    "".join(
                        traceback.format_exception(
                            args.exc_type, args.exc_value, args.exc_traceback
                        )
                    ),
                )

        threading.excepthook = _thread_hook  # type: ignore[assignment]


def install_qt_logging(app: Any) -> None:
    """Liga sinais Qt de ciclo de vida ao logger."""
    log = get_logger("treblo.qt")
    try:
        app.aboutToQuit.connect(lambda: log.warning("QApplication.aboutToQuit"))
    except Exception:
        pass
    try:
        from PySide6.QtCore import qInstallMessageHandler, QtMsgType

        def _qt_handler(mode, context, message) -> None:  # noqa: ANN001
            text = str(message)
            where = ""
            try:
                where = f" ({context.file}:{context.line})"
            except Exception:
                where = ""
            if mode == QtMsgType.QtFatalMsg:
                log.critical("QtFatal%s: %s", where, text)
            elif mode == QtMsgType.QtCriticalMsg:
                log.error("QtCritical%s: %s", where, text)
            elif mode == QtMsgType.QtWarningMsg:
                log.warning("QtWarning%s: %s", where, text)
            else:
                log.debug("QtMsg%s: %s", where, text)

        qInstallMessageHandler(_qt_handler)
        log.info("Handler de mensagens Qt instalado")
    except Exception as exc:
        log.warning("Não foi possível instalar Qt message handler: %s", exc)


def log_event(level: str, message: str, *args: Any, logger: str = "treblo") -> None:
    """Atalho: level in {baixo, medio, alto} ou nomes logging."""
    normalized = normalize_log_level(level)
    py_level = _LEVEL_MAP.get(normalized, logging.INFO)
    # Se pediram "alto", é DEBUG; "medio" INFO; "baixo" WARNING.
    get_logger(logger).log(py_level, message, *args)
