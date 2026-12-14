from __future__ import annotations

import json
import shutil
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

from treblo_app.app_log import get_logger
from treblo_app.session_cookies import (
    SessionCookieJar,
    bind_profile_cookies,
    clear_auth_cookies,
    local_storage_for_origin,
    restore_profile_cookies,
)
from treblo_app.ui.theme import is_monochrome, site_css_for

log = get_logger("treblo.ui.browser")

# Detecta estado do login sem clicar em nada.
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
  const emailEl = document.querySelector(
    'input[type="email"], input[name="email"], input[autocomplete="email"]'
  );
  const passEl = document.querySelector(
    'input[type="password"], input[name="password"]'
  );
  if (!emailEl || !passEl) return 'waiting-form';
  return 'ready';
})();
"""


class _EmbeddedPage(QWebEnginePage):
    """Abre popups OAuth na mesma área."""

    def createWindow(self, _type: QWebEnginePage.WebWindowType) -> QWebEnginePage:  # noqa: N802
        return self


class BrowserPanel(QWidget):
    """Chromium persistente: preenche e-mail/senha salvos; CAPTCHA fica manual."""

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
        self._email = ""
        self._password = ""
        self._autofill_pending = False
        self._submit_done = False
        self._hands_off = False
        self._form_retries = 0
        self._turnstile_waits = 0
        self._api_verify_pending = False
        self._clearing_auth = False
        self._login_attempts = 0

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(lambda: self.export_session(auto=True))
        self._api_poll_timer = QTimer(self)
        self._api_poll_timer.setInterval(1500)
        self._api_poll_timer.timeout.connect(self._verify_api_session)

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
            "Com e-mail/senha salvos na barra, o app preenche o formulário. "
            "Se aparecer CAPTCHA, marque você e clique Log in. "
            "A sessão fica guardada neste PC."
        )
        tip.setWordWrap(True)
        tip.setObjectName("MutedText")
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
        login.clicked.connect(lambda: self.open_login(autofill=True))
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
        self.session_label.setObjectName("MutedText")
        bottom.addWidget(self.session_label, 1)
        save = QPushButton("Salvar sessão agora")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(lambda: self.export_session(auto=False))
        bottom.addWidget(save)
        root.addLayout(bottom)

        self.cookie_jar.changed.connect(self._on_cookies_changed)
        QTimer.singleShot(250, self.bootstrap)

    def set_credentials(self, email: str, password: str) -> None:
        self._email = (email or "").strip()
        self._password = password or ""
        log.info(
            "credenciais atualizadas | email=%s senha=%s",
            bool(self._email),
            bool(self._password),
        )

    def has_credentials(self) -> bool:
        return bool(self._email and self._password)

    def set_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        self._apply_site_theme()

    def _apply_site_theme(self) -> None:
        css = site_css_for(self._theme_name)
        mono = is_monochrome(self._theme_name)
        script = f"""
        (() => {{
          const id = 'treblo-appearance-theme';
          let style = document.getElementById(id);
          const css = {json.dumps(css)};
          const mono = {json.dumps(mono)};
          if (window.__trebloMonoObserver) {{
            window.__trebloMonoObserver.disconnect();
            delete window.__trebloMonoObserver;
          }}
          document.querySelectorAll('.treblo-mono-recolor').forEach(
            element => element.classList.remove('treblo-mono-recolor')
          );
          if (!css) {{
            if (style) style.remove();
            return;
          }}
          if (!style) {{
            style = document.createElement('style');
            style.id = id;
            (document.head || document.documentElement).appendChild(style);
          }}
          style.textContent = css;
          if (!mono) return;
          const recolor = root => {{
            const elements = root.querySelectorAll ? [root, ...root.querySelectorAll('*')] : [];
            for (const element of elements) {{
              if (!(element instanceof HTMLElement)) continue;
              const styles = getComputedStyle(element);
              const channels = (styles.backgroundColor.match(/[\\d.]+/g) || []).map(Number);
              const colorful = channels.length >= 3
                && Math.max(channels[0], channels[1], channels[2])
                  - Math.min(channels[0], channels[1], channels[2]) > 28
                && (channels.length < 4 || channels[3] > 0.1);
              const hasGradient = styles.backgroundImage.includes('gradient(');
              if (colorful || hasGradient) {{
                element.classList.add('treblo-mono-recolor');
              }}
            }}
          }};
          recolor(document.body || document.documentElement);
          window.__trebloMonoObserver = new MutationObserver(records => {{
            for (const record of records) {{
              for (const node of record.addedNodes) {{
                if (node instanceof HTMLElement) recolor(node);
              }}
            }}
          }});
          window.__trebloMonoObserver.observe(
            document.documentElement, {{childList: true, subtree: true}}
          );
        }})()
        """
        self.page.runJavaScript(script)

    def bootstrap(self) -> None:
        # O próprio perfil WebEngine persiste cookies/localStorage entre aberturas.
        self._login_watch = True
        log.info(
            "bootstrap | storage_exists=%s path=%s credentials=%s",
            self.storage_state_path.is_file(),
            self.storage_state_path,
            self.has_credentials(),
        )
        if self.storage_state_path.is_file():
            restored = restore_profile_cookies(
                self.profile, self.storage_state_path
            )
            log.info("cookies restaurados=%s", restored)
            self.status_message.emit(
                f"Restaurando sessão persistente ({restored} cookies)…"
            )
            self._hands_off = True
            self.view.setUrl(QUrl(self.create_url))
            # Só aceita sessão se a API autenticar de verdade.
            QTimer.singleShot(2500, self._verify_api_session)
        else:
            self.open_login(autofill=True)

    def open_login(self, autofill: bool = True) -> None:
        log.info(
            "open_login url=%s autofill=%s has_creds=%s",
            self.login_url,
            autofill,
            self.has_credentials(),
        )
        self._login_watch = True
        self._session_saved = False
        self._submit_done = False
        self._hands_off = False
        self._form_retries = 0
        self._turnstile_waits = 0
        self._api_verify_pending = False
        self._api_poll_timer.stop()
        self._login_attempts = max(self._login_attempts, 1)
        self._autofill_pending = bool(autofill and self.has_credentials())
        # Tokens antigos quebram o login Clerk ("Invalid Refresh Token").
        self._purge_stale_auth(then_open_login=True)

    def _purge_stale_auth(self, *, then_open_login: bool = False) -> None:
        """Apaga cookies/localStorage/IndexedDB de auth inválidos antes de logar."""
        self._clearing_auth = True
        removed = clear_auth_cookies(self.profile, self.cookie_jar)
        try:
            self.profile.cookieStore().deleteAllCookies()
            self.cookie_jar.clear()
            log.warning("deleteAllCookies + jar limpo (auth removidos antes=%s)", removed)
        except Exception:
            log.exception("Falha deleteAllCookies")
        try:
            if self.storage_state_path.is_file():
                self.storage_state_path.unlink()
                log.warning("storage_state inválido apagado: %s", self.storage_state_path)
        except OSError:
            log.exception("Falha ao apagar storage_state")
        # Clerk guarda refresh token em IndexedDB/Local Storage do perfil.
        storage_root = self.profile_dir / "storage"
        for relative in (
            "Local Storage",
            "Session Storage",
            "IndexedDB",
            "Service Worker",
        ):
            target = storage_root / relative
            if target.exists():
                try:
                    shutil.rmtree(target, ignore_errors=True)
                    log.warning("apagado perfil WebEngine: %s", target)
                except Exception:
                    log.exception("Falha ao apagar %s", target)

        self._purge_done = False

        def after_clear(_result=None) -> None:
            if self._purge_done:
                return
            self._purge_done = True
            self._clearing_auth = False
            if then_open_login:
                if self._autofill_pending:
                    self.status_message.emit(
                        "Sessão antiga limpa — preenchendo login…"
                    )
                else:
                    self.status_message.emit(
                        "Sessão antiga limpa. Digite no site ou salve credenciais."
                    )
                self.view.setUrl(QUrl("about:blank"))
                QTimer.singleShot(
                    450, lambda: self.view.setUrl(QUrl(self.login_url))
                )

        url = self.view.url().toString().lower()
        if "treblo.com" in url:
            clear_expr = """
            (async () => {
              try { localStorage.clear(); } catch (_) {}
              try { sessionStorage.clear(); } catch (_) {}
              try {
                if (window.caches && caches.keys) {
                  const keys = await caches.keys();
                  await Promise.all(keys.map(k => caches.delete(k)));
                }
              } catch (_) {}
              try {
                if (indexedDB.databases) {
                  const dbs = await indexedDB.databases();
                  await Promise.all((dbs || []).map(db => db && db.name
                    ? new Promise(resolve => {
                        const req = indexedDB.deleteDatabase(db.name);
                        req.onsuccess = req.onerror = req.onblocked = () => resolve(true);
                      })
                    : Promise.resolve()));
                }
              } catch (_) {}
              return true;
            })()
            """
            self._run_js_promise(clear_expr, after_clear)
            QTimer.singleShot(1500, after_clear)
        else:
            after_clear()

    def open_create(self) -> None:
        self._autofill_pending = False
        self._hands_off = True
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
        # Não sobrescrever status de sessão já autenticada.
        if self._session_saved or self._hands_off:
            return
        if percent < 100:
            self.session_label.setText(f"Carregando… {percent}%")

    def _restore_local_storage(self, url: str) -> None:
        # Nunca restaura tokens no /login — refresh token velho quebra o Clerk.
        if "/login" in (url or "").lower():
            return
        if self._clearing_auth or self._autofill_pending:
            return
        items = local_storage_for_origin(self.storage_state_path, url)
        if not items:
            return
        script = f"""
        (() => {{
          const items = {json.dumps(items)};
          let applied = 0;
          for (const item of items) {{
            const name = String(item.name || '');
            if (!name) continue;
            try {{
              localStorage.setItem(name, String(item.value || ''));
              applied += 1;
            }} catch (_) {{}}
          }}
          return applied;
        }})()
        """
        self.page.runJavaScript(script)

    def _on_load_finished(self, ok: bool) -> None:
        url = self.view.url().toString()
        log.info("loadFinished ok=%s url=%s", ok, url)
        if not ok:
            self.session_label.setText("Falha ao carregar — use ↻")
            self.status_message.emit(f"Falha ao carregar: {url}")
            return
        self._apply_site_theme()
        low = url.lower()
        if "/login" in low:
            # Limpa storage residual na página de login (Clerk/IndexedDB).
            self.page.runJavaScript(
                """
                (async () => {
                  try { localStorage.clear(); } catch(_){}
                  try { sessionStorage.clear(); } catch(_){}
                  try {
                    if (indexedDB.databases) {
                      const dbs = await indexedDB.databases();
                      for (const db of (dbs || [])) {
                        if (db && db.name) indexedDB.deleteDatabase(db.name);
                      }
                    }
                  } catch(_){}
                  return 1;
                })()
                """
            )
            self._login_watch = True
            if self._autofill_pending and not self._submit_done and not self._hands_off:
                self.session_label.setText("Login — preenchendo credenciais…")
                # Espera o formulário + Turnstile montarem antes de preencher.
                QTimer.singleShot(2200, self._try_autofill_login)
            elif self.has_credentials():
                self.session_label.setText(
                    "Credenciais prontas — clique Login na barra se não preencher"
                )
            else:
                self.session_label.setText(
                    "Salve e-mail/senha em Conta Treblo ou digite no site"
                )
            return
        self._restore_local_storage(url)
        if "treblo.com" in low and self._submit_done:
            QTimer.singleShot(1200, self._verify_api_session)
        elif "treblo.com" in low and "/login" not in low and not self._autofill_pending:
            QTimer.singleShot(1800, self._verify_api_session)

    def _on_cookies_changed(self) -> None:
        if self._clearing_auth or self._session_saved or self._api_verify_pending:
            return
        # Só valida API depois de um submit/login — evita spam com cookies velhos.
        if self.cookie_jar.has_treblo_session() and self._login_watch and self._submit_done:
            QTimer.singleShot(800, self._verify_api_session)

    def _run_js_promise(self, expression: str, callback) -> None:
        """Executa Promise no WebEngine e devolve JSON parseado no callback."""
        self._request_seq = getattr(self, "_request_seq", 0) + 1
        token = f"trebloLogin{self._request_seq}"
        token_js = json.dumps(token)
        launch = f"""
        window.__trebloLoginResults = window.__trebloLoginResults || {{}};
        window.__trebloLoginResults[{token_js}] = {{pending: true}};
        Promise.resolve({expression}).then(value => {{
          window.__trebloLoginResults[{token_js}] = {{
            done: true, value: value
          }};
        }}).catch(error => {{
          window.__trebloLoginResults[{token_js}] = {{
            done: true,
            value: {{ok: false, status: 0, body: String(error && error.message || error)}}
          }};
        }});
        """
        self.page.runJavaScript(launch)

        def poll(remaining: int) -> None:
            read = f"""
            (() => {{
              const store = window.__trebloLoginResults || {{}};
              const result = store[{token_js}];
              if (!result || result.pending) return null;
              const serialized = JSON.stringify(result.value);
              delete store[{token_js}];
              return serialized;
            }})()
            """

            def received(raw) -> None:
                if isinstance(raw, str) and raw:
                    try:
                        callback(json.loads(raw))
                        return
                    except (TypeError, ValueError):
                        pass
                if remaining <= 0:
                    callback({"ok": False, "status": 0, "body": "timeout"})
                    return
                QTimer.singleShot(250, lambda: poll(remaining - 1))

            self.page.runJavaScript(read, received)

        QTimer.singleShot(250, lambda: poll(40))

    def _verify_api_session(self) -> None:
        """Confirma login real com a API (evita falso positivo de cookie velho)."""
        if self._api_verify_pending or self._clearing_auth:
            return
        if "/login" in self.view.url().toString().lower() and not self._submit_done:
            return
        self._api_verify_pending = True
        expression = """
        fetch('/api/v1/projects?limit=1', {credentials: 'include'})
          .then(async response => ({
            ok: response.ok,
            status: response.status,
            body: (await response.text()).slice(0, 120)
          }))
        """

        def applied(result) -> None:
            self._api_verify_pending = False
            ok = isinstance(result, dict) and bool(result.get("ok"))
            status = result.get("status") if isinstance(result, dict) else "?"
            log.info("verify_api_session ok=%s status=%s result=%r", ok, status, result)
            if ok:
                self._login_success(f"API OK ({status})")
                return
            if status in (401, 403):
                self.session_label.setText("Sessão não autenticada (API 401)")
                on_login = "/login" in self.view.url().toString().lower()
                if (
                    self.has_credentials()
                    and not self._autofill_pending
                    and not on_login
                    and self._login_attempts < 2
                ):
                    self.status_message.emit(
                        "Sessão inválida na API. Fazendo login com credenciais salvas…"
                    )
                    self._login_attempts += 1
                    QTimer.singleShot(400, lambda: self.open_login(autofill=True))
                elif on_login and self._submit_done:
                    self.status_message.emit(
                        "Login enviado, mas API ainda 401. "
                        "Se houver CAPTCHA, marque e clique Log in."
                    )
                return
            if self._login_watch and not self._session_saved and self._submit_done:
                QTimer.singleShot(2500, self._verify_api_session)

        self._run_js_promise(expression, applied)

    def _try_autofill_login(self) -> None:
        if not self._autofill_pending or self._submit_done or self._hands_off:
            return
        if "/login" not in self.view.url().toString().lower():
            self._autofill_pending = False
            return
        self.page.runJavaScript(_JS_PAGE_STATE, self._on_pre_autofill_state)

    def _on_pre_autofill_state(self, result) -> None:
        result = str(result or "")
        if not self._autofill_pending or self._submit_done:
            return
        if result == "logged-in":
            self._verify_api_session()
            return
        if result == "waiting-form":
            self._form_retries += 1
            if self._form_retries <= 16:
                QTimer.singleShot(700, self._try_autofill_login)
            else:
                self.status_message.emit(
                    "Formulário de login não apareceu. Use ↻ ou Login de novo."
                )
            return
        if result == "bad-credentials":
            self._autofill_pending = False
            self.status_message.emit(
                "E-mail/senha rejeitados. Confira em Conta Treblo."
            )
            return
        # ready / captcha-wait / captcha-error: preenche e espera Turnstile.
        self._fill_then_wait_turnstile()

    def _fill_then_wait_turnstile(self) -> None:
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
        self.page.runJavaScript(js, self._on_filled_wait_turnstile)

    def _on_filled_wait_turnstile(self, result) -> None:
        if str(result) != "filled":
            self._form_retries += 1
            if self._form_retries <= 16:
                QTimer.singleShot(700, self._try_autofill_login)
            return
        self.session_label.setText("Credenciais preenchidas — aguardando CAPTCHA…")
        self.status_message.emit(
            "Preenchi e-mail/senha. Aguardando Turnstile antes de enviar…"
        )
        self._turnstile_waits = 0
        # Nunca enviar imediatamente: Turnstile carrega depois do form.
        QTimer.singleShot(2800, self._check_turnstile_and_submit)

    def _check_turnstile_and_submit(self) -> None:
        if self._submit_done or not self._autofill_pending:
            return
        script = r"""
        (() => {
          const body = ((document.body && document.body.innerText) || '');
          if (/300030|captcha verification failed/i.test(body)) return 'captcha-error';
          if (/invalid (email|password)|incorrect password/i.test(body))
            return 'bad-credentials';
          const token =
            document.querySelector('input[name="cf-turnstile-response"]') ||
            document.querySelector('[name="cf-turnstile-response"]');
          const tokenVal = token && String(token.value || '');
          const frames = Array.from(document.querySelectorAll('iframe')).map(f =>
            ((f.src || '') + ' ' + (f.title || '')).toLowerCase()
          ).join(' ');
          const hasWidget = /turnstile|hcaptcha|recaptcha|captcha/i.test(frames)
            || !!document.querySelector(
              '[data-sitekey], .cf-turnstile, iframe[src*="turnstile"]'
            );
          if (tokenVal && tokenVal.length > 10) return 'token-ready';
          if (hasWidget) return 'captcha-wait';
          return 'no-captcha';
        })()
        """
        self.page.runJavaScript(script, self._on_turnstile_check)

    def _on_turnstile_check(self, result) -> None:
        result = str(result or "")
        if self._submit_done:
            return
        if result == "bad-credentials":
            self._autofill_pending = False
            self.status_message.emit("E-mail/senha rejeitados.")
            return
        if result == "captcha-error":
            self.session_label.setText("CAPTCHA falhou — marque e clique Log in")
            self.status_message.emit(
                "CAPTCHA falhou. Marque o desafio e clique Log in manualmente."
            )
            self._autofill_pending = False
            self._hands_off = True
            return
        if result == "token-ready":
            self._click_login_once()
            return
        if result == "no-captcha":
            # Só envia sem captcha depois de alguns ciclos (widget pode atrasar).
            self._turnstile_waits += 1
            if self._turnstile_waits >= 4:
                self._click_login_once()
            else:
                QTimer.singleShot(1000, self._check_turnstile_and_submit)
            return
        # captcha-wait: espera o invisible completar; se demorar, pede interação.
        self._turnstile_waits += 1
        if self._turnstile_waits <= 20:
            self.session_label.setText(
                f"Aguardando CAPTCHA… ({self._turnstile_waits})"
            )
            if self._turnstile_waits == 8:
                self.status_message.emit(
                    "CAPTCHA ativo — se aparecer uma caixa, marque. "
                    "Quando liberar, envio o Log in."
                )
            QTimer.singleShot(1000, self._check_turnstile_and_submit)
            return
        self._autofill_pending = False
        self._hands_off = True
        self.session_label.setText("Marque o CAPTCHA e clique Log in")
        self.status_message.emit(
            "Não consegui concluir o CAPTCHA sozinho. "
            "Marque e clique Log in; depois a sessão será salva."
        )
        self._api_poll_timer.start()

    def _click_login_once(self) -> None:
        if self._submit_done:
            return
        js = r"""
        (() => {
          const btn = Array.from(document.querySelectorAll('button')).find(b =>
            /^\s*log in\s*$/i.test((b.innerText || b.textContent || ''))
          ) || document.querySelector('button[type="submit"]');
          if (!btn) return 'no-button';
          btn.click();
          return 'submitted';
        })()
        """
        self.page.runJavaScript(js, self._on_submit_result)

    def _on_submit_result(self, result) -> None:
        result = str(result or "")
        if result == "no-button":
            self.status_message.emit(
                "Campos preenchidos. Clique em Log in manualmente."
            )
            self._hands_off = True
            self._autofill_pending = False
            self._api_poll_timer.start()
            return
        if result == "submitted":
            self._submit_done = True
            self._autofill_pending = False
            self.session_label.setText("Login enviado — confirmando sessão…")
            self.status_message.emit(
                "Login enviado. Aguardando autenticação real na API…"
            )
            log.warning("autofill submeteu login uma vez (após Turnstile)")
            self._api_poll_timer.start()
            QTimer.singleShot(1500, self._verify_api_session)

    def _login_success(self, reason: str) -> None:
        if self._session_saved and not self._login_watch:
            return
        log.warning("login_success reason=%s", reason)
        self._login_watch = False
        self._autofill_pending = False
        self._hands_off = True
        self._api_poll_timer.stop()
        self.session_label.setText("Logado — salvando sessão…")
        self.status_message.emit(f"Login OK ({reason}).")
        # Vai para Create e exporta sessão fresca.
        if "/create" not in self.view.url().toString().lower():
            self.view.setUrl(QUrl(self.create_url))
        self._save_timer.start(900)

    def _on_render_crash(self, status, code) -> None:
        # Não recarregar automaticamente: recarga reinicia Turnstile.
        log.error(
            "WebEngine renderProcessTerminated status=%s code=%s url=%s",
            status,
            code,
            self.view.url().toString(),
        )
        self.session_label.setText("Chromium parou — clique Login para reabrir")
        self.status_message.emit(
            f"Chromium parou (status={status}, code={code}); sem recarga automática."
        )
