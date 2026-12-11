from __future__ import annotations

import os
import sys
from pathlib import Path


def _configure_webengine_env() -> None:
    """Caminhos do Chromium embutido (PyInstaller onedir) + flags estáveis no Windows."""
    # Não aplicar flags de privacidade/automação: Turnstile compara recursos,
    # Client Hints e User-Agent; alterações artificiais causam CAPTCHA em loop.
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--lang=pt-BR"
    # Permite que o Playwright controle exatamente o Chromium embutido já
    # autenticado, sem abrir outro navegador ou copiar credenciais.
    os.environ.setdefault("QTWEBENGINE_REMOTE_DEBUGGING", "9222")

    if not getattr(sys, "frozen", False):
        return

    # EXE em .../TrebloAutomator.exe ; libs em .../_internal/PySide6
    base = Path(sys.executable).resolve().parent
    candidates = [
        base / "_internal" / "PySide6",
        base / "PySide6",
        base / "_internal",
    ]
    pyside = next((p for p in candidates if (p / "QtWebEngineProcess.exe").is_file()), None)
    if pyside is None:
        return

    process = pyside / "QtWebEngineProcess.exe"
    resources = pyside / "resources"
    locales = pyside / "translations" / "qtwebengine_locales"
    os.environ["QTWEBENGINEPROCESS_PATH"] = str(process)
    if resources.is_dir():
        os.environ["QTWEBENGINE_RESOURCES_PATH"] = str(resources)
    if locales.is_dir():
        os.environ["QTWEBENGINE_LOCALES_PATH"] = str(locales)


_configure_webengine_env()

from PySide6.QtCore import Qt, QCoreApplication

# Obrigatório ANTES do QApplication — sem isso o WebEngine fica em branco
QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from PySide6.QtWebEngineCore import QWebEngineProfile  # noqa: F401
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
from PySide6.QtWidgets import QApplication, QMessageBox

from treblo_app.branding import brand_icon
from treblo_app.config import AppConfig
from treblo_app.ui.main_window import MainWindow
from treblo_app.ui.theme import stylesheet_for


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Treblo Automator")
    app.setOrganizationName("STribo")
    icon = brand_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    app.setStyleSheet(stylesheet_for(AppConfig().theme))

    try:
        import playwright  # noqa: F401
    except ImportError:
        QMessageBox.critical(
            None,
            "Dependência faltando",
            "Playwright não está disponível neste pacote.\n"
            "Recompile com build_install.ps1.",
        )
        return 1

    window = MainWindow()
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
