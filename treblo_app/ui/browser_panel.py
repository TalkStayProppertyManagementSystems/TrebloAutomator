from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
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

from treblo_app.session_cookies import SessionCookieJar, bind_profile_cookies

# JS: detecta CAPTCHA / estado do form sem clicar em nada
_JS_PAGE_STATE = r"""
(function() {
  const url = location.href || '';
  const body = ((document.body && document.body.innerText) || '').slice(0, 8000);
  if (!/\/login/i.test(url) && /treblo\.com/i.test(url)) return 'logged-in';
  if (/300030|captcha verification failed/i.test(body)) return 'captcha-error';
  if (/invalid (email|password)|incorrect password|wrong password/i.test(body))
    return 'bad-credentials';
  const frames = Array.from(document.querySelectorAll('iframe')).map(f =>
    ((f.src || '') + ' ' + (f.title || '')).toLowerCase()
  ).join(' ');
  const hasCaptcha =
    /turnstile|hcaptcha|recaptcha|captcha|cloudflare/i.test(frames) ||
    !!document.querySelector(
      '[data-sitekey], .cf-turnstile, iframe[src*="turnstile"], iframe[src*="hcaptcha"], iframe[src*="recaptcha"]'
    ) ||
    /verificando|verifying|checking your browser|i'?m not a robot|não sou um robô/i.test(body);
  if (hasCaptcha) return 'captcha-wait';
  const emailEl = document.querySelector('input[type="email"], input[name="email"]');
  const passEl = document.querySelector('input[type="password"]');
  if (!emailEl || !passEl) return 'waiting-form';
  return 'ready';
})();
"""


class _EmbeddedPage(QWebEnginePage):
    """Mantém popups/OAuth na mesma view (CAPTCHA/iframes intactos)."""

    external_url = Signal(QUrl)

    def __init__(self, profile: QWebEngineProfile, parent: QWidget | None = None) -> None:
        super().__init__(profile, parent)
        self._view: QWebEngineView | None = None

    def set_view(self, view: QWebEngineView) -> None:
        self._view = view

    def createWindow(self, _type: QWebEnginePage.WebWindowType) -> QWebEnginePage:  # noqa: N802
        return self

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)


class BrowserPanel(QWidget):
    """Chromium embutido — login 1x, CAPTCHA manual sem re-submit (sem loop)."""

    session_ready = Signal(str, bool)  # path, auto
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

        self._email = ""
        self._password = ""
        # Estados do fluxo de login
        self._autofill_pending = False
        self._submit_done = False  # já clicou Log in uma vez → NÃO clica de novo
        self._hands_off = False  # CAPTCHA / pós-submit: só observa
        self._login_watch = False
        self._session_saved = False
        self._form_retries = 0
        self._poll_ticks = 0

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(lambda: self.export_session(auto=True))

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll_login_progress)

        self.cookie_jar = SessionCookieJar(self)

        self.profile = QWebEngineProfile("TrebloEmbedded", self)
        self.profile.setPersistentStoragePath(str(self.profile_dir / "storage"))
        self.profile.setCachePath(str(self.profile_dir / "cache"))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        self.profile.setHttpUserAgent(CHROME_UA)
        self.profile.setHttpAcceptLanguage("pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7")
        bind_profile_cookies(self.profile, self.cookie_jar)

        settings = self.profile.settings()
        for attr, val in (
            (QWebEngineSettings.WebAttribute.JavascriptEnabled, True),
            (QWebEngineSettings.WebAttribute.LocalStorageEnabled, True),
            (QWebEngineSettings.WebAttribute.PluginsEnabled, True),
            (QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True),
            (QWebEngineSettings.WebAttribute.FocusOnNavigationEnabled, True),
            (QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True),
            (QWebEngineSettings.WebAttribute.WebGLEnabled, True),
            (QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True),
        ):
            settings.setAttribute(attr, val)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        tip = QLabel(
            "Preenche e-mail/senha e envia UMA vez. Se o CAPTCHA aparecer, "
            "marque e aguarde — o app NÃO reenvia (evita o loop). A sessão salva sozinha."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #8b93a7; font-size: 12px;")
        root.addWidget(tip)

        bar = QHBoxLayout()
        self.btn_back = QPushButton("←")
        self.btn_back.setFixedWidth(36)
        self.btn_back.clicked.connect(self._back)
        self.btn_reload = QPushButton("↻")
        self.btn_reload.setFixedWidth(36)
        self.btn_reload.clicked.connect(self._reload)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://treblo.com/login")
        self.url_edit.returnPressed.connect(self._go_url)
        self.btn_go = QPushButton("Ir")
        self.btn_go.clicked.connect(self._go_url)
        self.btn_login = QPushButton("Login")
        self.btn_login.clicked.connect(lambda: self.open_login(autofill=True))
        self.btn_create = QPushButton("Create")
        self.btn_create.clicked.connect(self.open_create)
        bar.addWidget(self.btn_back)
        bar.addWidget(self.btn_reload)
        bar.addWidget(self.url_edit, 1)
        bar.addWidget(self.btn_go)
        bar.addWidget(self.btn_login)
        bar.addWidget(self.btn_create)
        root.addLayout(bar)

        self.view = QWebEngineView(self)
        self.view.setMinimumHeight(420)
        self.view.setStyleSheet("background-color: #ffffff;")
        self.page = _EmbeddedPage(self.profile, self.view)
        self.page.set_view(self.view)
        self.page.external_url.connect(self._open_external)
        self.page.renderProcessTerminated.connect(self._on_render_crash)
        self.view.setPage(self.page)
        self.view.urlChanged.connect(self._on_url_changed)
        self.view.loadFinished.connect(self._on_load_finished)
        self.view.loadProgress.connect(self._on_load_progress)
        root.addWidget(self.view, 1)

        bottom = QHBoxLayout()
        self.session_label = QLabel("Sessão: aguardando login / CAPTCHA")
        self.session_label.setStyleSheet("color: #b8c0d4;")
        bottom.addWidget(self.session_label, 1)
        self.btn_use_session = QPushButton("Salvar sessão agora")
        self.btn_use_session.setObjectName("PrimaryButton")
        self.btn_use_session.clicked.connect(lambda: self.export_session(auto=False))
        bottom.addWidget(self.btn_use_session)
        root.addLayout(bottom)

        self.cookie_jar.changed.connect(self._on_cookies_changed)
        QTimer.singleShot(200, self.bootstrap)

    def set_credentials(self, email: str, password: str) -> None:
        self._email = (email or "").strip()
        self._password = password or ""

    def bootstrap(self) -> None:
        if self.storage_state_path.is_file() or self.cookie_jar.has_treblo_session():
            self.status_message.emit("Sessão anterior encontrada — verificando…")
            self._autofill_pending = False
            self._hands_off = True
            self._login_watch = True
            self.view.setUrl(QUrl(self.create_url))
            QTimer.singleShot(2800, self._verify_restored_session)
            return
        self.open_login(autofill=True)

    def open_login(self, autofill: bool = True) -> None:
        self._session_saved = False
        self._submit_done = False
        self._hands_off = False
        self._form_retries = 0
        self._poll_ticks = 0
        self._autofill_pending = bool(autofill and self._email and self._password)
        self._login_watch = True
        self._poll_timer.stop()
        if self._autofill_pending:
            self.status_message.emit(
                "Abrindo login — preencho e envio uma vez. "
                "Se CAPTCHA aparecer, marque e espere (sem reenvio)."
            )
        else:
            self.status_message.emit(
                "Abrindo login. Salve e-mail/senha na barra para preenchimento."
            )
        self.view.setUrl(QUrl(self.login_url))

    def open_create(self) -> None:
        self._autofill_pending = False
        self._hands_off = True
        self._poll_timer.stop()
        self.view.setUrl(QUrl(self.create_url))

    def export_session(self, auto: bool = False) -> None:
        n = self.cookie_jar.count()
        if n == 0 and self.storage_state_path.is_file():
            self._session_saved = True
            msg = "Sessão anterior mantida (aguardando cookies do perfil)."
            self.session_label.setText(msg)
            self.status_message.emit(msg)
            self.session_ready.emit(str(self.storage_state_path), True)
            return
        if n == 0:
            self.status_message.emit(
                "Nenhum cookie ainda. Conclua o login e aguarde a sessão salvar."
            )
            return
        path = self.cookie_jar.save_storage_state(self.storage_state_path)
        self._session_saved = True
        msg = (
            f"Sessão salva automaticamente ({n} cookies)."
            if auto
            else f"Sessão salva ({n} cookies) → automação liberada."
        )
        self.session_label.setText(msg)
        self.status_message.emit(msg)
        self.session_ready.emit(str(path), bool(auto))

    def _back(self) -> None:
        self.view.back()

    def _reload(self) -> None:
        # Reload manual pelo usuário — libera novo autofill só se pedir Login de novo
        self._submit_done = False
        self._hands_off = False
        self.view.reload()

    def _go_url(self) -> None:
        text = self.url_edit.text().strip()
        if not text:
            return
        if not text.startswith("http"):
            text = "https://" + text
        self.view.setUrl(QUrl(text))

    def _on_url_changed(self, url: QUrl) -> None:
        self.url_edit.setText(url.toString())
        self._refresh_session_hint()
        low = url.toString().lower()
        if "treblo.com" in low and "/login" not in low:
            self._on_login_success("URL saiu de /login")

    def _on_load_progress(self, pct: int) -> None:
        if pct < 100 and not self._hands_off:
            self.session_label.setText(f"Carregando… {pct}%")

    def _on_load_finished(self, ok: bool) -> None:
        url = self.view.url().toString()
        if not ok:
            self.session_label.setText("Falha ao carregar — clique em ↻ ou Login")
            self.status_message.emit(f"Falha ao carregar: {url or '(vazio)'}")
            return
        self.status_message.emit(f"Página carregada: {url}")
        self._refresh_session_hint()
        low = url.lower()

        if "treblo.com" in low and "/login" not in low:
            self._on_login_success("Página Create/app carregada")
            return

        # Em CAPTCHA / pós-submit: NÃO dispara autofill de novo (isso causava o loop)
        if self._hands_off or self._submit_done:
            self._start_poll()
            return

        if self._autofill_pending and "/login" in low:
            QTimer.singleShot(1100, self._try_autofill_login)

    def _on_render_crash(self, status, code) -> None:
        # Durante CAPTCHA, reload automático reinicia o desafio → só avisa
        if self._hands_off or self._submit_done:
            self.status_message.emit(
                f"Chromium reiniciou durante CAPTCHA (status={status}). "
                "Marque o CAPTCHA de novo se precisar — sem reenvio automático."
            )
            return
        self.status_message.emit(
            f"Chromium embutido reiniciou (status={status}, code={code}). Recarregando…"
        )
        QTimer.singleShot(400, self._reload)

    def _on_cookies_changed(self) -> None:
        self._refresh_session_hint()
        if self.cookie_jar.has_treblo_session():
            self._schedule_auto_save(delay_ms=800)
            if self._login_watch:
                self._on_login_success("Cookies de sessão detectados")

    def _schedule_auto_save(self, delay_ms: int = 800) -> None:
        self._save_timer.start(max(200, int(delay_ms)))

    def _refresh_session_hint(self) -> None:
        n = self.cookie_jar.count()
        if self._session_saved and self.storage_state_path.is_file():
            self.session_label.setText(f"Sessão salva neste PC ({n} cookies)")
        elif self._hands_off and self._submit_done:
            self.session_label.setText(
                "Aguardando CAPTCHA/login… não reenvio (evita loop)"
            )
        elif self.cookie_jar.has_treblo_session():
            self.session_label.setText(f"Login detectado ({n} cookies) — salvando…")
        else:
            self.session_label.setText(
                f"Sessão: aguardando login / CAPTCHA ({n} cookies)"
            )

    def _on_login_success(self, reason: str) -> None:
        self._login_watch = False
        self._autofill_pending = False
        self._hands_off = True
        self._submit_done = True
        self._poll_timer.stop()
        self.session_label.setText("Logado — salvando sessão…")
        self.status_message.emit(f"Login OK ({reason}). Salvando sessão.")
        self._schedule_auto_save(delay_ms=400)
        # Garante Create aberto
        low = self.view.url().toString().lower()
        if "/login" in low:
            QTimer.singleShot(600, lambda: self.view.setUrl(QUrl(self.create_url)))

    def _start_poll(self) -> None:
        if not self._poll_timer.isActive():
            self._poll_ticks = 0
            self._poll_timer.start()

    def _poll_login_progress(self) -> None:
        """Só observa — nunca clica de novo (quebra o loop do CAPTCHA)."""
        if not self._login_watch:
            self._poll_timer.stop()
            return
        self._poll_ticks += 1
        # ~10 min (2s * 300)
        if self._poll_ticks > 300:
            self._poll_timer.stop()
            self.status_message.emit(
                "Tempo esgotado aguardando login. Marque o CAPTCHA e clique Log in "
                "manualmente, ou use Google."
            )
            return
        low = self.view.url().toString().lower()
        if "treblo.com" in low and "/login" not in low:
            self._on_login_success("Poll: URL autenticada")
            return
        if self.cookie_jar.has_treblo_session():
            self._on_login_success("Poll: cookies de sessão")
            return
        self.page.runJavaScript(_JS_PAGE_STATE, self._on_poll_state)

    def _on_poll_state(self, result) -> None:
        result = str(result or "")
        if result == "logged-in":
            self._on_login_success("Poll JS: logado")
        elif result == "captcha-wait":
            self.session_label.setText("CAPTCHA em andamento — marque e aguarde")
            if self._poll_ticks % 5 == 1:
                self.status_message.emit(
                    "CAPTCHA ativo. Não reenvio o formulário. Aguarde processar."
                )
        elif result == "captcha-error":
            self.session_label.setText("CAPTCHA falhou — marque de novo e clique Log in")
            if self._poll_ticks % 5 == 1:
                self.status_message.emit(
                    "Erro 300030. Resolva o CAPTCHA e clique Log in VOCÊ "
                    "(app não reclica para não reiniciar o desafio)."
                )
        elif result == "bad-credentials":
            self._poll_timer.stop()
            self.status_message.emit("E-mail/senha rejeitados. Confira na barra lateral.")

    def _verify_restored_session(self) -> None:
        self.page.runJavaScript(_JS_PAGE_STATE, self._on_verify_restored)

    def _on_verify_restored(self, result) -> None:
        result = str(result or "")
        if result == "logged-in":
            self._on_login_success("Sessão anterior válida")
            return
        low = self.view.url().toString().lower()
        if "treblo.com" in low and "/login" not in low:
            self._on_login_success("Create aberto com sessão")
            return
        self.status_message.emit("Sessão anterior expirou — abrindo login.")
        self.open_login(autofill=True)

    def _open_external(self, url: QUrl) -> None:
        QDesktopServices.openUrl(url)

    def _try_autofill_login(self) -> None:
        if not self._autofill_pending or self._submit_done or self._hands_off:
            return
        if "/login" not in self.view.url().toString().lower():
            self._autofill_pending = False
            return
        # Antes de tocar no form, vê se já há CAPTCHA
        self.page.runJavaScript(_JS_PAGE_STATE, self._on_pre_autofill_state)

    def _on_pre_autofill_state(self, result) -> None:
        result = str(result or "")
        if not self._autofill_pending or self._submit_done:
            return
        if result == "logged-in":
            self._on_login_success("Já estava logado")
            return
        if result == "waiting-form":
            self._form_retries += 1
            if self._form_retries <= 10:
                QTimer.singleShot(700, self._try_autofill_login)
            else:
                self.status_message.emit(
                    "Formulário de login não apareceu. Recarregue ou use Google."
                )
            return
        if result in ("captcha-wait", "captcha-error"):
            # Só preenche campos; NÃO clica — usuário resolve CAPTCHA e clica Log in
            self._fill_credentials_only()
            return
        if result in ("ready",):
            self._fill_and_submit_once()
            return
        # Estados desconhecidos: tenta preencher sem submit agressivo
        self._fill_credentials_only()

    def _fill_credentials_only(self) -> None:
        self._hands_off = True
        self._autofill_pending = False
        email = json.dumps(self._email)
        password = json.dumps(self._password)
        js = f"""
        (function() {{
          const email = {email};
          const password = {password};
          const emailEl = document.querySelector(
            'input[type="email"], input[name="email"], input[autocomplete="email"]'
          );
          const passEl = document.querySelector(
            'input[type="password"], input[name="password"]'
          );
          if (!emailEl || !passEl) return 'no-form';
          const setVal = (el, val) => {{
            el.focus();
            const desc = Object.getOwnPropertyDescriptor(
              window.HTMLInputElement.prototype, 'value'
            );
            if (desc && desc.set) desc.set.call(el, val); else el.value = val;
            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
          }};
          setVal(emailEl, email);
          setVal(passEl, password);
          return 'filled';
        }})();
        """
        self.page.runJavaScript(js, self._on_fill_only_result)

    def _on_fill_only_result(self, result) -> None:
        if str(result) == "filled":
            self.session_label.setText(
                "Campos preenchidos — marque o CAPTCHA e clique Log in"
            )
            self.status_message.emit(
                "CAPTCHA detectado. Preenchi e-mail/senha. "
                "Marque o CAPTCHA e clique Log in você (sem reenvio automático)."
            )
            self._start_poll()
        else:
            self.status_message.emit(
                "CAPTCHA na tela. Preencha/logue manualmente e aguarde."
            )
            self._start_poll()

    def _fill_and_submit_once(self) -> None:
        if self._submit_done or self._hands_off:
            return
        email = json.dumps(self._email)
        password = json.dumps(self._password)
        js = f"""
        (function() {{
          const email = {email};
          const password = {password};
          const body = ((document.body && document.body.innerText) || '');
          if (/300030|captcha verification failed/i.test(body)) return 'captcha-error';
          const frames = Array.from(document.querySelectorAll('iframe')).map(f =>
            ((f.src||'')+' '+(f.title||'')).toLowerCase()
          ).join(' ');
          if (/turnstile|hcaptcha|recaptcha|captcha/i.test(frames)) return 'captcha-present';

          const emailEl = document.querySelector(
            'input[type="email"], input[name="email"], input[autocomplete="email"]'
          );
          const passEl = document.querySelector(
            'input[type="password"], input[name="password"]'
          );
          if (!emailEl || !passEl) return 'waiting-form';

          const setVal = (el, val) => {{
            el.focus();
            const desc = Object.getOwnPropertyDescriptor(
              window.HTMLInputElement.prototype, 'value'
            );
            if (desc && desc.set) desc.set.call(el, val); else el.value = val;
            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
          }};
          setVal(emailEl, email);
          setVal(passEl, password);

          const btn = Array.from(document.querySelectorAll('button')).find(b =>
            /^\\s*log in\\s*$/i.test((b.innerText || b.textContent || ''))
          ) || document.querySelector('button[type="submit"]');
          if (!btn) return 'filled-no-button';
          btn.click();
          return 'submitted';
        }})();
        """
        self.page.runJavaScript(js, self._on_submit_result)

    def _on_submit_result(self, result) -> None:
        result = str(result or "")
        if result == "waiting-form":
            self._form_retries += 1
            if self._form_retries <= 10 and not self._submit_done:
                QTimer.singleShot(700, self._fill_and_submit_once)
            return
        if result == "captcha-present" or result == "captcha-error":
            self._fill_credentials_only()
            return
        if result == "filled-no-button":
            self._autofill_pending = False
            self._hands_off = True
            self.status_message.emit("Campos preenchidos. Clique em Log in manualmente.")
            self._start_poll()
            return
        if result == "submitted":
            # CRÍTICO: nunca mais clicar automaticamente
            self._submit_done = True
            self._hands_off = True
            self._autofill_pending = False
            self.session_label.setText(
                "Login enviado 1x — se CAPTCHA aparecer, marque e aguarde"
            )
            self.status_message.emit(
                "Enviei o login uma única vez. Não vou reenviar "
                "(isso evitava o loop do CAPTCHA). Aguarde processar."
            )
            self._start_poll()
