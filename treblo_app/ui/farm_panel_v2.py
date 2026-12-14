from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from treblo_app.automator import FARM_STYLE_TAGS
from treblo_app.ui.create_panel import parse_tags
from treblo_app.ui.theme import is_discrete


def _sync_text(source: QLineEdit | QPlainTextEdit, target: QLineEdit | QPlainTextEdit) -> None:
    if isinstance(source, QPlainTextEdit):
        value = source.toPlainText()
        if target.toPlainText() != value:  # type: ignore[union-attr]
            target.blockSignals(True)
            target.setPlainText(value)  # type: ignore[union-attr]
            target.blockSignals(False)
    else:
        value = source.text()
        if target.text() != value:  # type: ignore[union-attr]
            target.blockSignals(True)
            target.setText(value)  # type: ignore[union-attr]
            target.blockSignals(False)


def _sync_spin(source: QSpinBox | QDoubleSpinBox, target: QSpinBox | QDoubleSpinBox) -> None:
    if source.value() != target.value():
        target.blockSignals(True)
        target.setValue(source.value())
        target.blockSignals(False)


def _sync_combo(source: QComboBox, target: QComboBox) -> None:
    if source.currentIndex() != target.currentIndex():
        target.blockSignals(True)
        target.setCurrentIndex(source.currentIndex())
        target.blockSignals(False)


class SidebarFarmParams(QWidget):
    """Parâmetros compactos de criação automática (estilo, caractere, ciclo)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(4)
        form.setHorizontalSpacing(6)

        self.character_input = QLineEdit("#")
        self.character_input.setMaxLength(20)
        self.character_input.setPlaceholderText("#")
        form.addRow("Caractere:", self.character_input)

        repeat_row = QHBoxLayout()
        self.repeat_min = QSpinBox()
        self.repeat_min.setRange(1, 1000)
        self.repeat_min.setValue(1)
        self.repeat_max = QSpinBox()
        self.repeat_max.setRange(1, 1000)
        self.repeat_max.setValue(10)
        repeat_row.addWidget(self.repeat_min)
        repeat_row.addWidget(QLabel("–"))
        repeat_row.addWidget(self.repeat_max)
        form.addRow("Repetições:", repeat_row)

        self.tags_input = QPlainTextEdit()
        self.tags_input.setPlaceholderText("Estilos (um por linha)")
        self.tags_input.setPlainText("\n".join(FARM_STYLE_TAGS))
        self.tags_input.setFixedHeight(64)
        form.addRow("Estilo:", self.tags_input)

        cycle_row = QHBoxLayout()
        self.interval_value = QDoubleSpinBox()
        self.interval_value.setRange(0.1, 999999.0)
        self.interval_value.setDecimals(1)
        self.interval_value.setValue(20.0)
        self.interval_unit = QComboBox()
        self.interval_unit.addItem("seg", 1.0)
        self.interval_unit.addItem("min", 60.0)
        self.interval_unit.addItem("h", 3600.0)
        cycle_row.addWidget(self.interval_value, 1)
        cycle_row.addWidget(self.interval_unit)
        form.addRow("Ciclo:", cycle_row)

        project_row = QHBoxLayout()
        self.project_mode = QComboBox()
        self.project_mode.addItems(["yyyymmdd", "Nome"])
        self.project_mode.setToolTip(
            "Data atual (yyyymmdd) ou nome personalizado do projeto"
        )
        self.project_name = QLineEdit()
        self.project_name.setPlaceholderText("Nome do projeto")
        self.project_name.setEnabled(False)
        self.btn_project_today = QPushButton("Hoje")
        self.btn_project_today.setToolTip("Preencher com a data de hoje (yyyymmdd)")
        self.btn_project_today.setFixedWidth(44)
        self.btn_project_today.clicked.connect(self._fill_project_today)
        self.project_mode.currentIndexChanged.connect(self._on_project_mode_changed)
        project_row.addWidget(self.project_mode)
        project_row.addWidget(self.project_name, 1)
        project_row.addWidget(self.btn_project_today)
        form.addRow("Projeto:", project_row)
        layout.addLayout(form)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.btn_start = QPushButton("▶ Start")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_start.setMinimumHeight(34)
        self.btn_start.clicked.connect(self._on_start)
        self.btn_stop = QPushButton("⏹ Stop")
        self.btn_stop.setMinimumHeight(34)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._on_stop)
        controls.addWidget(self.btn_start, 1)
        controls.addWidget(self.btn_stop, 1)
        layout.addLayout(controls)

        self.hint = QLabel(
            "Repetições = vezes aleatórias do caractere no prompt. "
            "Ciclo = intervalo entre criações automáticas."
        )
        self.hint.setObjectName("MutedText")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self._theme_name = "normal"
        self._farm: FarmPanel | None = None
        self._on_project_mode_changed(self.project_mode.currentIndex())

    def apply_appearance(self, theme_name: str) -> None:
        self._theme_name = theme_name
        discrete = is_discrete(theme_name)
        self.tags_input.setFixedHeight(52 if discrete else 64)
        height = 28 if discrete else 34
        self.btn_start.setMinimumHeight(height)
        self.btn_stop.setMinimumHeight(height)
        self.btn_start.setText("Start" if discrete else "▶ Start")
        self.btn_stop.setText("Stop" if discrete else "⏹ Stop")
        self.btn_project_today.setFixedWidth(40 if discrete else 44)
        self.hint.setText(
            "Caractere × faixa · ciclo · Start/Stop aqui"
            if discrete
            else (
                "Repetições = vezes aleatórias do caractere no prompt. "
                "Ciclo = intervalo entre criações. Start/Stop controlam o Farm."
            )
        )
        self.interval_unit.setItemText(0, "seg" if discrete else "segundos")
        self.interval_unit.setItemText(1, "min" if discrete else "minutos")
        self.interval_unit.setItemText(2, "h" if discrete else "horas")
        self.project_mode.setItemText(0, "yyyymmdd")
        self.project_mode.setItemText(1, "Nome" if discrete else "Personalizado")

    def _on_project_mode_changed(self, index: int) -> None:
        custom = index == 1
        can_edit = self.btn_start.isEnabled()
        self.project_name.setEnabled(custom and can_edit)
        self.btn_project_today.setEnabled(custom and can_edit)
        if not custom:
            self.project_name.setPlaceholderText(datetime.now().strftime("%Y%m%d"))
        else:
            self.project_name.setPlaceholderText("Nome do projeto")

    def _fill_project_today(self) -> None:
        self.project_mode.setCurrentIndex(1)
        self.project_name.setText(datetime.now().strftime("%Y%m%d"))

    def _on_start(self) -> None:
        if self._farm is not None:
            self._farm._on_start()

    def _on_stop(self) -> None:
        if self._farm is not None:
            self._farm.stop_requested.emit()

    def bind_farm_panel(self, farm: FarmPanel) -> None:
        """Espelha os campos com o painel Farm (fonte compartilhada)."""
        self._farm = farm
        pairs = (
            (self.character_input, farm.character_input),
            (self.tags_input, farm.tags_input),
            (self.project_name, farm.project_name),
        )
        for left, right in pairs:
            if isinstance(left, QPlainTextEdit):
                left.textChanged.connect(lambda _=None, a=left, b=right: _sync_text(a, b))
                right.textChanged.connect(lambda _=None, a=right, b=left: _sync_text(a, b))
            else:
                left.textChanged.connect(lambda _t=None, a=left, b=right: _sync_text(a, b))
                right.textChanged.connect(lambda _t=None, a=right, b=left: _sync_text(a, b))

        for left, right in (
            (self.repeat_min, farm.repeat_min),
            (self.repeat_max, farm.repeat_max),
            (self.interval_value, farm.interval_value),
        ):
            left.valueChanged.connect(lambda _v=None, a=left, b=right: _sync_spin(a, b))
            right.valueChanged.connect(lambda _v=None, a=right, b=left: _sync_spin(a, b))

        self.interval_unit.currentIndexChanged.connect(
            lambda _i=None: _sync_combo(self.interval_unit, farm.interval_unit)
        )
        farm.interval_unit.currentIndexChanged.connect(
            lambda _i=None: _sync_combo(farm.interval_unit, self.interval_unit)
        )
        def sync_project_mode_to_farm(_i=None) -> None:
            _sync_combo(self.project_mode, farm.project_mode)
            farm.project_name.setEnabled(self.project_mode.currentIndex() == 1)

        def sync_project_mode_from_farm(_i=None) -> None:
            _sync_combo(farm.project_mode, self.project_mode)
            self._on_project_mode_changed(farm.project_mode.currentIndex())

        self.project_mode.currentIndexChanged.connect(sync_project_mode_to_farm)
        farm.project_mode.currentIndexChanged.connect(sync_project_mode_from_farm)
        # Copia estado inicial do Farm (já restaurado das preferências).
        _sync_text(farm.character_input, self.character_input)
        _sync_text(farm.tags_input, self.tags_input)
        _sync_text(farm.project_name, self.project_name)
        _sync_spin(farm.repeat_min, self.repeat_min)
        _sync_spin(farm.repeat_max, self.repeat_max)
        _sync_spin(farm.interval_value, self.interval_value)
        _sync_combo(farm.interval_unit, self.interval_unit)
        _sync_combo(farm.project_mode, self.project_mode)
        self._on_project_mode_changed(self.project_mode.currentIndex())
        self.set_running(not farm.btn_start.isEnabled())

    def set_running(self, running: bool) -> None:
        self.btn_start.setEnabled(not running)
        self.btn_stop.setEnabled(running)
        self.set_inputs_enabled(not running)

    def set_inputs_enabled(self, enabled: bool) -> None:
        for widget in (
            self.character_input,
            self.repeat_min,
            self.repeat_max,
            self.tags_input,
            self.interval_value,
            self.interval_unit,
            self.project_mode,
        ):
            widget.setEnabled(enabled)
        custom = self.project_mode.currentIndex() == 1
        self.project_name.setEnabled(enabled and custom)
        self.btn_project_today.setEnabled(enabled and custom)


class FarmPanel(QWidget):
    """Farm parametrizável: prompt repetido, estilos, projeto e ciclo."""

    start_requested = Signal(object)
    stop_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 20)
        layout.setSpacing(10)

        title = QLabel("Farm parametrizável")
        title.setObjectName("SectionTitle")
        subtitle = QLabel(
            "Cria imediatamente ao iniciar e repete no intervalo escolhido. "
            "A cada ciclo sorteia a quantidade do caractere do prompt."
        )
        subtitle.setObjectName("SectionSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        box = QGroupBox("Parâmetros")
        form = QFormLayout(box)

        prompt_row = QHBoxLayout()
        self.character_input = QLineEdit("#")
        self.character_input.setMaxLength(20)
        self.character_input.setPlaceholderText("#")
        self.repeat_min = QSpinBox()
        self.repeat_min.setRange(1, 1000)
        self.repeat_min.setValue(1)
        self.repeat_max = QSpinBox()
        self.repeat_max.setRange(1, 1000)
        self.repeat_max.setValue(10)
        prompt_row.addWidget(QLabel("Caractere/texto:"))
        prompt_row.addWidget(self.character_input, 1)
        prompt_row.addWidget(QLabel("mín:"))
        prompt_row.addWidget(self.repeat_min)
        prompt_row.addWidget(QLabel("máx:"))
        prompt_row.addWidget(self.repeat_max)
        form.addRow("Prompt aleatório:", prompt_row)

        self.tags_input = QPlainTextEdit()
        self.tags_input.setPlaceholderText(
            "Uma palavra/estilo por linha ou separados por vírgula.\n"
            "Ex.: samba\nmpb\nArlindo Cruz"
        )
        self.tags_input.setPlainText("\n".join(FARM_STYLE_TAGS))
        self.tags_input.setFixedHeight(86)
        form.addRow("Custom Style (multitext):", self.tags_input)

        project_row = QHBoxLayout()
        self.project_mode = QComboBox()
        self.project_mode.addItems(
            ["Data atual (yyyymmdd)", "Nome personalizado"]
        )
        self.project_name = QLineEdit()
        self.project_name.setPlaceholderText("Ex.: Album Samba 01")
        self.project_name.setEnabled(False)
        self.project_mode.currentIndexChanged.connect(
            lambda i: self.project_name.setEnabled(i == 1)
        )
        project_row.addWidget(self.project_mode)
        project_row.addWidget(self.project_name, 1)
        form.addRow("Novo projeto:", project_row)

        cycle_row = QHBoxLayout()
        self.interval_value = QDoubleSpinBox()
        self.interval_value.setRange(0.1, 999999.0)
        self.interval_value.setDecimals(1)
        self.interval_value.setValue(20.0)
        self.interval_unit = QComboBox()
        self.interval_unit.addItem("segundos", 1.0)
        self.interval_unit.addItem("minutos", 60.0)
        self.interval_unit.addItem("horas", 3600.0)
        cycle_row.addWidget(self.interval_value)
        cycle_row.addWidget(self.interval_unit)
        cycle_row.addStretch()
        form.addRow("Ciclo de criação:", cycle_row)

        self.preview = QLabel()
        self.preview.setWordWrap(True)
        self.preview.setObjectName("AccentText")
        form.addRow("Resumo:", self.preview)
        layout.addWidget(box)

        for widget in (
            self.character_input,
            self.repeat_min,
            self.repeat_max,
            self.tags_input,
            self.project_mode,
            self.project_name,
            self.interval_value,
            self.interval_unit,
        ):
            if hasattr(widget, "textChanged"):
                widget.textChanged.connect(self._refresh_preview)
            if hasattr(widget, "valueChanged"):
                widget.valueChanged.connect(self._refresh_preview)
            if hasattr(widget, "currentIndexChanged"):
                widget.currentIndexChanged.connect(self._refresh_preview)
        self._refresh_preview()

        buttons = QHBoxLayout()
        self.btn_start = QPushButton("▶ Start")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_start.setMinimumHeight(44)
        self.btn_start.clicked.connect(self._on_start)
        self.btn_stop = QPushButton("⏹ Parar")
        self.btn_stop.setMinimumHeight(44)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_requested.emit)
        buttons.addWidget(self.btn_start)
        buttons.addWidget(self.btn_stop)
        layout.addLayout(buttons)
        self._theme_name = "normal"

        self.status_line = QLabel("Parado")
        self.status_line.setObjectName("MutedText")
        layout.addWidget(self.status_line)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("Log do farm...")
        layout.addWidget(self.log_view, 1)

    def get_tags(self) -> list[str]:
        return parse_tags(self.tags_input.toPlainText())

    def set_tags(self, tags: list[str]) -> None:
        self.tags_input.setPlainText("\n".join(tags))

    def get_configuration(self) -> dict:
        unit_seconds = float(self.interval_unit.currentData())
        project = (
            self.project_name.text().strip()
            if self.project_mode.currentIndex() == 1
            else datetime.now().strftime("%Y%m%d")
        )
        return {
            "character": self.character_input.text(),
            "repeat_min": self.repeat_min.value(),
            "repeat_max": self.repeat_max.value(),
            "tags": self.get_tags(),
            "project_name": project,
            "project_custom": self.project_mode.currentIndex() == 1,
            "interval_seconds": self.interval_value.value() * unit_seconds,
            "interval_value": self.interval_value.value(),
            "interval_unit": self.interval_unit.currentText(),
            "interval_unit_index": self.interval_unit.currentIndex(),
            "project_mode_index": self.project_mode.currentIndex(),
            "project_name_raw": self.project_name.text().strip(),
        }

    def apply_configuration(self, config: dict) -> None:
        """Restaura parâmetros salvos (retomada após fechar o app)."""
        if not isinstance(config, dict):
            return
        character = str(config.get("character") or "#")
        self.character_input.setText(character)
        self.repeat_min.setValue(int(config.get("repeat_min") or 1))
        self.repeat_max.setValue(int(config.get("repeat_max") or 10))
        tags = config.get("tags")
        if isinstance(tags, list):
            self.set_tags([str(t) for t in tags])
        elif isinstance(tags, str) and tags.strip():
            self.tags_input.setPlainText(tags)
        mode_index = int(
            config.get("project_mode_index")
            if config.get("project_mode_index") is not None
            else (1 if config.get("project_custom") else 0)
        )
        self.project_mode.setCurrentIndex(0 if mode_index <= 0 else 1)
        raw_name = str(
            config.get("project_name_raw")
            or (config.get("project_name") if config.get("project_custom") else "")
            or ""
        )
        self.project_name.setText(raw_name)
        self.interval_value.setValue(float(config.get("interval_value") or 20.0))
        unit_index = config.get("interval_unit_index")
        if unit_index is None:
            unit_name = str(config.get("interval_unit") or "segundos").lower()
            unit_index = 0
            if "min" in unit_name:
                unit_index = 1
            elif unit_name.startswith("h"):
                unit_index = 2
        self.interval_unit.setCurrentIndex(max(0, min(2, int(unit_index))))
        self._refresh_preview()

    def _on_start(self) -> None:
        config = self.get_configuration()
        if not config["character"]:
            QMessageBox.warning(self, "Prompt", "Informe o caractere/texto do prompt.")
            return
        if config["repeat_min"] > config["repeat_max"]:
            QMessageBox.warning(
                self, "Faixa", "O mínimo de repetições não pode ser maior que o máximo."
            )
            return
        if len(config["tags"]) < 1:
            QMessageBox.warning(
                self, "Custom Style", "Informe pelo menos uma palavra/estilo."
            )
            return
        if not config["project_name"]:
            QMessageBox.warning(self, "Projeto", "Informe o nome do projeto.")
            return
        self.start_requested.emit(config)

    def _refresh_preview(self, *_args) -> None:
        config = self.get_configuration()
        char = config["character"] or "?"
        project = config["project_name"] or "(sem nome)"
        self.preview.setText(
            f"Prompt: {char!r} × {config['repeat_min']}–{config['repeat_max']} · "
            f"Projeto: {project} · Primeiro: imediato · "
            f"Depois: a cada {config['interval_value']:g} {config['interval_unit']}"
        )

    def refresh_project_label(self) -> None:
        self._refresh_preview()

    def append_log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def clear_log(self) -> None:
        self.log_view.clear()

    def apply_appearance(self, theme_name: str) -> None:
        self._theme_name = theme_name
        discrete = is_discrete(theme_name)
        self.layout().setContentsMargins(
            *(10, 10, 10, 10) if discrete else (22, 16, 22, 20)
        )
        self.layout().setSpacing(6 if discrete else 10)
        height = 28 if discrete else 44
        self.btn_start.setMinimumHeight(height)
        self.btn_stop.setMinimumHeight(height)
        self.btn_start.setText("Start" if discrete else "▶ Start")
        self.btn_stop.setText("Parar" if discrete else "⏹ Parar")

    def set_running(self, running: bool) -> None:
        self.btn_start.setEnabled(not running)
        self.btn_stop.setEnabled(running)
        for widget in (
            self.character_input,
            self.repeat_min,
            self.repeat_max,
            self.tags_input,
            self.project_mode,
            self.interval_value,
            self.interval_unit,
        ):
            widget.setEnabled(not running)
        self.project_name.setEnabled(
            not running and self.project_mode.currentIndex() == 1
        )
        sidebar = getattr(self, "_sidebar_params", None)
        if sidebar is not None:
            sidebar.set_running(running)
        if running:
            self.status_line.setText("Rodando — primeira criação imediata")
            self.status_line.setObjectName("AccentText")
        else:
            self.status_line.setText("Parado")
            self.status_line.setObjectName("MutedText")
        self.status_line.style().unpolish(self.status_line)
        self.status_line.style().polish(self.status_line)

    def attach_sidebar_params(self, sidebar: SidebarFarmParams) -> None:
        self._sidebar_params = sidebar
        sidebar.bind_farm_panel(self)
