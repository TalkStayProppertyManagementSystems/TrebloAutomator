from __future__ import annotations

from typing import Any

from PySide6.QtCore import QByteArray, QMimeData, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QDrag, QImage, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from treblo_app.automation_service import AutomationService
from treblo_app.branding import brand_asset
from treblo_app.config import AppConfig
from treblo_app.database import JobDB
from treblo_app.ui.browser_panel_clean import BrowserPanel
from treblo_app.ui.create_panel import CreateAutomationPanel
from treblo_app.ui.farm_panel_v2 import FarmPanel, SidebarFarmParams
from treblo_app.ui.history_panel import HistoryPanel
from treblo_app.ui.project_player import ProjectPlayer
from treblo_app.ui.settings_dialog import PasswordLineEdit, SettingsDialog
from treblo_app.ui.theme import (
    brand_mark_size,
    is_discrete,
    is_monochrome,
    sidebar_width,
    stylesheet_for,
)

SECTION_MIME = "application/x-treblo-sidebar-section"
DEFAULT_SECTION_ORDER = ("nav", "params", "player", "account", "status")


class SectionHeaderButton(QPushButton):
    """Cabeçalho: clique recolhe/expande; arrastar reordena a seção."""

    drag_started = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._press_pos = QPoint()
        self._dragging = False

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and not self._dragging
            and (event.position().toPoint() - self._press_pos).manhattanLength()
            >= QApplication.startDragDistance()
        ):
            self._dragging = True
            self.drag_started.emit()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)


class CollapsibleSection(QFrame):
    """Seção lateral expansível, com drag-and-drop para reordenar."""

    expanded_changed = Signal(bool)
    reorder_requested = Signal(str, str)  # source_id, target_id (inserir antes)

    def __init__(
        self,
        title: str,
        content: QWidget,
        section_id: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self.section_id = section_id
        self._expanded = True
        self.setObjectName("SidebarSection")
        self.setAcceptDrops(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        layout.setSpacing(5)

        self.toggle = SectionHeaderButton()
        self.toggle.setObjectName("SectionToggle")
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(lambda: self.set_expanded(not self._expanded))
        self.toggle.drag_started.connect(self._start_drag)
        layout.addWidget(self.toggle)

        self.content = content
        layout.addWidget(content, 1)
        self._update_header()
        self._sync_size_policy()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        expanded = bool(expanded)
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self.content.setVisible(expanded)
        self._update_header()
        self._sync_size_policy()
        self.expanded_changed.emit(expanded)

    def apply_appearance(self, theme_name: str) -> None:
        self._discrete = is_discrete(theme_name)
        margins = (6, 4, 6, 6) if self._discrete else (8, 6, 8, 8)
        self.layout().setContentsMargins(*margins)
        self.layout().setSpacing(3 if self._discrete else 5)
        self._update_header()

    def _sync_size_policy(self) -> None:
        vertical = (
            QSizePolicy.Policy.Expanding
            if self._expanded
            else QSizePolicy.Policy.Maximum
        )
        self.setSizePolicy(QSizePolicy.Policy.Preferred, vertical)

    def _update_header(self) -> None:
        discrete = getattr(self, "_discrete", False)
        if discrete:
            icon = "-" if self._expanded else "+"
        else:
            icon = "▼" if self._expanded else "▶"
        grip = "::" if discrete else "⋮⋮"
        self.toggle.setText(f"{grip}  {icon}  {self._title}")
        self.toggle.setToolTip(
            "Arraste para reordenar · "
            + (
                f"Recolher {self._title.lower()}"
                if self._expanded
                else f"Expandir {self._title.lower()}"
            )
        )

    def _start_drag(self) -> None:
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(SECTION_MIME, QByteArray(self.section_id.encode("utf-8")))
        drag.setMimeData(mime)
        pixmap = self.grab()
        if not pixmap.isNull():
            scaled = pixmap.scaledToWidth(
                min(220, pixmap.width()),
                Qt.TransformationMode.SmoothTransformation,
            )
            drag.setPixmap(scaled)
            drag.setHotSpot(QPoint(16, 12))
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(SECTION_MIME):
            source = bytes(event.mimeData().data(SECTION_MIME)).decode("utf-8")
            if source != self.section_id:
                event.acceptProposedAction()
                self.setProperty("dropTarget", True)
                self.style().unpolish(self)
                self.style().polish(self)
                return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("dropTarget", False)
        self.style().unpolish(self)
        self.style().polish(self)
        event.accept()

    def dropEvent(self, event) -> None:  # noqa: N802
        self.setProperty("dropTarget", False)
        self.style().unpolish(self)
        self.style().polish(self)
        if not event.mimeData().hasFormat(SECTION_MIME):
            event.ignore()
            return
        source = bytes(event.mimeData().data(SECTION_MIME)).decode("utf-8")
        if source and source != self.section_id:
            self.reorder_requested.emit(source, self.section_id)
            event.acceptProposedAction()
        else:
            event.ignore()


class FarmWorkspace(QWidget):
    """Área de trabalho dividida entre parâmetros e navegador persistente."""

    hide_browser_requested = Signal()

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
        self.browser_title = QLabel("Navegador Treblo")
        self.browser_title.setObjectName("StatusStrong")
        browser_toolbar.addWidget(self.browser_title)
        browser_toolbar.addStretch()

        self.toggle_browser = QPushButton("Esconder navegador")
        self.toggle_browser.setToolTip(
            "Ocultar o navegador e ampliar o player"
        )
        self.toggle_browser.setMinimumWidth(130)
        self.toggle_browser.clicked.connect(self.hide_browser_requested.emit)
        browser_toolbar.addWidget(self.toggle_browser)

        self.toggle_parameters = QPushButton("◀  Recolher parâmetros")
        self.toggle_parameters.setToolTip(
            "Recolher os parâmetros e ampliar o navegador"
        )
        self.toggle_parameters.setMinimumWidth(170)
        self.toggle_parameters.clicked.connect(self.toggle_parameters_panel)
        browser_toolbar.addWidget(self.toggle_parameters)
        self._parameters_collapsed = False
        self._discrete = False
        browser_layout.addLayout(browser_toolbar)
        browser_layout.addWidget(self.browser_panel, 1)

        self.splitter.addWidget(browser_area)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([500, 780])
        root.addWidget(self.splitter)

    def toggle_parameters_panel(self) -> None:
        self.set_parameters_collapsed(self.farm_panel.isVisible())

    def apply_appearance(self, theme_name: str) -> None:
        self._discrete = is_discrete(theme_name)
        self.browser_title.setText(
            "Navegador" if self._discrete else "Navegador Treblo"
        )
        self.toggle_browser.setText(
            "Ocultar" if self._discrete else "Esconder navegador"
        )
        self.toggle_browser.setMinimumWidth(72 if self._discrete else 130)
        self.toggle_parameters.setMinimumWidth(110 if self._discrete else 170)
        self._refresh_parameters_toggle()

    def set_parameters_collapsed(self, collapsed: bool) -> None:
        self._parameters_collapsed = bool(collapsed)
        if collapsed:
            sizes = self.splitter.sizes()
            if sizes and sizes[0] > 0:
                self._last_parameters_width = sizes[0]
            self.farm_panel.hide()
            self.toggle_parameters.setToolTip(
                "Mostrar novamente os parâmetros do Farm"
            )
        else:
            self.farm_panel.show()
            total = max(sum(self.splitter.sizes()), 900)
            left = min(max(self._last_parameters_width, 390), total - 440)
            self.splitter.setSizes([left, max(440, total - left)])
            self.toggle_parameters.setToolTip(
                "Recolher os parâmetros e ampliar o navegador"
            )
        self._refresh_parameters_toggle()

    def _refresh_parameters_toggle(self) -> None:
        if self._parameters_collapsed:
            self.toggle_parameters.setText(
                "Params" if self._discrete else "▶  Mostrar parâmetros"
            )
        else:
            self.toggle_parameters.setText(
                "Recolher" if self._discrete else "◀  Recolher parâmetros"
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
        self._root_layout = root
        self._browser_hidden = False
        self._player_sidebar_index = -1

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        self.sidebar = sidebar
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(14, 16, 14, 16)
        sb.setSpacing(6)

        brand_lockup = QWidget()
        brand_lockup.setObjectName("BrandLockup")
        brand_row = QHBoxLayout(brand_lockup)
        brand_row.setContentsMargins(2, 0, 0, 0)
        brand_row.setSpacing(10)

        self.brand_mark = QLabel()
        self.brand_mark.setObjectName("BrandMark")
        self._brand_mark_source = QPixmap(str(brand_asset("treblo-mark.png")))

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
        brand_row.addWidget(self.brand_mark)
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
        self._nav_targets = (0, 1, 2, 3)
        for idx in self._nav_targets:
            btn = QPushButton()
            btn.setObjectName("NavButton")
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)
        self.nav_section = CollapsibleSection("Navegação", nav_body, "nav")

        self.sidebar_params = SidebarFarmParams()
        self.params_section = CollapsibleSection(
            "Parâmetros", self.sidebar_params, "params"
        )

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
            "Conta Treblo (opcional)", account_body, "account"
        )

        status_body = QWidget()
        sc = QVBoxLayout(status_body)
        sc.setContentsMargins(0, 0, 0, 0)
        self.status_label = QLabel(
            "Sessão: pronta" if self._session_ready else "Sessão: faça login no Browser"
        )
        self.status_label.setObjectName("StatusStrong")
        self.status_sub = QLabel(
            "1) Login no Browser  2) Sessão salva auto  3) Farm"
        )
        self.status_sub.setObjectName("MutedText")
        self.status_sub.setWordWrap(True)
        sc.addWidget(self.status_label)
        sc.addWidget(self.status_sub)
        self.status_section = CollapsibleSection(
            "Status da sessão", status_body, "status"
        )

        self.btn_login = QPushButton()
        self.btn_login.clicked.connect(self.open_login)
        sb.addWidget(self.btn_login)

        self.btn_settings = QPushButton()
        self.btn_settings.clicked.connect(self.open_settings)
        sb.addWidget(self.btn_settings)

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
        self.project_player = ProjectPlayer(self.browser_panel)
        self.player_host = QWidget()
        self.player_host_layout = QVBoxLayout(self.player_host)
        self.player_host_layout.setContentsMargins(0, 0, 0, 0)
        self.player_host_layout.setSpacing(0)
        self.player_host_layout.addWidget(self.project_player, 1)
        self.player_section = CollapsibleSection("Player", self.player_host, "player")
        self.player_section.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding
        )
        self.player_placeholder = QLabel("Player ampliado →")
        self.player_placeholder.setObjectName("MutedText")
        self.player_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.player_placeholder.hide()

        self._sidebar_sections: dict[str, CollapsibleSection] = {
            "nav": self.nav_section,
            "params": self.params_section,
            "player": self.player_section,
            "account": self.account_section,
            "status": self.status_section,
        }
        self._section_order = list(DEFAULT_SECTION_ORDER)
        self._sidebar_footer_widgets = (self.btn_login, self.btn_settings)
        for section in self._sidebar_sections.values():
            section.reorder_requested.connect(self._on_section_reorder)
        self._apply_section_order(self._section_order)

        self.create_panel = CreateAutomationPanel()
        self.farm_panel = FarmPanel()
        self.history_panel = HistoryPanel()
        self.farm_workspace = FarmWorkspace(self.farm_panel, self.browser_panel)

        self.player_stage = QFrame()
        self.player_stage.setObjectName("PlayerStage")
        player_stage_layout = QVBoxLayout(self.player_stage)
        player_stage_layout.setContentsMargins(12, 12, 12, 12)
        player_stage_layout.setSpacing(8)
        stage_hint = QLabel("Navegador oculto — player em tela ampla")
        stage_hint.setObjectName("MutedText")
        self.player_stage_hint = stage_hint
        player_stage_layout.addWidget(stage_hint)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.farm_workspace)
        self.stack.addWidget(self.create_panel)
        self.stack.addWidget(self.history_panel)
        self.stack.addWidget(self.player_stage)
        root.addWidget(self.stack, 1)

        self.browser_panel.session_ready.connect(self._on_embedded_session_ready)
        self.browser_panel.status_message.connect(self._on_browser_status)
        self.create_panel.run_requested.connect(self.run_create_job)
        self.farm_panel.start_requested.connect(self.start_farm)
        self.farm_panel.stop_requested.connect(self.stop_farm)
        self.history_panel.refresh_requested.connect(self.reload_history)
        self.history_panel.delete_requested.connect(self._delete_job)
        self.history_panel.rerun_requested.connect(self._rerun_job)
        self.farm_workspace.hide_browser_requested.connect(
            lambda: self.set_browser_visible(False)
        )
        self.project_player.show_browser_requested.connect(
            lambda: self.set_browser_visible(True)
        )
        self.player_section.expanded_changed.connect(
            self._on_player_section_expanded
        )

        self._restore_ui_preferences()
        self.farm_panel.attach_sidebar_params(self.sidebar_params)
        self._connect_preference_persistence()
        self.apply_appearance(self.config.theme)
        self._switch_page(self._last_nav_index)
        self.farm_workspace.set_parameters_collapsed(
            self._setting_bool("farm_parameters_collapsed", True)
        )
        if self._setting_bool("browser_hidden", False):
            self.set_browser_visible(False)
        self._sync_player_section_stretch()
        self.reload_history()

    def apply_appearance(self, theme_name: str) -> None:
        """Ajusta tipografia, ícones e densidade conforme o modo escolhido."""
        discrete = is_discrete(theme_name)
        mono = is_monochrome(theme_name)
        mark_size = brand_mark_size(theme_name)
        self.sidebar.setFixedWidth(sidebar_width(theme_name))

        self.brand_mark.setFixedSize(mark_size, mark_size)
        if not self._brand_mark_source.isNull():
            mark = self._brand_mark_source.scaled(
                mark_size,
                mark_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            if mono:
                mark = self._to_grayscale(mark)
            self.brand_mark.setPixmap(mark)

        nav_labels = (
            (
                "Browser / Login",
                "Criar",
                "Farm",
                "Histórico",
            )
            if discrete
            else (
                "🌐  Browser / Login",
                "✨  Criar (tags + lyrics)",
                "🥁  Farm Samba/#",
                "📚  Histórico",
            )
        )
        for button, label in zip(self.nav_buttons, nav_labels):
            button.setText(label)

        self.btn_login.setText("Login" if discrete else "🌐 Abrir Login embutido")
        self.btn_settings.setText("Config." if discrete else "⚙ Configurações")

        for panel in (
            self.create_panel,
            self.farm_panel,
            self.history_panel,
            self.project_player,
            self.sidebar_params,
            self.farm_workspace,
            self.nav_section,
            self.params_section,
            self.player_section,
            self.account_section,
            self.status_section,
            self.password_input,
        ):
            apply = getattr(panel, "apply_appearance", None)
            if callable(apply):
                apply(theme_name)

        # Margens laterais mais contidas no modo discreto.
        margins = (10, 10, 10, 10) if discrete else (14, 16, 14, 16)
        self.sidebar.layout().setContentsMargins(*margins)
        self.sidebar.layout().setSpacing(4 if discrete else 6)
        self._refresh_sidebar_toggle()
        self.player_stage_hint.setText(
            "Navegador oculto" if discrete else "Navegador oculto — player em tela ampla"
        )
        self.player_placeholder.setText("Player →" if discrete else "Player ampliado →")
        self._sync_player_section_stretch()

    def set_browser_visible(self, visible: bool) -> None:
        """Mostra/oculta o navegador; com navegador oculto o player ocupa a área principal."""
        visible = bool(visible)
        hidden = not visible
        if self._browser_hidden == hidden and (
            (hidden and self.project_player.parent() is self.player_stage)
            or (visible and self.project_player.parent() is self.player_host)
        ):
            return

        self._browser_hidden = hidden

        if hidden:
            if self.project_player.parent() is self.player_host:
                self.player_host_layout.removeWidget(self.project_player)
                self.player_placeholder.show()
                self.player_host_layout.addWidget(self.player_placeholder)
            stage_layout = self.player_stage.layout()
            assert isinstance(stage_layout, QVBoxLayout)
            if self.project_player.parent() is not self.player_stage:
                stage_layout.addWidget(self.project_player, 1)
            self.project_player.set_expanded_mode(True)
            self.stack.setCurrentWidget(self.player_stage)
        else:
            stage_layout = self.player_stage.layout()
            if isinstance(stage_layout, QVBoxLayout):
                stage_layout.removeWidget(self.project_player)
            if self.player_placeholder.parent() is self.player_host:
                self.player_host_layout.removeWidget(self.player_placeholder)
                self.player_placeholder.hide()
            if self.project_player.parent() is not self.player_host:
                self.player_host_layout.addWidget(self.project_player, 1)
            self.project_player.set_expanded_mode(False)
            page_map = {0: 0, 1: 1, 2: 0, 3: 2}
            self.stack.setCurrentIndex(page_map.get(self._last_nav_index, 0))

        self._sync_player_section_stretch()
        self._schedule_preferences_save()

    def _on_player_section_expanded(self, expanded: bool) -> None:
        self._sync_player_section_stretch(expanded)
        self._schedule_preferences_save()

    def _on_section_reorder(self, source_id: str, target_id: str) -> None:
        if source_id == target_id:
            return
        order = [sid for sid in self._section_order if sid in self._sidebar_sections]
        if source_id not in order or target_id not in order:
            return
        order.remove(source_id)
        order.insert(order.index(target_id), source_id)
        self._apply_section_order(order)
        self._schedule_preferences_save()

    def _apply_section_order(self, order: list[str]) -> None:
        """Reinsere as seções arrastáveis na ordem pedida (antes de Login/Config)."""
        valid: list[str] = []
        for sid in order:
            if sid in self._sidebar_sections and sid not in valid:
                valid.append(sid)
        for sid in DEFAULT_SECTION_ORDER:
            if sid not in valid:
                valid.append(sid)
        self._section_order = valid

        sb = self.sidebar.layout()
        if not isinstance(sb, QVBoxLayout):
            return

        for section in self._sidebar_sections.values():
            sb.removeWidget(section)
            section.setParent(self.sidebar)

        insert_at = sb.indexOf(self.btn_login)
        if insert_at < 0:
            insert_at = sb.count()

        for offset, sid in enumerate(valid):
            section = self._sidebar_sections[sid]
            stretch = (
                1
                if sid == "player"
                and section.is_expanded()
                and not self._browser_hidden
                else 0
            )
            sb.insertWidget(insert_at + offset, section, stretch)

        self._sync_player_section_stretch()

    def _sync_player_section_stretch(self, expanded: bool | None = None) -> None:
        """Só ocupa espaço vertical extra quando a seção do player está aberta."""
        if expanded is None:
            expanded = self.player_section.is_expanded() and not self._browser_hidden
        sb = self.sidebar.layout()
        if not isinstance(sb, QVBoxLayout):
            return
        index = sb.indexOf(self.player_section)
        if index >= 0:
            sb.setStretch(index, 1 if expanded else 0)
        self.player_section._sync_size_policy()
        if not self.player_section.is_expanded():
            self.player_section.setSizePolicy(
                QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum
            )

    @staticmethod
    def _to_grayscale(pixmap: QPixmap) -> QPixmap:
        source = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        gray = QImage(source.size(), QImage.Format.Format_ARGB32)
        for y in range(source.height()):
            for x in range(source.width()):
                pixel = source.pixelColor(x, y)
                luma = int(
                    0.299 * pixel.red()
                    + 0.587 * pixel.green()
                    + 0.114 * pixel.blue()
                )
                pixel.setRed(luma)
                pixel.setGreen(luma)
                pixel.setBlue(luma)
                gray.setPixelColor(x, y, pixel)
        return QPixmap.fromImage(gray)

    def _toggle_sidebar(self) -> None:
        collapsed = self.sidebar.isVisible()
        self.sidebar.setVisible(not collapsed)
        self._refresh_sidebar_toggle(collapsed)
        self._schedule_preferences_save()

    def _refresh_sidebar_toggle(self, collapsed: bool | None = None) -> None:
        if collapsed is None:
            collapsed = not self.sidebar.isVisible()
        discrete = is_discrete(self.config.theme)
        if discrete:
            self.sidebar_toggle.setText(">" if collapsed else "<")
        else:
            self.sidebar_toggle.setText("▶" if collapsed else "◀")
        self.sidebar_toggle.setToolTip(
            "Mostrar a barra lateral"
            if collapsed
            else "Recolher a barra lateral e ampliar o navegador"
        )
        self.sidebar_toggle.setFixedSize(20 if discrete else 26, 34 if discrete else 42)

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
            self.config.cdp_url or "http://127.0.0.1:9222",
            bool(self.config.attach_existing_chrome),
            str(self.config.storage_state_path),
        )

    def _switch_page(self, index: int) -> None:
        self._last_nav_index = index
        was_hidden = self._browser_hidden
        if was_hidden:
            # Navegação de seção restaura o navegador / área principal.
            self.set_browser_visible(True)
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
            self.apply_appearance(self.config.theme)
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
            self._refresh_sidebar_toggle(True)

        saved_order = self.config.value("sidebar_section_order")
        if isinstance(saved_order, list) and saved_order:
            self._apply_section_order([str(item) for item in saved_order])

        self.nav_section.set_expanded(
            not self._setting_bool("nav_section_collapsed", False)
        )
        self.params_section.set_expanded(
            not self._setting_bool("params_section_collapsed", False)
        )
        self.player_section.set_expanded(
            not self._setting_bool("player_section_collapsed", False)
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
            self.params_section,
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
            "params_section_collapsed": not self.params_section.is_expanded(),
            "player_section_collapsed": not self.player_section.is_expanded(),
            "account_section_collapsed": not self.account_section.is_expanded(),
            "status_section_collapsed": not self.status_section.is_expanded(),
            "sidebar_section_order": list(self._section_order),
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
            "browser_hidden": self._browser_hidden,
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
        self.set_browser_visible(True)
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
