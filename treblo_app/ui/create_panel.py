from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from treblo_app.ui.theme import is_discrete


def parse_tags(raw: str) -> list[str]:
    parts: list[str] = []
    for chunk in raw.replace("\n", ",").split(","):
        tag = chunk.strip()
        if tag and tag not in parts:
            parts.append(tag)
    return parts


class CreateAutomationPanel(QWidget):
    """Automation #1: create songs on treblo.com with style tags + lyrics."""

    run_requested = Signal(str, list, str, str)  # title, tags, lyrics, prompt

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        header = QLabel("Automação: Criar Música")
        header.setObjectName("SectionTitle")
        sub = QLabel(
            "Usa sua conta do plano anual no navegador. Preencha style tags + lyrics e dispare o Generate no Treblo."
        )
        sub.setObjectName("SectionSubtitle")
        sub.setWordWrap(True)
        layout.addWidget(header)
        layout.addWidget(sub)

        box = QGroupBox("Parâmetros")
        form = QFormLayout(box)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Nome local desta tarefa (opcional)")
        form.addRow("Título local:", self.title_input)

        self.prompt_input = QLineEdit()
        self.prompt_input.setPlaceholderText("Opcional — descrição curta (Song description)")
        form.addRow("Prompt:", self.prompt_input)

        self.tags_input = QPlainTextEdit()
        self.tags_input.setPlaceholderText(
            "Style tags (mínimo 3), separadas por vírgula.\n"
            "Ex: indie rock, female vocalist, upbeat, emotional, guitar"
        )
        self.tags_input.setFixedHeight(90)
        form.addRow("Style tags:", self.tags_input)

        self.lyrics_input = QPlainTextEdit()
        self.lyrics_input.setPlaceholderText(
            "[Verse 1]\n...\n\n[Chorus]\n...\n\n[Bridge]\n..."
        )
        self.lyrics_input.setMinimumHeight(260)
        form.addRow("Lyrics:", self.lyrics_input)

        layout.addWidget(box)

        tip = QLabel(
            "Dica: tags oficiais em treblo.com/styles. Use rótulos como [Verse], [Chorus], [Bridge] nas lyrics."
        )
        tip.setWordWrap(True)
        tip.setObjectName("MutedText")
        layout.addWidget(tip)

        btn_row = QHBoxLayout()
        self.btn_run = QPushButton("▶ Criar no Treblo (tags + lyrics)")
        self.btn_run.setObjectName("PrimaryButton")
        self.btn_run.setMinimumHeight(46)
        self.btn_run.clicked.connect(self._on_run)
        btn_row.addWidget(self.btn_run)
        layout.addLayout(btn_row)
        self._running = False
        self._theme_name = "normal"

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("Log da automação...")
        self.log_view.setFixedHeight(140)
        layout.addWidget(self.log_view)
        layout.addStretch()

    def append_log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def clear_log(self) -> None:
        self.log_view.clear()

    def apply_appearance(self, theme_name: str) -> None:
        self._theme_name = theme_name
        discrete = is_discrete(theme_name)
        self.layout().setContentsMargins(
            *(10, 10, 10, 10) if discrete else (24, 20, 24, 24)
        )
        self.layout().setSpacing(8 if discrete else 14)
        self.btn_run.setMinimumHeight(28 if discrete else 46)
        self._refresh_run_label()

    def set_running(self, running: bool) -> None:
        self._running = running
        self.btn_run.setEnabled(not running)
        self._refresh_run_label()

    def _refresh_run_label(self) -> None:
        discrete = is_discrete(self._theme_name)
        if self._running:
            self.btn_run.setText("Rodando..." if discrete else "⏳ Rodando no Treblo...")
        else:
            self.btn_run.setText(
                "Criar" if discrete else "▶ Criar no Treblo (tags + lyrics)"
            )

    def _on_run(self) -> None:
        tags = parse_tags(self.tags_input.toPlainText())
        lyrics = self.lyrics_input.toPlainText().strip()
        prompt = self.prompt_input.text().strip()
        title = self.title_input.text().strip() or (tags[0] if tags else "Create song")

        if len(tags) < 3:
            QMessageBox.warning(
                self,
                "Style tags",
                "Informe pelo menos 3 style tags (o Treblo exige isso no modo avançado).",
            )
            return
        if not lyrics:
            QMessageBox.warning(self, "Lyrics", "Cole as lyrics da música.")
            return

        self.run_requested.emit(title, tags, lyrics, prompt)
