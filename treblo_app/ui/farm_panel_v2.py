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
        }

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
            self.project_name,
            self.interval_value,
            self.interval_unit,
        ):
            widget.setEnabled(not running)
        if running:
            self.status_line.setText("Rodando — primeira criação imediata")
            self.status_line.setObjectName("AccentText")
        else:
            self.status_line.setText("Parado")
            self.status_line.setObjectName("MutedText")
        self.status_line.style().unpolish(self.status_line)
        self.status_line.style().polish(self.status_line)
