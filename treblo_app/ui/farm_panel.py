from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from treblo_app.automator import FARM_STYLE_TAGS
from treblo_app.ui.create_panel import parse_tags


class FarmPanel(QWidget):
    """Farm: tags editáveis + prompt com # aleatórios, 3 generates/min, projeto yyyymmdd."""

    start_requested = Signal(list)  # tags
    stop_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        header = QLabel("Farm de Geração")
        header.setObjectName("SectionTitle")
        sub = QLabel(
            "Gera músicas em loop no Treblo com as tags que você digitar + prompt com # aleatórios (1–5), "
            "3 cliques de Generate por minuto, dentro do projeto do dia (yyyymmdd)."
        )
        sub.setObjectName("SectionSubtitle")
        sub.setWordWrap(True)
        layout.addWidget(header)
        layout.addWidget(sub)

        info = QGroupBox("Configuração do farm")
        info_layout = QVBoxLayout(info)
        self.project_label = QLabel(f"Projeto de hoje: {datetime.now().strftime('%Y%m%d')}")
        self.project_label.setStyleSheet("font-size: 16px; font-weight: 700; color: #7dffa8;")
        info_layout.addWidget(self.project_label)

        info_layout.addWidget(QLabel("Style tags (mínimo 3, separadas por vírgula):"))
        self.tags_input = QPlainTextEdit()
        self.tags_input.setPlaceholderText(
            "Ex: samba, mpb, Arlindo Cruz\n"
            "Tags livres (como Arlindo Cruz) são confirmadas com vírgula no Treblo."
        )
        self.tags_input.setPlainText(", ".join(FARM_STYLE_TAGS))
        self.tags_input.setFixedHeight(80)
        info_layout.addWidget(self.tags_input)

        details = QLabel(
            "• Prompt a cada vez: # aleatório no campo 'What are the lyrics about?'\n"
            "• Ritmo: 3 Generates por minuto (~1 a cada 20 segundos)\n"
            "• Projeto: nomeado com a data do início no formato yyyymmdd\n"
            "• Tag sem match no dropdown → digitada + vírgula"
        )
        details.setWordWrap(True)
        details.setStyleSheet("color: #c8d0e3; line-height: 1.35;")
        info_layout.addWidget(details)
        layout.addWidget(info)

        btns = QHBoxLayout()
        self.btn_start = QPushButton("▶ Iniciar Farm (3/min)")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_start.setMinimumHeight(46)
        self.btn_start.clicked.connect(self._on_start)

        self.btn_stop = QPushButton("⏹ Parar")
        self.btn_stop.setEnabled(False)
        self.btn_stop.setMinimumHeight(46)
        self.btn_stop.clicked.connect(self.stop_requested.emit)

        btns.addWidget(self.btn_start)
        btns.addWidget(self.btn_stop)
        layout.addLayout(btns)

        self.status_line = QLabel("Parado")
        self.status_line.setStyleSheet("color: #8b93a7; font-weight: 600;")
        layout.addWidget(self.status_line)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("Log do farm...")
        layout.addWidget(self.log_view, 1)

    def get_tags(self) -> list[str]:
        return parse_tags(self.tags_input.toPlainText())

    def set_tags(self, tags: list[str]) -> None:
        self.tags_input.setPlainText(", ".join(tags))

    def _on_start(self) -> None:
        tags = self.get_tags()
        if len(tags) < 3:
            QMessageBox.warning(
                self,
                "Tags",
                "Digite pelo menos 3 style tags, separadas por vírgula.",
            )
            return
        self.start_requested.emit(tags)

    def refresh_project_label(self) -> None:
        self.project_label.setText(f"Projeto de hoje: {datetime.now().strftime('%Y%m%d')}")

    def append_log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def clear_log(self) -> None:
        self.log_view.clear()

    def set_running(self, running: bool) -> None:
        self.btn_start.setEnabled(not running)
        self.btn_stop.setEnabled(running)
        self.tags_input.setEnabled(not running)
        if running:
            self.refresh_project_label()
            self.status_line.setText("Rodando — 3 Generates/min")
            self.status_line.setStyleSheet("color: #7dffa8; font-weight: 600;")
        else:
            self.status_line.setText("Parado")
            self.status_line.setStyleSheet("color: #8b93a7; font-weight: 600;")
