from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from treblo_app.app_log import (
    LOG_LEVEL_HIGH,
    LOG_LEVEL_LOW,
    LOG_LEVEL_MEDIUM,
    log_path,
)
from treblo_app.config import AppConfig
from treblo_app.ui.theme import THEME_OPTIONS, is_discrete


class PasswordLineEdit(QWidget):
    """Password field with show/hide toggle (padrão UX)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setPlaceholderText("Senha da conta Treblo")

        self.toggle = QToolButton()
        self.toggle.setCheckable(True)
        self.toggle.setToolTip("Mostrar senha")
        self.toggle.setFixedWidth(36)
        self.toggle.toggled.connect(self._on_toggle)
        self._discrete = False
        self._sync_toggle_label()

        row.addWidget(self.edit, 1)
        row.addWidget(self.toggle)

    def apply_appearance(self, theme_name: str) -> None:
        self._discrete = is_discrete(theme_name)
        self.toggle.setFixedWidth(28 if self._discrete else 36)
        self._sync_toggle_label()

    def _sync_toggle_label(self) -> None:
        checked = self.toggle.isChecked()
        if self._discrete:
            self.toggle.setText("oc." if checked else "ver")
        else:
            self.toggle.setText("🙈" if checked else "👁")
        self.toggle.setToolTip("Ocultar senha" if checked else "Mostrar senha")

    def _on_toggle(self, checked: bool) -> None:
        self.edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self._sync_toggle_label()

    def text(self) -> str:
        return self.edit.text()

    def setText(self, value: str) -> None:  # noqa: N802
        self.edit.setText(value)


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Configurações — Treblo Automator")
        self.setMinimumWidth(540)

        layout = QVBoxLayout(self)

        appearance = QLabel("Aparência")
        appearance.setStyleSheet("font-size: 14px; font-weight: 700;")
        layout.addWidget(appearance)
        appearance_form = QFormLayout()
        self.theme_combo = QComboBox()
        for label, value in THEME_OPTIONS:
            self.theme_combo.addItem(label, value)
        selected_theme = self.theme_combo.findData(config.theme)
        self.theme_combo.setCurrentIndex(max(0, selected_theme))
        self.theme_combo.setToolTip(
            "Normal: marca completa. Discreto: tipografia e controles contidos. "
            "Escuro: só preto, branco e cinza. Escuro discreto: combina os dois."
        )
        self.theme_combo.currentIndexChanged.connect(self._preview_density)
        appearance_form.addRow("Aparência:", self.theme_combo)

        self.log_level_combo = QComboBox()
        for label, value in (
            ("Baixo (erros e ciclo de vida)", LOG_LEVEL_LOW),
            ("Médio (eventos principais)", LOG_LEVEL_MEDIUM),
            ("Alto (diagnóstico completo)", LOG_LEVEL_HIGH),
        ):
            self.log_level_combo.addItem(label, value)
        selected_log = self.log_level_combo.findData(config.log_level)
        self.log_level_combo.setCurrentIndex(max(0, selected_log))
        self.log_level_combo.setToolTip(
            f"Arquivo de log:\n{log_path()}\n"
            "Em diagnóstico forçado o app pode subir para Alto automaticamente."
        )
        appearance_form.addRow("Nível de log:", self.log_level_combo)
        layout.addLayout(appearance_form)

        account = QLabel("Conta Treblo")
        account.setStyleSheet("font-size: 14px; font-weight: 700;")
        layout.addWidget(account)

        account_form = QFormLayout()
        self.email_input = QLineEdit(config.login_email)
        self.email_input.setPlaceholderText("email@exemplo.com")
        account_form.addRow("Usuário / E-mail:", self.email_input)

        self.password_input = PasswordLineEdit()
        self.password_input.setText(config.login_password)
        self.password_input.apply_appearance(config.theme)
        account_form.addRow("Senha:", self.password_input)
        layout.addLayout(account_form)

        tip_login = QLabel(
            "Login no Browser embutido (aba Browser). Lá o CAPTCHA aparece normalmente. "
            "Depois clique em “Usar esta sessão”."
        )
        tip_login.setWordWrap(True)
        tip_login.setStyleSheet("color: #8b93a7; font-size: 12px; padding-bottom: 8px;")
        layout.addWidget(tip_login)

        advanced = QLabel("Avançado")
        advanced.setStyleSheet("font-size: 14px; font-weight: 700;")
        layout.addWidget(advanced)

        form = QFormLayout()

        self.create_url_input = QLineEdit(config.create_url)
        form.addRow("URL Create:", self.create_url_input)

        dir_row = QHBoxLayout()
        self.profile_input = QLineEdit(str(config.browser_profile_dir))
        btn_dir = QPushButton("Escolher...")
        btn_dir.clicked.connect(self._choose_dir)
        dir_row.addWidget(self.profile_input)
        dir_row.addWidget(btn_dir)
        form.addRow("Perfil Playwright (automação):", dir_row)

        self.attach_cb = QCheckBox("Anexar via CDP ao Chrome/Chromium já aberto")
        self.attach_cb.setChecked(config.attach_existing_chrome)
        form.addRow("", self.attach_cb)

        self.cdp_input = QLineEdit(config.cdp_url)
        self.cdp_input.setPlaceholderText("http://127.0.0.1:9333")
        self.cdp_input.setToolTip(
            "Porta do Chrome externo (attach). "
            "Não use 9222 — essa porta é do navegador embutido."
        )
        form.addRow("CDP (Chrome debug):", self.cdp_input)

        self.chrome_cb = QCheckBox("Fallback: Google Chrome do sistema")
        self.chrome_cb.setChecked(config.use_system_chrome)
        form.addRow("", self.chrome_cb)

        self.headless_cb = QCheckBox("Headless (não recomendado)")
        self.headless_cb.setChecked(config.headless)
        form.addRow("", self.headless_cb)

        layout.addLayout(form)

        tip = QLabel(
            "O login visual usa o navegador embutido (WebEngine). "
            "Os campos acima controlam a automação Playwright/CDP "
            "(Create/Farm). Fechar o app não fecha o Chrome externo."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #8b93a7; font-size: 12px;")
        layout.addWidget(tip)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Salvar")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self._save)
        btns.addWidget(cancel)
        btns.addWidget(save)
        layout.addLayout(btns)

    def _preview_density(self) -> None:
        theme = str(self.theme_combo.currentData() or "")
        self.password_input.apply_appearance(theme)

    def _choose_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "Pasta do perfil Playwright (automação)", self.profile_input.text()
        )
        if d:
            self.profile_input.setText(d)

    def _save(self) -> None:
        self.config.theme = str(self.theme_combo.currentData())
        self.config.log_level = str(
            self.log_level_combo.currentData() or LOG_LEVEL_LOW
        )
        self.config.login_email = self.email_input.text().strip()
        self.config.login_password = self.password_input.text()
        self.config.create_url = self.create_url_input.text().strip() or "https://treblo.com/create"
        if self.profile_input.text().strip():
            self.config.browser_profile_dir = Path(self.profile_input.text().strip())
        self.config.attach_existing_chrome = self.attach_cb.isChecked()
        self.config.cdp_url = self.cdp_input.text().strip() or "http://127.0.0.1:9333"
        self.config.use_system_chrome = self.chrome_cb.isChecked()
        self.config.headless = self.headless_cb.isChecked()
        self.accept()
