from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from treblo_app.ui.theme import is_discrete


STATUS_LABEL = {
    "queued": "⚪ Na fila",
    "running": "🟡 Rodando",
    "success": "🟢 OK",
    "error": "🔴 Erro",
}

STATUS_LABEL_DISCRETE = {
    "queued": "Na fila",
    "running": "Rodando",
    "success": "OK",
    "error": "Erro",
}


class HistoryPanel(QWidget):
    refresh_requested = Signal()
    delete_requested = Signal(int)
    rerun_requested = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._jobs: dict[int, dict[str, Any]] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        header = QLabel("Histórico de Automações")
        header.setObjectName("SectionTitle")
        sub = QLabel("Tarefas disparadas no Treblo via navegador.")
        sub.setObjectName("SectionSubtitle")
        title_col.addWidget(header)
        title_col.addWidget(sub)
        header_row.addLayout(title_col)
        header_row.addStretch()
        self.btn_refresh = QPushButton("↻ Atualizar")
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)
        header_row.addWidget(self.btn_refresh)
        layout.addLayout(header_row)
        self._theme_name = "normal"

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._on_select)
        splitter.addWidget(self.list)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        self.detail_title = QLabel("Selecione uma tarefa")
        self.detail_title.setObjectName("SectionTitle")
        self.detail_title.setWordWrap(True)
        right_layout.addWidget(self.detail_title)

        self.detail_meta = QLabel("")
        self.detail_meta.setObjectName("MutedText")
        self.detail_meta.setWordWrap(True)
        right_layout.addWidget(self.detail_meta)

        actions = QHBoxLayout()
        self.btn_rerun = QPushButton("▶ Rodar de novo")
        self.btn_rerun.clicked.connect(self._emit_rerun)
        self.btn_delete = QPushButton("🗑 Excluir")
        self.btn_delete.clicked.connect(self._emit_delete)
        actions.addWidget(self.btn_rerun)
        actions.addWidget(self.btn_delete)
        actions.addStretch()
        right_layout.addLayout(actions)

        self.detail_body = QPlainTextEdit()
        self.detail_body.setReadOnly(True)
        right_layout.addWidget(self.detail_body, 1)

        splitter.addWidget(right)
        splitter.setSizes([420, 520])
        layout.addWidget(splitter, 1)
        self._set_actions(False)

    def _status_label(self, status: str) -> str:
        table = STATUS_LABEL_DISCRETE if is_discrete(self._theme_name) else STATUS_LABEL
        return table.get(status, status)

    def apply_appearance(self, theme_name: str) -> None:
        self._theme_name = theme_name
        discrete = is_discrete(theme_name)
        self.layout().setContentsMargins(
            *(10, 10, 10, 10) if discrete else (24, 20, 24, 16)
        )
        self.layout().setSpacing(8 if discrete else 12)
        self.btn_refresh.setText("Atualizar" if discrete else "↻ Atualizar")
        self.btn_rerun.setText("Rodar de novo" if discrete else "▶ Rodar de novo")
        self.btn_delete.setText("Excluir" if discrete else "🗑 Excluir")
        # Reaplica os rótulos da lista já carregada.
        current = self.list.currentRow()
        jobs = list(self._jobs.values())
        if jobs:
            self.set_jobs(jobs)
            if 0 <= current < self.list.count():
                self.list.setCurrentRow(current)

    def set_jobs(self, jobs: list[dict[str, Any]]) -> None:
        self._jobs = {j["id"]: j for j in jobs}
        self.list.clear()
        for j in jobs:
            badge = self._status_label(j["status"])
            tags = ", ".join(j.get("tags") or [])
            item = QListWidgetItem(
                f"#{j['id']}  {j['title']}\n{badge}  •  {tags[:80]}"
            )
            item.setData(Qt.ItemDataRole.UserRole, j["id"])
            self.list.addItem(item)
        if jobs:
            self.list.setCurrentRow(0)
        else:
            self.detail_title.setText("Nenhuma automação ainda")
            self.detail_meta.setText("")
            self.detail_body.clear()
            self._set_actions(False)

    def _on_select(self, current: QListWidgetItem | None, _prev: Any) -> None:
        if not current:
            self._set_actions(False)
            return
        job = self._jobs.get(int(current.data(Qt.ItemDataRole.UserRole)))
        if not job:
            return
        self._set_actions(True)
        self.detail_title.setText(f"#{job['id']} — {job['title']}")
        badge = self._status_label(job["status"])
        self.detail_meta.setText(
            f"{badge}\nCriado: {job['created_at']}\nTags: {', '.join(job.get('tags') or [])}"
        )
        body = []
        if job.get("prompt"):
            body.append(f"=== PROMPT ===\n{job['prompt']}\n")
        if job.get("lyrics"):
            body.append(f"=== LYRICS ===\n{job['lyrics']}\n")
        if job.get("error_message"):
            body.append(f"=== ERRO ===\n{job['error_message']}\n")
        if job.get("result"):
            body.append(f"=== RESULTADO ===\n{job['result']}")
        self.detail_body.setPlainText("\n".join(body))

    def _current_job(self) -> dict[str, Any] | None:
        item = self.list.currentItem()
        if not item:
            return None
        return self._jobs.get(int(item.data(Qt.ItemDataRole.UserRole)))

    def _set_actions(self, enabled: bool) -> None:
        self.btn_rerun.setEnabled(enabled)
        self.btn_delete.setEnabled(enabled)

    def _emit_rerun(self) -> None:
        job = self._current_job()
        if job:
            self.rerun_requested.emit(job)

    def _emit_delete(self) -> None:
        job = self._current_job()
        if not job:
            return
        if (
            QMessageBox.question(self, "Excluir", f"Excluir tarefa #{job['id']}?")
            == QMessageBox.StandardButton.Yes
        ):
            self.delete_requested.emit(job["id"])
