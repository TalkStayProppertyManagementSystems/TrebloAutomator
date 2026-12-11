from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from treblo_app.session_cookies import (
    SessionCookieJar,
    bind_profile_cookies,
    restore_profile_cookies,
)
from treblo_app.ui.theme import THEME_CORPORATE_TEAMS


_CORPORATE_SITE_CSS = """
:root {
  color-scheme: dark !important;
  --background: #111827 !important;
  --foreground: #f7f8fa !important;
  --card: #182235 !important;
  --card-foreground: #f7f8fa !important;
  --popover: #182235 !important;
  --popover-foreground: #f7f8fa !important;
  --primary: #4f64b5 !important;
  --primary-foreground: #ffffff !important;
  --secondary: #27344a !important;
  --secondary-foreground: #f7f8fa !important;
  --muted: #27344a !important;
  --muted-foreground: #aeb8ca !important;
  --accent: #263b63 !important;
  --accent-foreground: #ffffff !important;
  --border: #3b4a64 !important;
  --input: #3b4a64 !important;
  --ring: #6277c8 !important;
}
html, body { background: #111827 !important; color: #f7f8fa !important; }
header, nav, aside, footer { border-color: #3b4a64 !important; }
input, textarea, select {
  background-color: #1d2738 !important;
  color: #f7f8fa !important;
  border-color: #3b4a64 !important;
}
button, [role="button"] { border-color: #465d82 !important; }
a { color: #9db4f2 !important; }
/* No modo corporativo, o logo colorido fica monocromático e discreto. */
img[src*="TrebloLogo"] {
  filter: brightness(0) invert(1) !important;
  opacity: .58 !important;
}
/* O editor pinta o fundo promocional vermelho em um canvas, não em CSS. */
canvas.absolute.inset-0.size-full { opacity: 0 !important; }
.treblo-corporate-recolor,
.treblo-corporate-recolor::before,
.treblo-corporate-recolor::after {
  background-color: #263b63 !important;
  background-image: none !important;
}
"""


class _EmbeddedPage(QWebEnginePage):
    """Abre popups OAuth na mesma área, sem injetar JavaScript."""

    def createWindow(self, _type: QWebEnginePage.WebWindowType) -> QWebEnginePage:  # noqa: N802
        return self


class BrowserPanel(QWidget):
    """Chromium persistente: login/CAPTCHA totalmente manual e sessão automática."""

    session_ready = Signal(str, bool)
    status_message = Signal(str)

    def __init__(
        self,
        profile_dir: Path,
        storage_state_path: Path,
        login_url: str = "https://treblo.com/login",
        create_url: str = "https://treblo.com/create",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.login_url = login_url
        self.create_url = create_url
        self.storage_state_path = Path(storage_state_path)
        self.profile_dir = Path(profile_dir)
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._session_saved = False
        self._login_watch = False
        self._theme_name = ""

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(lambda: self.export_session(auto=True))

        self.cookie_jar = SessionCookieJar(self)
        self.profile = QWebEngineProfile("TrebloEmbedded", self)
        self.profile.setPersistentStoragePath(str(self.profile_dir / "storage"))
        self.profile.setCachePath(str(self.profile_dir / "cache"))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        # Não alterar User-Agent: Turnstile compara UA e Client Hints.
        self.profile.setHttpAcceptLanguage("pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7")
        bind_profile_cookies(self.profile, self.cookie_jar)

        settings = self.profile.settings()
        for attr in (
            QWebEngineSettings.WebAttribute.JavascriptEnabled,
            QWebEngineSettings.WebAttribute.LocalStorageEnabled,
            QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,
            QWebEngineSettings.WebAttribute.FocusOnNavigationEnabled,
            QWebEngineSettings.WebAttribute.WebGLEnabled,
            QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled,
        ):
            settings.setAttribute(attr, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        tip = QLabel(
            "Login 100% manual, sem scripts: digite no próprio site, marque o CAPTCHA "
            "e clique Log in. Ao entrar, a sessão fica guardada neste PC."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #8b93a7; font-size: 12px;")
        root.addWidget(tip)

        bar = QHBoxLayout()
        back = QPushButton("←")
        back.setFixedWidth(36)
        back.clicked.connect(lambda: self.view.back())
        reload_btn = QPushButton("↻")
        reload_btn.setFixedWidth(36)
        reload_btn.clicked.connect(lambda: self.view.reload())
        self.url_edit = QLineEdit()
        self.url_edit.returnPressed.connect(self._go_url)
        go = QPushButton("Ir")
        go.clicked.connect(self._go_url)
        login = QPushButton("Login")
        login.clicked.connect(self.open_login)
        create = QPushButton("Create")
        create.clicked.connect(self.open_create)
        for widget in (back, reload_btn):
            bar.addWidget(widget)
        bar.addWidget(self.url_edit, 1)
        for widget in (go, login, create):
            bar.addWidget(widget)
        root.addLayout(bar)

        self.view = QWebEngineView(self)
        self.view.setMinimumHeight(420)
        self.view.setStyleSheet("background-color: #ffffff;")
        self.page = _EmbeddedPage(self.profile, self.view)
        self.view.setPage(self.page)
        self.view.urlChanged.connect(self._on_url_changed)
        self.view.loadFinished.connect(self._on_load_finished)
        self.view.loadProgress.connect(self._on_load_progress)
        self.page.renderProcessTerminated.connect(self._on_render_crash)
        root.addWidget(self.view, 1)

        bottom = QHBoxLayout()
        self.session_label = QLabel("Sessão: verificando…")
        self.session_label.setStyleSheet("color: #b8c0d4;")
        bottom.addWidget(self.session_label, 1)
        save = QPushButton("Salvar sessão agora")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(lambda: self.export_session(auto=False))
        bottom.addWidget(save)
        root.addLayout(bottom)

        self.cookie_jar.changed.connect(self._on_cookies_changed)
        QTimer.singleShot(250, self.bootstrap)

    def set_credentials(self, email: str, password: str) -> None:
        # Intencionalmente não injeta credenciais. A injeção invalidava o CAPTCHA.
        del email, password

    def set_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        self._apply_site_theme()

    def _apply_site_theme(self) -> None:
        css = _CORPORATE_SITE_CSS if self._theme_name == THEME_CORPORATE_TEAMS else ""
        script = f"""
        (() => {{
          const id = 'treblo-corporate-theme';
          let style = document.getElementById(id);
          const css = {json.dumps(css)};
          if (!css) {{
            if (window.__trebloCorporateObserver) {{
              window.__trebloCorporateObserver.disconnect();
              delete window.__trebloCorporateObserver;
            }}
            document.querySelectorAll('.treblo-corporate-recolor').forEach(
              element => element.classList.remove('treblo-corporate-recolor')
            );
            if (style) style.remove();
            return;
          }}
          if (!style) {{
            style = document.createElement('style');
            style.id = id;
            (document.head || document.documentElement).appendChild(style);
          }}
          style.textContent = css;
          const recolor = root => {{
            const elements = root.querySelectorAll ? [root, ...root.querySelectorAll('*')] : [];
            for (const element of elements) {{
              if (!(element instanceof HTMLElement)) continue;
              const styles = getComputedStyle(element);
              const channels = (styles.backgroundColor.match(/[\\d.]+/g) || []).map(Number);
              const redDominant = channels.length >= 3
                && channels[0] > 80
                && channels[0] > channels[1] * 1.25
                && channels[0] > channels[2] * 1.15
                && (channels.length < 4 || channels[3] > 0.1);
              const hasGradient = styles.backgroundImage.includes('gradient(');
              if (redDominant || hasGradient) {{
                element.classList.add('treblo-corporate-recolor');
              }}
            }}
          }};
          recolor(document.body || document.documentElement);
          if (!window.__trebloCorporateObserver) {{
            window.__trebloCorporateObserver = new MutationObserver(records => {{
              for (const record of records) {{
                for (const node of record.addedNodes) {{
                  if (node instanceof HTMLElement) recolor(node);
                }}
              }}
            }});
            window.__trebloCorporateObserver.observe(
              document.documentElement, {{childList: true, subtree: true}}
            );
          }}
        }})()
        """
        self.page.runJavaScript(script)

    def bootstrap(self) -> None:
        # O próprio perfil WebEngine persiste cookies/localStorage entre aberturas.
        self._login_watch = True
        if self.storage_state_path.is_file():
            restored = restore_profile_cookies(
                self.profile, self.storage_state_path
            )
            self.status_message.emit(
                f"Restaurando sessão persistente ({restored} cookies)…"
            )
            self.view.setUrl(QUrl(self.create_url))
        else:
            self.open_login()

    def open_login(self, autofill: bool = False) -> None:
        del autofill
        self._login_watch = True
        self._session_saved = False
        self.status_message.emit(
            "Login manual: digite no site, marque o CAPTCHA e clique Log in. "
            "O app não toca no formulário."
        )
        self.view.setUrl(QUrl(self.login_url))

    def open_create(self) -> None:
        self._login_watch = True
        self.view.setUrl(QUrl(self.create_url))

    def export_session(self, auto: bool = False) -> None:
        # Treblo/Clerk pode manter a autenticação no localStorage em vez de
        # cookie. A coleta é assíncrona no WebEngine.
        self.page.runJavaScript(
            """
            (() => {
              const items = [];
              for (let i = 0; i < localStorage.length; i++) {
                const name = localStorage.key(i);
                items.push({name, value: localStorage.getItem(name) || ''});
              }
              return {origin: location.origin, items};
            })()
            """,
            lambda data: self._finish_export(data, auto),
        )

    def _finish_export(self, data, auto: bool) -> None:
        count = self.cookie_jar.count()
        origins: list[dict] = []
        if isinstance(data, dict):
            origin = str(data.get("origin") or "")
            items = data.get("items") or []
            if origin.startswith("http") and isinstance(items, list):
                origins.append({"origin": origin, "localStorage": items})
        if count == 0 and not origins:
            return
        path = self.cookie_jar.save_storage_state(
            self.storage_state_path, origins=origins
        )
        self._session_saved = True
        local_count = len(origins[0]["localStorage"]) if origins else 0
        msg = (
            f"Sessão salva automaticamente ({count} cookies, {local_count} itens)."
            if auto
            else f"Sessão salva ({count} cookies, {local_count} itens)."
        )
        self.session_label.setText(msg)
        self.status_message.emit(msg)
        self.session_ready.emit(str(path), auto)

    def _go_url(self) -> None:
        text = self.url_edit.text().strip()
        if not text:
            return
        if not text.startswith("http"):
            text = "https://" + text
        self.view.setUrl(QUrl(text))

    def _on_url_changed(self, url: QUrl) -> None:
        text = url.toString()
        self.url_edit.setText(text)

    def _on_load_progress(self, percent: int) -> None:
        if percent < 100:
            self.session_label.setText(f"Carregando… {percent}%")

    def _on_load_finished(self, ok: bool) -> None:
        url = self.view.url().toString()
        if not ok:
            self.session_label.setText("Falha ao carregar — use ↻")
            self.status_message.emit(f"Falha ao carregar: {url}")
            return
        self._apply_site_theme()
        low = url.lower()
        if "/login" in low:
            self._login_watch = True
            self.session_label.setText(
                "Faça login manualmente; CAPTCHA sem interferência do app"
            )
            self.status_message.emit(
                "Página de login pronta. O app não preenche, clica ou recarrega."
            )
        elif "treblo.com" in low:
            if self.cookie_jar.has_treblo_session():
                self._login_success("cookie de sessão detectado")
            else:
                self._inspect_local_session()

    def _on_cookies_changed(self) -> None:
        if self.cookie_jar.has_treblo_session():
            self._login_success("cookie de sessão detectado")

    def _inspect_local_session(self) -> None:
        self.page.runJavaScript(
            """
            (() => {
              const keys = [];
              for (let i = 0; i < localStorage.length; i++) {
                keys.push(localStorage.key(i) || '');
              }
              return keys;
            })()
            """,
            self._on_local_session_keys,
        )

    def _on_local_session_keys(self, keys) -> None:
        keys = [str(k).lower() for k in (keys or [])]
        auth_tokens = ("clerk", "session", "token", "auth", "jwt")
        if any(any(token in key for token in auth_tokens) for key in keys):
            self._login_success("armazenamento de sessão detectado")
        else:
            self.session_label.setText("Site aberto, mas sessão não autenticada")

    def _login_success(self, reason: str) -> None:
        if not self._login_watch and self._session_saved:
            return
        self._login_watch = False
        self.session_label.setText("Logado — salvando sessão…")
        self.status_message.emit(f"Login OK ({reason}).")
        self._save_timer.start(700)

    def _on_render_crash(self, status, code) -> None:
        # Não recarregar automaticamente: recarga reinicia Turnstile.
        self.session_label.setText("Chromium parou — clique Login para reabrir")
        self.status_message.emit(
            f"Chromium parou (status={status}, code={code}); sem recarga automática."
        )
