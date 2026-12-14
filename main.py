from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _configure_webengine_env() -> None:
    """Caminhos do Chromium embutido (PyInstaller onedir) + flags estáveis no Windows."""
    # Não aplicar flags de privacidade/automação: Turnstile compara recursos,
    # Client Hints e User-Agent; alterações artificiais causam CAPTCHA em loop.
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--lang=pt-BR"
    # CDP do Qt WebEngine: só para exportar cookies/localStorage.
    # Nunca conectar Playwright nesta porta (access violation). Chrome externo = 9333.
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

from treblo_app.app_log import (
    get_logger,
    install_qt_logging,
    log_path,
    setup_logging,
)
from treblo_app.branding import brand_icon
from treblo_app.config import AppConfig
from treblo_app.ui.main_window import MainWindow
from treblo_app.ui.theme import stylesheet_for


def main() -> int:
    config = AppConfig()
    log_file = setup_logging(config.log_level)
    log = get_logger("treblo.main")
    log.warning("=== Treblo Automator start ===")
    log.info("python=%s frozen=%s", sys.version.split()[0], getattr(sys, "frozen", False))
    log.info("executable=%s", sys.executable)
    log.info("cwd=%s", Path.cwd())
    log.info("log_file=%s", log_file)
    log.info("theme=%s log_level=%s", config.theme, config.log_level)

    app = QApplication(sys.argv)
    app.setApplicationName("Treblo Automator")
    app.setOrganizationName("STribo")
    install_qt_logging(app)
    icon = brand_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    app.setStyleSheet(stylesheet_for(config.theme))
    log.debug("QApplication criado e stylesheet aplicado")

    try:
        import playwright  # noqa: F401
        log.debug("Playwright importável")
    except ImportError:
        log.error("Playwright ausente no pacote")
        QMessageBox.critical(
            None,
            "Dependência faltando",
            "Playwright não está disponível neste pacote.\n"
            "Recompile com build_install.ps1.",
        )
        return 1

    try:
        log.info("Criando MainWindow…")
        window = MainWindow()
        if not icon.isNull():
            window.setWindowIcon(icon)
        log.info("MainWindow pronta; exibindo")
        window.show()
        log.warning("Entrando no event loop (app.exec)")
        code = app.exec()
        log.warning("Event loop encerrou com código=%s", code)
        return int(code)
    except Exception:
        log.critical("Falha fatal na inicialização/execução:\n%s", traceback.format_exc())
        try:
            QMessageBox.critical(
                None,
                "Treblo Automator — falha",
                "O aplicativo encontrou um erro e precisa fechar.\n"
                f"Detalhes em:\n{log_path()}",
            )
        except Exception:
            pass
        return 1
    finally:
        log.warning("=== Treblo Automator end ===")


if __name__ == "__main__":
    raise SystemExit(main())
