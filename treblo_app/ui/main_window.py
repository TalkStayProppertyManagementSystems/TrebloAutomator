from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from treblo_app.automation_service import AutomationService
from treblo_app.config import AppConfig
from treblo_app.database import JobDB
from treblo_app.ui.browser_panel_clean import BrowserPanel
from treblo_app.ui.create_panel import CreateAutomationPanel
from treblo_app.ui.farm_panel_v2 import FarmPanel
from treblo_app.ui.history_panel import HistoryPanel
from treblo_app.ui.project_player import ProjectPlayer
from treblo_app.ui.settings_dialog import PasswordLineEdit, SettingsDialog
from treblo_app.ui.theme import stylesheet_for


class CollapsibleSection(QFrame):
    """Seção lateral expansível que mantém um cabeçalho sempre visível."""

    expanded_changed = Signal(bool)

    def __init__(
        self,
        title: str,
        content: QWidget,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._expanded = True
        self.setObjectName("SidebarSection")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        layout.setSpacing(5)

        self.toggle = QPushButton()
        self.toggle.setObjectName("SectionToggle")
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(lambda: self.set_expanded(not self._expanded))
        layout.addWidget(self.toggle)

        self.content = content
        layout.addWidget(content)
        self._update_header()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        expanded = bool(expanded)
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self.content.setVisible(expanded)
        self._update_header()
        self.expanded_changed.emit(expanded)

    def _update_header(self) -> None:
        icon = "▼" if self._expanded else "▶"
        self.toggle.setText(f"{icon}  {self._title}")
        self.toggle.setToolTip(
            f"Recolher {self._title.lower()}"
            if self._expanded
            else f"Expandir {self._title.lower()}"
        )


class FarmWorkspace(QWidget):
    """Área de trabalho dividida entre parâmetros e navegador persistente."""

    def __init__(
        self,
        farm_panel: FarmPanel,
        browser_panel: BrowserPanel,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.farm_panel = farm_panel
        self.browser_panel = browser_panel
        self._last_parameters_width = 500

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(3)
        self.splitter.setChildrenCollapsible(False)

        self.farm_panel.setMinimumWidth(390)
        self.splitter.addWidget(self.farm_panel)

        browser_area = QWidget()
        browser_layout = QVBoxLayout(browser_area)
        browser_layout.setContentsMargins(0, 8, 8, 8)
        browser_layout.setSpacing(4)

        browser_toolbar = QHBoxLayout()
        browser_toolbar.setContentsMargins(8, 0, 2, 0)
        browser_title = QLabel("Navegador Treblo")
        browser_title.setStyleSheet("font-weight: 700; color: #c8d0e3;")
        browser_toolbar.addWidget(browser_title)
        browser_toolbar.addStretch()

        self.toggle_parameters = QPushButton("◀  Recolher parâmetros")
        self.toggle_parameters.setToolTip(
            "Recolher os parâmetros e ampliar o navegador"
        )
        self.toggle_parameters.setMinimumWidth(170)
        self.toggle_parameters.clicked.connect(self.toggle_parameters_panel)
        browser_toolbar.addWidget(self.toggle_parameters)
        browser_layout.addLayout(browser_toolbar)
        browser_layout.addWidget(self.browser_panel, 1)

        self.splitter.addWidget(browser_area)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([500, 780])
        root.addWidget(self.splitter)

    def toggle_parameters_panel(self) -> None:
        self.set_parameters_collapsed(self.farm_panel.isVisible())

    def set_parameters_collapsed(self, collapsed: bool) -> None:
        if collapsed:
            sizes = self.splitter.sizes()
            if sizes and sizes[0] > 0:
                self._last_parameters_width = sizes[0]
            self.farm_panel.hide()
            self.toggle_parameters.setText("▶  Mostrar parâmetros")
            self.toggle_parameters.setToolTip(
                "Mostrar novamente os parâmetros do Farm"
            )
        else:
            self.farm_panel.show()
            total = max(sum(self.splitter.sizes()), 900)
            left = min(max(self._last_parameters_width, 390), total - 440)
            self.splitter.setSizes([left, max(440, total - left)])
            self.toggle_parameters.setText("◀  Recolher parâmetros")
            self.toggle_parameters.setToolTip(
                "Recolher os parâmetros e ampliar o navegador"
            )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Treblo Automator — plano anual (sem API)")
        self.resize(1280, 860)

        self.config = AppConfig()
        self.db = JobDB(self.config.db_path)
        self.service = AutomationService()
        self._apply_config_to_service()
        self._busy = False
        self._farm_running = False
        self._farm_job_id: int | None = None
        self._session_ready = self.config.storage_state_path.is_file()
        self._last_nav_index = 0
        self._preferences_timer = QTimer(self)
        self._preferences_timer.setSingleShot(True)
        self._preferences_timer.setInterval(350)
        self._preferences_timer.timeout.connect(self._save_ui_preferences)

        self.service.progress.connect(self._on_progress)
        self.service.login_done.connect(self._on_login_done)
        self.service.create_done.connect(self._on_create_done)
        self.service.farm_done.connect(self._on_farm_done)
        self.service.failed.connect(self._on_failed)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(270)
        self.sidebar = sidebar
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(14, 16, 14, 16)
        sb.setSpacing(6)

        brand_lockup = QWidget()
        brand_lockup.setObjectName("BrandLockup")
        brand_row = QHBoxLayout(brand_lockup)
        brand_row.setContentsMargins(2, 0, 0, 0)
        brand_row.setSpacing(10)

        brand_mark = QLabel()
        brand_mark.setObjectName("BrandMark")
        brand_mark.setFixedSize(48, 48)
        mark_path = Path(__file__).resolve().parents[1] / "assets" / "treblo-mark.png"
        mark = QPixmap(str(mark_path))
        brand_mark.setPixmap(
            mark.scaled(
                48,
                48,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

        brand_text = QWidget()
        brand_text_layout = QVBoxLayout(brand_text)
        brand_text_layout.setContentsMargins(0, 2, 0, 0)
        brand_text_layout.setSpacing(0)
        brand = QLabel("TREBLO")
        brand.setObjectName("BrandTitle")
        brand_product = QLabel("AUTOMATOR")
        brand_product.setObjectName("BrandProduct")
        brand_text_layout.addWidget(brand)
        brand_text_layout.addWidget(brand_product)
        brand_row.addWidget(brand_mark)
        brand_row.addWidget(brand_text)
        brand_row.addStretch()

        brand_sub = QLabel("Música em fluxo · plano anual")
        brand_sub.setObjectName("BrandSubtitle")
        sb.addWidget(brand_lockup)
        sb.addWidget(brand_sub)

        nav_body = QWidget()
        nav_layout = QVBoxLayout(nav_body)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(3)

        self.nav_buttons: list[QPushButton] = []
        nav_items = (
            ("🌐  Browser / Login", 0),
            ("✨  Criar (tags + lyrics)", 1),
            ("🥁  Farm Samba/#", 2),
            ("📚  Histórico", 3),
        )
        for label, idx in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)
        self.nav_section = CollapsibleSection("Navegação", nav_body)
        sb.addWidget(self.nav_section)

        player_slot_index = sb.count()
        sb.addStretch()

        account_body = QWidget()
        ac = QVBoxLayout(account_body)
        ac.setContentsMargins(0, 0, 0, 0)
        ac.setSpacing(6)

        self.email_input = QLineEdit(self.config.login_email)
        self.email_input.setPlaceholderText("E-mail / usuário")
        ac.addWidget(self.email_input)

        self.password_input = PasswordLineEdit()
        self.password_input.setText(self.config.login_password)
        ac.addWidget(self.password_input)

        btn_save_creds = QPushButton("Salvar credenciais")
        btn_save_creds.clicked.connect(self._save_credentials_from_sidebar)
        ac.addWidget(btn_save_creds)
        self.account_section = CollapsibleSection(
            "Conta Treblo (opcional)", account_body
        )
        sb.addWidget(self.account_section)

        status_body = QWidget()
        sc = QVBoxLayout(status_body)
        sc.setContentsMargins(0, 0, 0, 0)
        self.status_label = QLabel(
            "Sessão: pronta" if self._session_ready else "Sessão: faça login no Browser"
        )
        self.status_label.setStyleSheet("font-weight: 600; color: #fff;")
        self.status_sub = QLabel(
            "1) Login no Browser  2) Sessão salva auto  3) Farm"
        )
        self.status_sub.setStyleSheet("font-size: 11px; color: #8b93a7;")
        self.status_sub.setWordWrap(True)
        sc.addWidget(self.status_label)
        sc.addWidget(self.status_sub)
        self.status_section = CollapsibleSection("Status da sessão", status_body)
        sb.addWidget(self.status_section)

        btn_login = QPushButton("🌐 Abrir Login embutido")
        btn_login.clicked.connect(self.open_login)
        sb.addWidget(btn_login)

        btn_settings = QPushButton("⚙ Configurações")
        btn_settings.clicked.connect(self.open_settings)
        sb.addWidget(btn_settings)

        root.addWidget(sidebar)

        self.sidebar_toggle = QPushButton("◀")
        self.sidebar_toggle.setObjectName("SidebarToggle")
        self.sidebar_toggle.setFixedSize(26, 42)
        self.sidebar_toggle.setToolTip(
            "Recolher a barra lateral e ampliar o navegador"
        )
        self.sidebar_toggle.clicked.connect(self._toggle_sidebar)
        root.addWidget(
            self.sidebar_toggle, 0, Qt.AlignmentFlag.AlignTop
        )

        self.browser_panel = BrowserPanel(
            profile_dir=self.config.webengine_profile_dir,
            storage_state_path=self.config.storage_state_path,
            login_url=self.config.login_url,
            create_url=self.config.create_url,
        )
        self.browser_panel.set_credentials(
            self.config.login_email, self.config.login_password
        )
        self.browser_panel.set_theme(self.config.theme)
        player_spacer = sb.takeAt(player_slot_index)
        del player_spacer
        self.project_player = ProjectPlayer(self.browser_panel)
        sb.insertWidget(player_slot_index, self.project_player, 1)
        self.create_panel = CreateAutomationPanel()
        self.farm_panel = FarmPanel()
        self.history_panel = HistoryPanel()
        self.farm_workspace = FarmWorkspace(self.farm_panel, self.browser_panel)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.farm_workspace)
        self.stack.addWidget(self.create_panel)
        self.stack.addWidget(self.history_panel)
        root.addWidget(self.stack, 1)

        self.browser_panel.session_ready.connect(self._on_embedded_session_ready)
        self.browser_panel.status_message.connect(self._on_browser_status)
        self.create_panel.run_requested.connect(self.run_create_job)
        self.farm_panel.start_requested.connect(self.start_farm)
        self.farm_panel.stop_requested.connect(self.stop_farm)
        self.history_panel.refresh_requested.connect(self.reload_history)
        self.history_panel.delete_requested.connect(self._delete_job)
        self.history_panel.rerun_requested.connect(self._rerun_job)

        self._restore_ui_preferences()
        self._connect_preference_persistence()
        self._switch_page(self._last_nav_index)
        self.farm_workspace.set_parameters_collapsed(
            self._setting_bool("farm_parameters_collapsed", True)
        )
        self.reload_history()

    def _toggle_sidebar(self) -> None:
        collapsed = self.sidebar.isVisible()
        self.sidebar.setVisible(not collapsed)
        self.sidebar_toggle.setText("▶" if collapsed else "◀")
        self.sidebar_toggle.setToolTip(
            "Mostrar a barra lateral"
            if collapsed
            else "Recolher a barra lateral e ampliar o navegador"
        )
        self._schedule_preferences_save()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_ui_preferences()
        try:
            # Garante persistência da sessão ao fechar
            self.browser_panel.export_session(auto=True)
        except Exception:
            pass
        try:
            self.service.shutdown()
        except Exception:
            pass
        super().closeEvent(event)

    def _apply_config_to_service(self) -> None:
        self.service.configure(
            str(self.config.browser_profile_dir),
            self.config.create_url,
            self.config.use_system_chrome,
            self.config.headless,
            "http://127.0.0.1:9222",
            True,  # conecta no Chromium embutido via CDP
            str(self.config.storage_state_path),
        )

    def _switch_page(self, index: int) -> None:
        self._last_nav_index = index
        page_map = {0: 0, 1: 1, 2: 0, 3: 2}
        self.stack.setCurrentIndex(page_map[index])
        if index == 0:
            self.farm_workspace.set_parameters_collapsed(True)
        elif index == 2:
            self.farm_workspace.set_parameters_collapsed(False)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._schedule_preferences_save()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self)
        if dlg.exec():
            app = QApplication.instance()
            if app is not None:
                app.setStyleSheet(stylesheet_for(self.config.theme))
            self.browser_panel.set_theme(self.config.theme)
            self._apply_config_to_service()
            self.email_input.setText(self.config.login_email)
            self.password_input.setText(self.config.login_password)

    def _setting_bool(self, key: str, default: bool) -> bool:
        value = self.config.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).lower() in ("true", "1", "yes")

    def _restore_ui_preferences(self) -> None:
        geometry = self.config.value("window_geometry")
        if geometry:
            self.restoreGeometry(geometry)

        self._last_nav_index = int(self.config.value("last_nav_index", 0) or 0)
        self._last_nav_index = max(0, min(3, self._last_nav_index))

        self.create_panel.title_input.setText(
            str(self.config.value("create_title", "") or "")
        )
        self.create_panel.prompt_input.setText(
            str(self.config.value("create_prompt", "") or "")
        )
        self.create_panel.tags_input.setPlainText(
            str(self.config.value("create_tags", "") or "")
        )
        self.create_panel.lyrics_input.setPlainText(
            str(self.config.value("create_lyrics", "") or "")
        )

        farm = self.farm_panel
        farm.character_input.setText(
            str(self.config.value("farm_character", "#") or "#")
        )
        farm.repeat_min.setValue(int(self.config.value("farm_repeat_min", 1) or 1))
        farm.repeat_max.setValue(int(self.config.value("farm_repeat_max", 10) or 10))
        saved_tags = self.config.value("farm_tags")
        if saved_tags is not None:
            farm.tags_input.setPlainText(str(saved_tags))
        farm.project_mode.setCurrentIndex(
            int(self.config.value("farm_project_mode", 0) or 0)
        )
        farm.project_name.setText(
            str(self.config.value("farm_project_name", "") or "")
        )
        farm.interval_value.setValue(
            float(self.config.value("farm_interval_value", 20.0) or 20.0)
        )
        farm.interval_unit.setCurrentIndex(
            int(self.config.value("farm_interval_unit", 0) or 0)
        )

        play_mode = str(self.config.value("player_mode", "sequence") or "sequence")
        play_mode_index = self.project_player.play_mode.findData(play_mode)
        self.project_player.play_mode.setCurrentIndex(max(0, play_mode_index))
        self.project_player.preferred_project_id = str(
            self.config.value("player_project_id", "") or ""
        )

        splitter_sizes = self.config.value("farm_splitter_sizes")
        if isinstance(splitter_sizes, list) and len(splitter_sizes) == 2:
            try:
                self.farm_workspace.splitter.setSizes(
                    [int(splitter_sizes[0]), int(splitter_sizes[1])]
                )
            except (TypeError, ValueError):
                pass

        if self._setting_bool("sidebar_collapsed", False):
            self.sidebar.hide()
            self.sidebar_toggle.setText("▶")
            self.sidebar_toggle.setToolTip("Mostrar a barra lateral")

        self.nav_section.set_expanded(
            not self._setting_bool("nav_section_collapsed", False)
        )
        self.account_section.set_expanded(
            not self._setting_bool("account_section_collapsed", False)
        )
        self.status_section.set_expanded(
            not self._setting_bool("status_section_collapsed", False)
        )

    def _connect_preference_persistence(self) -> None:
        self.farm_workspace.toggle_parameters.clicked.connect(
            self._schedule_preferences_save
        )
        for section in (
            self.nav_section,
            self.account_section,
            self.status_section,
        ):
            section.expanded_changed.connect(self._schedule_preferences_save)
        widgets = (
            self.email_input,
            self.password_input.edit,
            self.create_panel.title_input,
            self.create_panel.prompt_input,
            self.create_panel.tags_input,
            self.create_panel.lyrics_input,
            self.farm_panel.character_input,
            self.farm_panel.repeat_min,
            self.farm_panel.repeat_max,
            self.farm_panel.tags_input,
            self.farm_panel.project_mode,
            self.farm_panel.project_name,
            self.farm_panel.interval_value,
            self.farm_panel.interval_unit,
            self.project_player.play_mode,
            self.project_player.project_combo,
        )
        for widget in widgets:
            for signal_name in ("textChanged", "valueChanged", "currentIndexChanged"):
                signal = getattr(widget, signal_name, None)
                if signal is not None:
                    signal.connect(self._schedule_preferences_save)

    def _schedule_preferences_save(self, *_args) -> None:
        if hasattr(self, "_preferences_timer"):
            self._preferences_timer.start()

    def _save_ui_preferences(self) -> None:
        self.config.login_email = self.email_input.text().strip()
        self.config.login_password = self.password_input.text()
        values = {
            "window_geometry": self.saveGeometry(),
            "last_nav_index": self._last_nav_index,
            "sidebar_collapsed": not self.sidebar.isVisible(),
            "nav_section_collapsed": not self.nav_section.is_expanded(),
            "account_section_collapsed": not self.account_section.is_expanded(),
            "status_section_collapsed": not self.status_section.is_expanded(),
            "farm_parameters_collapsed": not self.farm_panel.isVisible(),
            "farm_splitter_sizes": self.farm_workspace.splitter.sizes(),
            "create_title": self.create_panel.title_input.text(),
            "create_prompt": self.create_panel.prompt_input.text(),
            "create_tags": self.create_panel.tags_input.toPlainText(),
            "create_lyrics": self.create_panel.lyrics_input.toPlainText(),
            "farm_character": self.farm_panel.character_input.text(),
            "farm_repeat_min": self.farm_panel.repeat_min.value(),
            "farm_repeat_max": self.farm_panel.repeat_max.value(),
            "farm_tags": self.farm_panel.tags_input.toPlainText(),
            "farm_project_mode": self.farm_panel.project_mode.currentIndex(),
            "farm_project_name": self.farm_panel.project_name.text(),
            "farm_interval_value": self.farm_panel.interval_value.value(),
            "farm_interval_unit": self.farm_panel.interval_unit.currentIndex(),
            "player_mode": self.project_player.play_mode.currentData(),
            "player_project_id": (
                self.project_player.project_combo.currentData()
                or self.project_player.preferred_project_id
                or ""
            ),
        }
        for key, value in values.items():
            self.config.set_value(key, value)

    def _save_credentials_from_sidebar(self) -> None:
        self.config.login_email = self.email_input.text().strip()
        self.config.login_password = self.password_input.text()
        QMessageBox.information(
            self,
            "Credenciais",
            "Salvo neste PC.\n"
            "No Browser, o app preenche e-mail/senha sozinho.\n"
            "CAPTCHA (se aparecer) você marca manualmente.",
        )

    def open_login(self) -> None:
        self.config.login_email = self.email_input.text().strip()
        self.config.login_password = self.password_input.text()
        self._switch_page(0)
        self.status_label.setText("Sessão: login manual no Browser")
        self.status_sub.setText(
            "Digite no site, marque o CAPTCHA e clique Log in."
        )
        self.browser_panel.open_login()

    def _on_browser_status(self, msg: str) -> None:
        self.status_sub.setText(msg[:120])
        self.farm_panel.append_log(msg)
        self.create_panel.append_log(msg)

    def _on_embedded_session_ready(self, path: str, auto: bool = True) -> None:
        self.config.storage_state_path = path
        self._session_ready = True
        self.service.apply_storage_state(path)
        self._apply_config_to_service()
        self.status_label.setText("Sessão: salva neste PC")
        self.status_sub.setText("Login guardado — pode usar Create / Farm.")
        QTimer.singleShot(500, self.project_player.refresh_projects)
        if not auto:
            QMessageBox.information(
                self,
                "Sessão salva",
                "Sessão guardada neste PC.\n"
                "Na próxima abertura o app tenta reutilizar este login.",
            )

    def run_create_job(self, title: str, tags: list[str], lyrics: str, prompt: str) -> None:
        if self._busy or self._farm_running:
            QMessageBox.information(self, "Aguarde", "Já existe uma automação em andamento.")
            return
        if not self._ensure_session():
            return

        job_id = self.db.create_job(title=title, tags=tags, lyrics=lyrics, prompt=prompt)
        self.db.update_job(job_id, status="running")
        self.reload_history()

        self._busy = True
        self.create_panel.set_running(True)
        self.create_panel.clear_log()
        self.create_panel.append_log(f"Job #{job_id} iniciado...")
        self.create_panel.append_log(f"Tags: {', '.join(tags)}")
        self.service.create_song(job_id, tags, lyrics, prompt)

    def _ensure_session(self) -> bool:
        if self.config.storage_state_path.is_file():
            self._session_ready = True
            return True
        QMessageBox.warning(
            self,
            "Sessão",
            "Faça login no Browser embutido (resolva o CAPTCHA se aparecer)\n"
            "e clique em “Usar esta sessão” antes de automatizar.",
        )
        self.open_login()
        return False

    def start_farm(self, farm_config: object = None) -> None:
        if self._busy or self._farm_running:
            QMessageBox.information(self, "Aguarde", "Já existe uma automação em andamento.")
            return

        self.config.login_email = self.email_input.text().strip()
        self.config.login_password = self.password_input.text()

        if isinstance(farm_config, list):
            self.farm_panel.set_tags(farm_config)
            config = self.farm_panel.get_configuration()
        elif isinstance(farm_config, dict):
            config = dict(farm_config)
        else:
            config = self.farm_panel.get_configuration()
        farm_tags = list(config.get("tags") or [])
        if not farm_tags:
            QMessageBox.warning(
                self,
                "Custom Style",
                "Informe pelo menos uma palavra/estilo.",
            )
            return

        self._farm_running = True
        self._busy = True
        self.farm_panel.set_running(True)
        self.farm_panel.clear_log()
        self.farm_panel.refresh_project_label()
        self.farm_panel.append_log(
            f"Start: prompt {config['character']!r} × "
            f"{config['repeat_min']}–{config['repeat_max']}"
        )
        self.farm_panel.append_log(f"Custom Style: {', '.join(farm_tags)}")
        self.farm_panel.append_log(
            f"Projeto: {config['project_name']} · "
            f"ciclo: {config['interval_value']:g} {config['interval_unit']}"
        )

        job_id = self.db.create_job(
            title=f"Farm {config['project_name']}",
            tags=farm_tags,
            lyrics="",
            prompt=(
                f"{config['character']} × "
                f"{config['repeat_min']}–{config['repeat_max']}"
            ),
            operation="farm",
        )
        self.db.update_job(job_id, status="running")
        self._farm_job_id = job_id
        self.reload_history()
        self.status_label.setText("Farm: rodando")
        self.status_sub.setText(
            f"Projeto {config['project_name']} · "
            f"ciclo {config['interval_seconds']:g}s"
        )
        self.service.start_farm(config)

    def stop_farm(self) -> None:
        if not self._farm_running:
            return
        self.farm_panel.append_log("Solicitando parada...")
        self.service.stop_farm()

    def _on_progress(self, message: str) -> None:
        if self._farm_running:
            self.farm_panel.append_log(message)
        else:
            self.create_panel.append_log(message)

    def _on_login_done(self, msg: str) -> None:
        self._busy = False
        self.status_label.setText("Sessão: navegador aberto")
        self.status_sub.setText(msg)
        self.create_panel.append_log(msg)
        self.farm_panel.append_log(msg)

    def _on_create_done(self, job_id: int, result: object) -> None:
        self._busy = False
        self.create_panel.set_running(False)
        self.db.update_job(
            job_id,
            status="success",
            result=result if isinstance(result, dict) else {"raw": result},
        )
        self.reload_history()
        self.status_label.setText("Sessão: OK")
        self.status_sub.setText("Última criação disparada no Treblo")
        self.create_panel.append_log("Concluído: Generate clicado no Treblo.")
        QMessageBox.information(
            self,
            "Automação OK",
            "A música foi disparada no Treblo.\nAcompanhe a geração na biblioteca do site.",
        )

    def _on_farm_done(self, result: object) -> None:
        self._farm_running = False
        self._busy = False
        self.farm_panel.set_running(False)
        data = result if isinstance(result, dict) else {"raw": result}
        if self._farm_job_id:
            self.db.update_job(self._farm_job_id, status="success", result=data)
            self._farm_job_id = None
        self.reload_history()
        created = data.get("created", "?") if isinstance(data, dict) else "?"
        project = data.get("project", "?") if isinstance(data, dict) else "?"
        self.status_label.setText("Farm: parado")
        self.status_sub.setText(f"Projeto {project} · {created} gerações")
        self.farm_panel.append_log(f"Finalizado. Projeto={project} | geradas={created}")
        QMessageBox.information(
            self,
            "Farm parado",
            f"Projeto: {project}\nMúsicas disparadas: {created}",
        )

    def _on_failed(self, job_id: int, msg: str) -> None:
        was_farm = self._farm_running or job_id == -1
        self._busy = False
        self._farm_running = False
        self.create_panel.set_running(False)
        self.farm_panel.set_running(False)

        target_id = self._farm_job_id if was_farm and self._farm_job_id else job_id
        if target_id and target_id > 0:
            self.db.update_job(target_id, status="error", error_message=msg)
            self.reload_history()
        self._farm_job_id = None

        if was_farm:
            self.farm_panel.append_log(f"ERRO: {msg}")
        else:
            self.create_panel.append_log(f"ERRO: {msg}")

        self.status_label.setText("Sessão: erro")
        self.status_sub.setText(msg[:90])
        QMessageBox.critical(self, "Erro na automação", msg)

    def reload_history(self) -> None:
        self.history_panel.set_jobs(self.db.list_jobs())

    def _delete_job(self, job_id: int) -> None:
        self.db.delete_job(job_id)
        self.reload_history()

    def _rerun_job(self, job: dict[str, Any]) -> None:
        if job.get("operation") == "farm":
            self._switch_page(2)
            self.farm_panel.set_tags(list(job.get("tags") or []))
            self.start_farm(list(job.get("tags") or []))
            return
        self._switch_page(1)
        self.create_panel.title_input.setText(job.get("title") or "")
        self.create_panel.prompt_input.setText(job.get("prompt") or "")
        self.create_panel.tags_input.setPlainText(", ".join(job.get("tags") or []))
        self.create_panel.lyrics_input.setPlainText(job.get("lyrics") or "")
        self.run_create_job(
            job.get("title") or "Create song",
            list(job.get("tags") or []),
            job.get("lyrics") or "",
            job.get("prompt") or "",
        )
