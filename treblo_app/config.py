from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings

from treblo_app.app_log import (
    DEFAULT_LOG_LEVEL,
    DIAGNOSTIC_FORCE_HIGH,
    LOG_LEVEL_HIGH,
    normalize_log_level,
)
from treblo_app.ui.theme import DEFAULT_THEME, normalize_theme

APP_NAME = "Treblo Automator"
ORG_NAME = "STribo"


def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        # Installed EXE directory (onedir)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _data_root() -> Path:
    if getattr(sys, "frozen", False):
        base = Path.home() / "AppData" / "Local" / "TrebloAutomator"
    else:
        base = _app_root() / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


PROJECT_ROOT = _app_root()
DEFAULT_DATA_DIR = _data_root()
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "automator.db"
DEFAULT_BROWSER_PROFILE = DEFAULT_DATA_DIR / "browser_profile"
DEFAULT_WEBENGINE_PROFILE = DEFAULT_DATA_DIR / "webengine_profile"
DEFAULT_STORAGE_STATE = DEFAULT_DATA_DIR / "treblo_storage_state.json"


class AppConfig:
    def __init__(self) -> None:
        self._settings = QSettings(ORG_NAME, APP_NAME)
        DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.browser_profile_dir.mkdir(parents=True, exist_ok=True)
        self.webengine_profile_dir.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        return DEFAULT_DB_PATH

    @property
    def browser_profile_dir(self) -> Path:
        raw = str(self._settings.value("browser_profile_dir", "") or "").strip()
        path = Path(raw) if raw else DEFAULT_BROWSER_PROFILE
        path.mkdir(parents=True, exist_ok=True)
        return path

    @browser_profile_dir.setter
    def browser_profile_dir(self, value: str | Path) -> None:
        path = Path(value)
        path.mkdir(parents=True, exist_ok=True)
        self._settings.setValue("browser_profile_dir", str(path))
        self._settings.sync()

    @property
    def create_url(self) -> str:
        return str(
            self._settings.value("create_url", "https://treblo.com/create")
            or "https://treblo.com/create"
        )

    @create_url.setter
    def create_url(self, value: str) -> None:
        self._settings.setValue("create_url", value.strip())
        self._settings.sync()

    @property
    def headless(self) -> bool:
        val = self._settings.value("headless", False)
        if isinstance(val, bool):
            return val
        return str(val).lower() in ("true", "1", "yes")

    @headless.setter
    def headless(self, value: bool) -> None:
        self._settings.setValue("headless", bool(value))
        self._settings.sync()

    @property
    def use_system_chrome(self) -> bool:
        val = self._settings.value("use_system_chrome", True)
        if isinstance(val, bool):
            return val
        return str(val).lower() in ("true", "1", "yes")

    @use_system_chrome.setter
    def use_system_chrome(self, value: bool) -> None:
        self._settings.setValue("use_system_chrome", bool(value))
        self._settings.sync()

    @property
    def login_email(self) -> str:
        return str(self._settings.value("login_email", "") or "").strip()

    @login_email.setter
    def login_email(self, value: str) -> None:
        self._settings.setValue("login_email", value.strip())
        self._settings.sync()

    @property
    def login_password(self) -> str:
        return str(self._settings.value("login_password", "") or "")

    @login_password.setter
    def login_password(self, value: str) -> None:
        self._settings.setValue("login_password", value)
        self._settings.sync()

    @property
    def login_url(self) -> str:
        return str(
            self._settings.value("login_url", "https://treblo.com/login")
            or "https://treblo.com/login"
        )

    @login_url.setter
    def login_url(self, value: str) -> None:
        self._settings.setValue("login_url", value.strip() or "https://treblo.com/login")
        self._settings.sync()

    @property
    def has_credentials(self) -> bool:
        return bool(self.login_email and self.login_password)

    @property
    def cdp_url(self) -> str:
        # Padrão 9333 = Chrome externo. 9222 fica reservado ao Qt WebEngine embutido.
        raw = str(
            self._settings.value("cdp_url", "http://127.0.0.1:9333")
            or "http://127.0.0.1:9333"
        ).strip()
        # Migra instalação antiga que usava a mesma porta do WebEngine (crash).
        if raw.rstrip("/") in ("http://127.0.0.1:9222", "http://localhost:9222"):
            raw = "http://127.0.0.1:9333"
            self._settings.setValue("cdp_url", raw)
            self._settings.sync()
        return raw

    @cdp_url.setter
    def cdp_url(self, value: str) -> None:
        self._settings.setValue(
            "cdp_url", (value or "http://127.0.0.1:9333").strip()
        )
        self._settings.sync()

    @property
    def attach_existing_chrome(self) -> bool:
        # Padrão False: login no browser embutido; Chrome externo é opcional
        val = self._settings.value("attach_existing_chrome", False)
        if isinstance(val, bool):
            return val
        return str(val).lower() in ("true", "1", "yes")

    @attach_existing_chrome.setter
    def attach_existing_chrome(self, value: bool) -> None:
        self._settings.setValue("attach_existing_chrome", bool(value))
        self._settings.sync()

    @property
    def webengine_profile_dir(self) -> Path:
        raw = str(self._settings.value("webengine_profile_dir", "") or "").strip()
        path = Path(raw) if raw else DEFAULT_WEBENGINE_PROFILE
        path.mkdir(parents=True, exist_ok=True)
        return path

    @webengine_profile_dir.setter
    def webengine_profile_dir(self, value: str | Path) -> None:
        path = Path(value)
        path.mkdir(parents=True, exist_ok=True)
        self._settings.setValue("webengine_profile_dir", str(path))
        self._settings.sync()

    @property
    def storage_state_path(self) -> Path:
        raw = str(self._settings.value("storage_state_path", "") or "").strip()
        return Path(raw) if raw else DEFAULT_STORAGE_STATE

    @storage_state_path.setter
    def storage_state_path(self, value: str | Path) -> None:
        self._settings.setValue("storage_state_path", str(value))
        self._settings.sync()

    @property
    def theme(self) -> str:
        value = str(self._settings.value("appearance/theme", DEFAULT_THEME) or "")
        return normalize_theme(value)

    @theme.setter
    def theme(self, value: str) -> None:
        self._settings.setValue("appearance/theme", normalize_theme(value))
        self._settings.sync()

    @property
    def log_level(self) -> str:
        """Nível de log: baixo | medio | alto. Em diagnóstico forçado, retorna alto."""
        if DIAGNOSTIC_FORCE_HIGH:
            return LOG_LEVEL_HIGH
        raw = str(self._settings.value("diagnostics/log_level", DEFAULT_LOG_LEVEL) or "")
        return normalize_log_level(raw)

    @log_level.setter
    def log_level(self, value: str) -> None:
        self._settings.setValue("diagnostics/log_level", normalize_log_level(value))
        self._settings.sync()

    def value(self, key: str, default=None):
        """Lê uma preferência de interface sem perder seu tipo Qt."""
        return self._settings.value(f"ui/{key}", default)

    def set_value(self, key: str, value) -> None:
        """Persiste imediatamente uma preferência ou parâmetro da interface."""
        self._settings.setValue(f"ui/{key}", value)
        self._settings.sync()
