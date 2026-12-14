from __future__ import annotations

import json
import os
import random
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from treblo_app.cdp_session import export_cdp_storage_state


ProgressCb = Callable[[str], None]

# Estilos do farm. "Arlindo Cruz" não está na lista oficial —
# no Treblo aceita digitando o texto e em seguida vírgula.
FARM_STYLE_TAGS = ["samba", "mpb", "Arlindo Cruz"]
FARM_FREEFORM_TAGS = {"arlindo cruz"}  # aceitar com vírgula, sem escolher no dropdown
FARM_CLICKS_PER_MINUTE = 3
FARM_INTERVAL_SECONDS = 60.0 / FARM_CLICKS_PER_MINUTE  # 20s
# Porta do Chrome externo (attach). NÃO usar a mesma do Qt WebEngine (9222).
DEFAULT_CDP_URL = "http://127.0.0.1:9333"
EMBEDDED_CDP_URL = "http://127.0.0.1:9222"


class TrebloAutomatorError(Exception):
    pass


def _cdp_port(cdp_url: str) -> int:
    try:
        # http://127.0.0.1:9222 -> 9222
        hostport = cdp_url.split("://", 1)[-1]
        port_s = hostport.rsplit(":", 1)[-1].split("/", 1)[0]
        return int(port_s)
    except Exception:
        return 9222


def _embedded_cdp_url() -> str:
    port = str(os.environ.get("QTWEBENGINE_REMOTE_DEBUGGING") or "9222").strip() or "9222"
    return f"http://127.0.0.1:{port}"


def _cdp_version(cdp_url: str, timeout_s: float = 0.6) -> dict:
    try:
        with urllib.request.urlopen(
            f"{cdp_url.rstrip('/')}/json/version", timeout=timeout_s
        ) as resp:
            if not (200 <= getattr(resp, "status", 200) < 300):
                return {}
            data = json.loads(resp.read().decode("utf-8", "ignore"))
            return data if isinstance(data, dict) else {}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError):
        return {}


def _cdp_ready(cdp_url: str, timeout_s: float = 0.6) -> bool:
    return bool(_cdp_version(cdp_url, timeout_s=timeout_s))


def _cdp_is_embedded_webengine(cdp_url: str) -> bool:
    """True se a URL CDP é a do Qt WebEngine embutido (Playwright AV ao conectar)."""
    try:
        return _cdp_port(cdp_url) == _cdp_port(_embedded_cdp_url())
    except Exception:
        return False


def _port_open(host: str, port: int, timeout_s: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _find_chrome_exe() -> Path | None:
    candidates = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def _default_chrome_user_data() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Google" / "Chrome" / "User Data"


def _chrome_running() -> bool:
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq chrome.exe", "/NH"],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "chrome.exe" in out.lower()
    except Exception:
        return False


def _kill_chrome() -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for image in ("chrome.exe", "GoogleCrashHandler.exe", "GoogleCrashHandler64.exe"):
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", image, "/T"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
                check=False,
            )
        except Exception:
            pass
    time.sleep(1.2)


def _launch_chrome_with_cdp(cdp_url: str, user_data_dir: Path | None = None) -> None:
    chrome = _find_chrome_exe()
    if chrome is None:
        raise TrebloAutomatorError(
            "Google Chrome não encontrado. Instale o Chrome ou ajuste o caminho."
        )
    port = _cdp_port(cdp_url)
    profile = user_data_dir or _default_chrome_user_data()
    profile.mkdir(parents=True, exist_ok=True)
    args = [
        str(chrome),
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
    ]
    # Sem CREATE_NO_WINDOW: Chrome precisa abrir a janela normal do usuário.
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _wait_cdp(cdp_url: str, timeout_s: float = 25.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if _cdp_ready(cdp_url):
            return True
        time.sleep(0.35)
    return False


class TrebloAutomator:
    """Browser automation against treblo.com using the user's subscription session."""

    def __init__(
        self,
        profile_dir: Path,
        create_url: str = "https://treblo.com/create",
        use_system_chrome: bool = True,
        headless: bool = False,
        cdp_url: str = DEFAULT_CDP_URL,
        attach_existing: bool = False,
        storage_state_path: Path | None = None,
    ) -> None:
        self.profile_dir = Path(profile_dir)
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.create_url = create_url
        self.use_system_chrome = use_system_chrome
        self.headless = headless
        self.cdp_url = (cdp_url or DEFAULT_CDP_URL).rstrip("/")
        self.attach_existing = attach_existing
        self.storage_state_path = Path(storage_state_path) if storage_state_path else None

        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._attached = False  # True = Chrome do usuário via CDP (não fechar)
        self._farm_stop = threading.Event()

    def set_storage_state_path(self, path: Path | str | None) -> None:
        new_path = Path(path) if path else None
        old = str(self.storage_state_path) if self.storage_state_path else ""
        new = str(new_path) if new_path else ""
        self.storage_state_path = new_path
        if old == new:
            return
        # Path mudou → reabre contexto na próxima automação com cookies novos.
        self._close_launch_browser()

    def reload_storage_state(self, path: Path | str | None = None) -> None:
        """Atualiza o arquivo de sessão e força reabrir o Chrome no próximo start."""
        if path is not None:
            self.storage_state_path = Path(path) if path else None
        self._close_launch_browser()

    def _close_launch_browser(self) -> None:
        """Fecha browser/contexto lançados, mantendo o driver Playwright vivo."""
        if self._attached:
            self._context = None
            self._browser = None
            self._attached = False
            return
        if self._context is not None:
            try:
                self._context.close()
            except Exception:
                pass
            self._context = None
        if self._browser is not None:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None

    def reset_browser(self) -> None:
        """Encerra browser + driver. Próximo start() sobe Playwright limpo."""
        self.request_farm_stop()
        self._close_launch_browser()
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception:
                pass
            self._pw = None

    def start(self, progress: ProgressCb | None = None) -> None:
        if self._context is not None:
            return
        log = progress or (lambda _m: None)
        # Nunca chamar sync_playwright().start() duas vezes sem stop() —
        # isso causa access violation em greenlets no Windows.
        if self._pw is None:
            self._pw = sync_playwright().start()

        if self.attach_existing:
            embedded = _embedded_cdp_url()
            # Preferir exportar do WebEngine embutido; Chrome externo fica em outra porta.
            if _cdp_ready(embedded) and self.storage_state_path is not None:
                log("Copiando sessão autenticada do Browser embutido…")
                export_cdp_storage_state(embedded, self.storage_state_path)
                log("Sessão embutida copiada para o Chrome de automação.")
            elif _cdp_is_embedded_webengine(self.cdp_url):
                raise TrebloAutomatorError(
                    "CDP configurado na porta do navegador embutido. "
                    "Use outra porta para o Chrome externo (ex.: 9333) "
                    "ou desmarque “Anexar via CDP”."
                )
            else:
                self._attach_to_chrome(log)
                return

        state = self.storage_state_path
        if state is not None and state.is_file():
            log("Abrindo Chrome com sessão do navegador embutido...")
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ]
            launch_kwargs: dict = {
                "headless": self.headless,
                "args": launch_args,
                "ignore_default_args": ["--enable-automation"],
            }
            if self.use_system_chrome:
                launch_kwargs["channel"] = "chrome"
            self._browser = self._pw.chromium.launch(**launch_kwargs)
            self._context = self._browser.new_context(
                storage_state=str(state),
                viewport={"width": 1360, "height": 900},
                locale="pt-BR",
                timezone_id="America/Sao_Paulo",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            self._attached = False
            log("Sessão embutida aplicada.")
            return

        log("Abrindo navegador com perfil salvo...")
        launch_kwargs = {
            "user_data_dir": str(self.profile_dir),
            "headless": self.headless,
            "viewport": {"width": 1360, "height": 900},
            "locale": "pt-BR",
            "timezone_id": "America/Sao_Paulo",
            "ignore_default_args": ["--enable-automation"],
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        }
        if self.use_system_chrome:
            launch_kwargs["channel"] = "chrome"
        self._context = self._pw.chromium.launch_persistent_context(**launch_kwargs)
        self._attached = False
        log("Navegador pronto.")

    def _attach_to_chrome(self, log: ProgressCb) -> None:
        assert self._pw is not None
        # 1) Já tem Chrome com debug aberto → conecta
        if _cdp_ready(self.cdp_url):
            log(f"Conectando no Chrome já aberto ({self.cdp_url})...")
            self._connect_cdp()
            log("Conectado ao Chrome.")
            return

        # 2) Chrome aberto sem debug: reinicia o MESMO perfil com porta de debug
        if _chrome_running():
            log(
                "Chrome aberto sem porta de automação. "
                "Reiniciando seu Chrome (mesmo perfil/login) com debug..."
            )
            _kill_chrome()
            _launch_chrome_with_cdp(self.cdp_url, _default_chrome_user_data())
            if not _wait_cdp(self.cdp_url, timeout_s=30.0):
                raise TrebloAutomatorError(
                    "Não consegui habilitar o debug no Chrome. "
                    "Feche o Chrome manualmente e clique de novo em Login."
                )
            self._connect_cdp()
            log("Conectado ao seu Chrome.")
            return

        # 3) Nada aberto → sobe o Chrome do usuário com debug
        log("Abrindo seu Chrome (perfil padrão) para automação...")
        _launch_chrome_with_cdp(self.cdp_url, _default_chrome_user_data())
        if not _wait_cdp(self.cdp_url, timeout_s=30.0):
            raise TrebloAutomatorError(
                f"Chrome não liberou a porta de debug ({self.cdp_url})."
            )
        self._connect_cdp()
        log("Chrome pronto.")

    def _connect_cdp(self) -> None:
        assert self._pw is not None
        if _cdp_is_embedded_webengine(self.cdp_url):
            raise TrebloAutomatorError(
                "A porta CDP aponta para o navegador embutido (Qt WebEngine). "
                "Conectar o Playwright nele derruba o app. "
                "Desmarque “Anexar via CDP” ou use a porta 9333 no Chrome externo."
            )
        browser = self._pw.chromium.connect_over_cdp(self.cdp_url)
        self._browser = browser
        if browser.contexts:
            self._context = browser.contexts[0]
        else:
            self._context = browser.new_context()
        self._attached = True

    def _page(self) -> Page:
        assert self._context is not None
        # Prefere aba já no Treblo; senão a primeira; senão cria.
        for p in self._context.pages:
            try:
                if "treblo.com" in (p.url or "").lower():
                    return p
            except Exception:
                continue
        if self._context.pages:
            return self._context.pages[0]
        return self._context.new_page()

    def stop(self) -> None:
        self.request_farm_stop()
        # Em modo attach: só desconecta o Playwright — NÃO fecha o Chrome do usuário.
        if self._attached:
            self._context = None
            self._browser = None
            if self._pw is not None:
                try:
                    self._pw.stop()
                except Exception:
                    pass
                self._pw = None
            self._attached = False
            return

        if self._context is not None:
            try:
                self._context.close()
            except Exception:
                pass
            self._context = None
        if self._browser is not None:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception:
                pass
            self._pw = None

    def request_farm_stop(self) -> None:
        self._farm_stop.set()

    def open_for_login(
        self,
        progress: ProgressCb | None = None,
        email: str = "",
        password: str = "",
        login_url: str = "https://treblo.com/login",
    ) -> str:
        """Abre o Chrome do usuário e espera login MANUAL.

        O Treblo (Clerk) usa CAPTCHA invisível — preencher/clicar via automação
        gera erro 300030 mesmo sem checkbox na tela. Por isso o app não digita
        senha nem clica em Log in.
        """
        del email, password  # mantidos na assinatura por compatibilidade da UI
        log = progress or (lambda _m: None)
        self.start(progress=log)
        assert self._context is not None
        page = self._page()

        log("Verificando se já existe sessão no Treblo...")
        page.goto(self.create_url, wait_until="domcontentloaded", timeout=90_000)
        page.wait_for_timeout(1000)
        self._dismiss_popups(page)
        if self._is_logged_in(page):
            return "Sessão já autenticada no Treblo — pode usar Create/Farm."

        log(f"Abrindo {login_url} para login manual...")
        page.goto(login_url, wait_until="domcontentloaded", timeout=90_000)
        page.wait_for_timeout(800)
        self._dismiss_popups(page)

        log(
            "CAPTCHA invisível do Treblo bloqueia login automático (erro 300030). "
            "No Chrome: use “Log in with Google” (recomendado) ou digite e-mail/senha "
            "e clique em Log in VOCÊ MESMO. Aguardando até 5 minutos..."
        )
        ok = self._wait_until_logged_in(page, timeout_s=300.0, progress=log)
        if not ok:
            raise TrebloAutomatorError(
                "Tempo esgotado sem login. No Chrome, entre com Google (ou e-mail) "
                "manualmente e clique de novo em “Abrir Treblo / Login”."
            )

        page.goto(self.create_url, wait_until="domcontentloaded", timeout=90_000)
        page.wait_for_timeout(800)
        self._dismiss_popups(page)
        if not self._is_logged_in(page):
            raise TrebloAutomatorError(
                "Login não confirmado no Create. Conclua o login no Chrome e tente de novo."
            )
        return "Login detectado. Sessão pronta para automação."

    def _wait_until_logged_in(
        self,
        page: Page,
        timeout_s: float = 300.0,
        progress: ProgressCb | None = None,
    ) -> bool:
        log = progress or (lambda _m: None)
        deadline = time.time() + timeout_s
        last_hint = 0.0
        while time.time() < deadline:
            if self._farm_stop.is_set():
                return False
            page.wait_for_timeout(1000)
            try:
                url = (page.url or "").lower()
            except Exception:
                continue
            if "/login" not in url and self._is_logged_in(page):
                log("Login detectado.")
                return True
            if self._is_logged_in(page):
                log("Sessão autenticada detectada.")
                return True
            # Dica se o erro 300030 aparecer (usuário tentou email/senha)
            now = time.time()
            if now - last_hint > 20:
                last_hint = now
                body = ""
                try:
                    body = page.inner_text("body")
                except Exception:
                    pass
                if re.search(r"300030|captcha verification failed", body, re.I):
                    log(
                        "Erro 300030 = CAPTCHA invisível falhou no e-mail/senha. "
                        "Prefira “Log in with Google” nesta janela."
                    )
                else:
                    remaining = int(max(0, deadline - now))
                    log(f"Aguardando seu login no Chrome... ({remaining}s)")
        return False

    def create_song_with_tags_and_lyrics(
        self,
        tags: list[str],
        lyrics: str,
        prompt: str = "",
        progress: ProgressCb | None = None,
    ) -> dict:
        log = progress or (lambda _m: None)
        clean_tags = [t.strip() for t in tags if t and t.strip()]
        lyrics = (lyrics or "").strip()

        if len(clean_tags) < 3:
            raise TrebloAutomatorError(
                "O Treblo pede pelo menos 3 style tags. Adicione mais tags."
            )
        if not lyrics:
            raise TrebloAutomatorError("Informe as lyrics da música.")

        self.start(progress=log)
        assert self._context is not None
        page = self._page()

        log("Abrindo a página Create do Treblo...")
        page.goto(self.create_url, wait_until="domcontentloaded", timeout=90_000)
        page.wait_for_timeout(1200)
        self._dismiss_popups(page)

        if not self._is_logged_in(page):
            raise TrebloAutomatorError(
                "Você não está logado no Treblo neste navegador. "
                "Abra a aba Browser, faça login (CAPTCHA se aparecer), "
                "clique em “Usar esta sessão” e rode de novo."
            )

        log("Abrindo Custom Style / controles avançados...")
        try:
            self._prepare_style_prompt_mode(page, log)
        except TrebloAutomatorError:
            self._enable_all_controls(page)

        if prompt.strip():
            log("Preenchendo descrição/prompt...")
            self._fill_prompt(page, prompt.strip())

        log(f"Adicionando {len(clean_tags)} style tags...")
        self._clear_style_tags(page)
        for tag in clean_tags:
            self._add_style_tag(page, tag, log)

        log("Preenchendo lyrics...")
        self._fill_lyrics(page, lyrics)

        log("Clicando em Generate...")
        self._click_generate(page)
        page.wait_for_timeout(2500)

        log("Geração disparada no Treblo.")
        return {
            "ok": True,
            "tags": clean_tags,
            "lyrics_chars": len(lyrics),
            "url": page.url,
        }

    def run_samba_hash_farm(
        self,
        progress: ProgressCb | None = None,
        tags: list[str] | None = None,
        prompt_character: str = "#",
        repeat_min: int = 1,
        repeat_max: int = 10,
        interval_seconds: float = 20.0,
        project_name: str = "",
    ) -> dict:
        """
        Loop contínuo:
        - Projeto: nome informado ou yyyymmdd
        - Custom Style: palavras informadas pelo usuário
        - Prompt: caractere/texto repetido aleatoriamente entre mínimo e máximo
        - Primeira criação imediata; próximas no intervalo configurado
        """
        log = progress or (lambda _m: None)
        self._farm_stop.clear()

        style_tags = [t.strip() for t in (tags or FARM_STYLE_TAGS) if t and t.strip()]
        if not style_tags:
            raise TrebloAutomatorError("Informe pelo menos um Custom Style para o farm.")
        prompt_character = str(prompt_character or "")
        if not prompt_character:
            raise TrebloAutomatorError("Informe o caractere/texto do prompt.")
        repeat_min = max(1, int(repeat_min))
        repeat_max = max(1, int(repeat_max))
        if repeat_min > repeat_max:
            raise TrebloAutomatorError("Repetição mínima não pode superar a máxima.")

        started_at = datetime.now()
        project_name = project_name.strip() or started_at.strftime("%Y%m%d")
        interval = max(0.1, float(interval_seconds))

        self.start(progress=log)
        assert self._context is not None
        page = self._page()

        log(f"Projeto do dia: {project_name}")
        log("Abrindo Create...")
        page.goto(self.create_url, wait_until="domcontentloaded", timeout=90_000)
        page.wait_for_timeout(1200)
        self._dismiss_popups(page)

        if not self._is_logged_in(page):
            raise TrebloAutomatorError(
                "Sessão inválida. Abra Browser / Login e entre no Treblo antes do Start."
            )

        log(f"Garantindo projeto '{project_name}'...")
        project_ok = self._ensure_dated_project(page, project_name, log)
        if not project_ok:
            log(
                "Aviso: não encontrei UI clara de projeto. "
                "Vou gerar mesmo assim — renomeie/selecione o projeto manualmente se preciso."
            )

        log("Preparando modo Style + Prompt (sem lyrics custom)...")
        self._prepare_style_prompt_mode(page, log)

        log(f"Aplicando estilos: {', '.join(style_tags)}")
        self._clear_style_tags(page)
        applied_tags: list[str] = []
        for tag in style_tags:
            try:
                self._add_style_tag(page, tag, log)
                applied_tags.append(tag)
            except TrebloAutomatorError as exc:
                log(f"  ! falha na tag '{tag}': {exc}")

        if not applied_tags:
            raise TrebloAutomatorError(
                "Não consegui aplicar nenhuma palavra no Custom Style."
            )

        created = 0
        prompts_used: list[str] = []
        log(
            f"Farm iniciado — primeira criação imediata; próximas a cada "
            f"{interval:g}s. Clique em Parar para encerrar."
        )

        consecutive_failures = 0
        while not self._farm_stop.is_set():
            cycle_started = time.time()
            repetitions = random.randint(repeat_min, repeat_max)
            full_prompt = prompt_character * repetitions

            log(
                f"[{created + 1}] Prompt: {prompt_character!r} × "
                f"{repetitions} = {full_prompt!r}"
            )
            try:
                # Garante que o campo de prompt existe antes de preencher
                if self._prompt_input(page) is None:
                    log("  Prompt sumiu — reabrindo Custom Style / editor...")
                    self._dismiss_popups(page)
                    self._prepare_style_prompt_mode(page, log)
                    page.wait_for_timeout(500)

                self._fill_prompt(page, full_prompt)
                # Reaplica tags se a UI limpar ao trocar prompt
                if self._count_selected_style_chips(page) < len(applied_tags):
                    log("  Reaplicando tags (UI limpou estilos)...")
                    self._clear_style_tags(page)
                    for tag in applied_tags:
                        self._add_style_tag(page, tag, log)

                self._click_generate(page)
                created += 1
                consecutive_failures = 0
                prompts_used.append(full_prompt)
                log(f"  ✓ Generate #{created} no projeto {project_name}")
            except Exception as exc:
                consecutive_failures += 1
                log(f"  ✗ Erro no ciclo: {exc}")
                if self._farm_stop.is_set():
                    break
                page.wait_for_timeout(1500)
                try:
                    self._dismiss_popups(page)
                    # Após falhas seguidas, recarrega o editor
                    if consecutive_failures >= 3:
                        log("  Recuperando: recarregando página do editor...")
                        page.goto(self.create_url, wait_until="domcontentloaded", timeout=90_000)
                        page.wait_for_timeout(1500)
                        consecutive_failures = 0
                    self._prepare_style_prompt_mode(page, log)
                    if self._count_selected_style_chips(page) < len(applied_tags):
                        self._clear_style_tags(page)
                        for tag in applied_tags:
                            self._add_style_tag(page, tag, log)
                except Exception as recover_exc:
                    log(f"  ! Falha na recuperação: {recover_exc}")

            # Espera o restante do intervalo (3/min), checando stop a cada 0.5s
            elapsed = time.time() - cycle_started
            remaining = max(0.0, interval - elapsed)
            self._wait_or_stop(remaining)

        log(f"Farm parado. Total gerado nesta sessão: {created}. Projeto: {project_name}")
        # Fecha Chrome/contexto ainda no greenlet do farm — evita AV ao idle do Qt.
        try:
            self._close_launch_browser()
        except Exception as close_exc:
            log(f"Aviso ao fechar browser pós-farm: {close_exc}")
        return {
            "ok": True,
            "project": project_name,
            "created": created,
            "tags": applied_tags,
            "prompts": prompts_used[-20:],
            "prompt_character": prompt_character,
            "repeat_min": repeat_min,
            "repeat_max": repeat_max,
            "interval_seconds": interval,
            "started_at": started_at.isoformat(),
            "stopped_at": datetime.now().isoformat(),
        }

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _wait_or_stop(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            if self._farm_stop.is_set():
                return
            time.sleep(0.4)

    def _is_logged_in(self, page: Page) -> bool:
        login_links = page.get_by_role("link", name=re.compile(r"^Log in$", re.I))
        try:
            if login_links.count() > 0 and login_links.first.is_visible():
                body = page.inner_text("body")
                if "Log in to pick up your projects" in body:
                    return False
                if "Once you’re logged in" in body or "Once you're logged in" in body:
                    return False
        except Exception:
            pass

        for selector in (
            'button:has-text("Generate")',
            'button[aria-label="Generate"]',
        ):
            try:
                if page.locator(selector).first.is_visible(timeout=1000):
                    header_login = page.locator('a:has-text("Log in")')
                    if header_login.count() == 0:
                        return True
            except Exception:
                continue

        try:
            has_auth = page.evaluate(
                """() => {
                    const keys = Object.keys(localStorage || {});
                    const blob = keys.join('|').toLowerCase();
                    if (/auth|token|session|user|supabase|clerk/.test(blob)) return true;
                    return document.cookie.toLowerCase().includes('session')
                        || document.cookie.toLowerCase().includes('token');
                }"""
            )
            if has_auth:
                return True
        except Exception:
            pass

        try:
            return page.get_by_role("link", name=re.compile(r"^Log in$", re.I)).count() == 0
        except Exception:
            return False

    def _dismiss_popups(self, page: Page) -> None:
        for name in ("Dismiss", "Close", "Got it", "Not now", "No thanks"):
            try:
                btn = page.get_by_role("button", name=name)
                if btn.count() and btn.first.is_visible():
                    btn.first.click(timeout=1500)
                    page.wait_for_timeout(300)
            except Exception:
                continue

        # Google Translate overlay breaka placeholders em inglês — fecha se estiver aberto
        try:
            page.evaluate(
                """() => {
                    const ban = document.getElementById('goog-gt-tt')
                        || document.querySelector('.goog-te-banner-frame')
                        || document.querySelector('iframe.skiptranslate');
                    const closeBtns = [...document.querySelectorAll(
                        '.goog-te-banner-frame, #goog-gt-tt, .VIpgJd-ZVi9od-ORHb *'
                    )];
                    for (const el of document.querySelectorAll('[aria-label*="Close" i], [aria-label*="Fechar" i], .goog-close-link')) {
                        const t = ((el.getAttribute('aria-label') || '') + ' ' + (el.innerText || '')).toLowerCase();
                        if (t.includes('close') || t.includes('fechar') || t.includes('×')) {
                            try { el.click(); } catch (e) {}
                        }
                    }
                    // Preferir versão original da página
                    const restore = document.querySelector('#\\:1\\.restore, .VIpgJd-ZVi9od-xl07Ob-lTBxed');
                    if (restore) { try { restore.click(); } catch (e) {} }
                    void ban;
                }"""
            )
        except Exception:
            pass

    def _enable_all_controls(self, page: Page) -> None:
        # New editor path
        if self._open_custom_style(page, lambda _m: None):
            lyrics_btn = page.get_by_role("button", name=re.compile(r"Custom Lyrics", re.I))
            if lyrics_btn.count():
                try:
                    lyrics_btn.first.click(timeout=2000)
                    page.wait_for_timeout(400)
                except Exception:
                    pass
            return

        style_box = page.get_by_placeholder("Search for styles")
        lyrics_box = page.get_by_placeholder(re.compile(r"Write your lyrics", re.I))
        if style_box.count() and lyrics_box.count():
            try:
                if style_box.first.is_visible() and lyrics_box.first.is_visible():
                    return
            except Exception:
                pass

        more = page.get_by_role("button", name=re.compile(r"More options", re.I))
        if more.count() == 0:
            raise TrebloAutomatorError(
                "Não encontrei Custom Style nem More options no Treblo."
            )
        more.first.click()
        page.wait_for_timeout(500)

        enable = page.get_by_role("menuitem", name=re.compile(r"Enable all controls", re.I))
        if enable.count():
            enable.first.click()
            page.wait_for_timeout(800)
        else:
            for label in ("Style", "Lyrics", "Custom style", "Custom lyrics"):
                try:
                    item = page.get_by_text(label, exact=False)
                    if item.count():
                        item.first.click(timeout=1000)
                except Exception:
                    continue
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)

        if self._style_search_input(page) is None:
            raise TrebloAutomatorError("Campo de estilos não apareceu após ativar controles.")

    def _prepare_style_prompt_mode(self, page: Page, log: ProgressCb) -> None:
        """Open Custom Style on the new editor UI (treblo.com/editor/...)."""
        page.wait_for_timeout(800)
        self._dismiss_popups(page)

        # New editor: click the "Custom Style" pill to reveal the style search box.
        if self._open_custom_style(page, log):
            return

        # Legacy /create fallback (More options → Enable all controls)
        more = page.get_by_role("button", name=re.compile(r"More options", re.I))
        if more.count():
            more.first.click()
            page.wait_for_timeout(400)
            enable = page.get_by_role("menuitem", name=re.compile(r"Enable all controls", re.I))
            if enable.count():
                enable.first.click()
                page.wait_for_timeout(700)
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass

        remove_lyrics = page.get_by_role("button", name=re.compile(r"Remove custom lyrics", re.I))
        if remove_lyrics.count():
            try:
                remove_lyrics.first.click(timeout=1500)
                page.wait_for_timeout(400)
                log("  Lyrics custom removidas (modo prompt).")
            except Exception:
                pass

        style_input = self._style_search_input(page)
        if style_input is None:
            raise TrebloAutomatorError(
                "Não encontrei o campo de estilos. "
                "No editor novo, clique manualmente em 'Custom Style' uma vez e tente de novo."
            )

    def _open_custom_style(self, page: Page, log: ProgressCb) -> bool:
        """Click Custom Style on the editor and wait for the styles search input."""
        # Already open?
        if self._style_search_input(page) is not None:
            log("  Painel Custom Style já aberto.")
            return True

        candidates = [
            page.get_by_role("button", name=re.compile(r"Custom Style", re.I)),
            page.locator('button:has-text("Custom Style")'),
            page.locator('[aria-label*="Custom Style" i]'),
            page.locator('button:has-text("Style")').filter(has_text=re.compile(r"Custom|Style", re.I)),
        ]
        clicked = False
        for loc in candidates:
            try:
                if loc.count() and loc.first.is_visible():
                    loc.first.click(timeout=2500)
                    clicked = True
                    log("  Clicou em Custom Style.")
                    page.wait_for_timeout(700)
                    break
            except Exception:
                continue

        if not clicked:
            # JS fallback: find button whose text includes Custom Style
            try:
                clicked = page.evaluate(
                    """() => {
                        const buttons = [...document.querySelectorAll('button, [role="button"]')];
                        const btn = buttons.find(b => /custom\\s*style/i.test((b.innerText || '') + ' ' + (b.getAttribute('aria-label') || '')));
                        if (!btn) return false;
                        btn.click();
                        return true;
                    }"""
                )
                if clicked:
                    log("  Clicou em Custom Style (DOM).")
                    page.wait_for_timeout(700)
            except Exception:
                clicked = False

        if not clicked:
            return False

        # Wait for style search to appear
        deadline = time.time() + 10
        while time.time() < deadline:
            if self._style_search_input(page) is not None:
                return True
            page.wait_for_timeout(300)
        return self._style_search_input(page) is not None

    def _style_search_input(self, page: Page):
        selectors = [
            'input[placeholder="Search for styles"]',
            'input[placeholder*="Search for styles" i]',
            'input[placeholder*="styles" i]',
            'input[aria-label*="Search for styles" i]',
            'input[aria-label*="style" i]',
        ]
        for sel in selectors:
            loc = page.locator(sel)
            try:
                if loc.count() and loc.first.is_visible():
                    return loc.first
            except Exception:
                continue
        # Also try role textbox
        for name in (r"Search for styles", r"styles", r"Style"):
            loc = page.get_by_role("textbox", name=re.compile(name, re.I))
            try:
                if loc.count() and loc.first.is_visible():
                    ph = (loc.first.get_attribute("placeholder") or "").lower()
                    aria = (loc.first.get_attribute("aria-label") or "").lower()
                    if "lyric" in ph or "lyric" in aria:
                        continue
                    if "style" in ph or "style" in aria or "search" in ph:
                        return loc.first
            except Exception:
                continue
        return None

    def _mark_prompt_element_js(self) -> str:
        """JS that finds the editor prompt box and tags it with data-stribo-prompt."""
        return r"""() => {
            const EXCLUDE = /search for styles|styles to avoid|avoid strength|write your lyrics|project name|rename|email|password|busca|evitar/i;
            const PREFER = /lyrics about|sobre (o que|as letras)|song description|breakup song|country song|describe|what's next|o que vem|prompt|relieved|wifi|descreva/i;
            const LABEL = /what's next|o que vem a seguir|song description|descri/i;

            document.querySelectorAll('[data-stribo-prompt]').forEach(el => el.removeAttribute('data-stribo-prompt'));

            const meta = (el) => {
                const attrs = [
                    el.getAttribute('placeholder') || '',
                    el.getAttribute('aria-label') || '',
                    el.getAttribute('data-placeholder') || '',
                    el.getAttribute('name') || '',
                    el.getAttribute('id') || '',
                ].join(' ');
                // TipTap / sibling fake placeholders
                const parentText = (el.parentElement && (el.parentElement.getAttribute('data-placeholder') || '')) || '';
                const prev = el.previousElementSibling;
                const prevText = prev ? ((prev.getAttribute('data-placeholder') || '') + ' ' + (prev.innerText || '')).slice(0, 120) : '';
                const next = el.nextElementSibling;
                const nextText = next ? ((next.getAttribute('data-placeholder') || '') + ' ' + (next.innerText || '')).slice(0, 80) : '';
                // Empty <p data-placeholder> inside contenteditable
                const innerPh = [...el.querySelectorAll('[data-placeholder]')]
                    .map(n => n.getAttribute('data-placeholder') || '')
                    .join(' ');
                // Nearby section heading
                let heading = '';
                let node = el.parentElement;
                for (let i = 0; i < 5 && node; i++, node = node.parentElement) {
                    const h = node.querySelector('h1,h2,h3,[class*="title"],[class*="heading"]');
                    if (h) { heading = (h.innerText || '').slice(0, 80); break; }
                    const own = (node.innerText || '').split('\n')[0];
                    if (LABEL.test(own || '')) { heading = own.slice(0, 80); break; }
                }
                return (attrs + ' ' + parentText + ' ' + prevText + ' ' + nextText + ' ' + innerPh + ' ' + heading).toLowerCase();
            };

            const isVisible = (el) => {
                const r = el.getBoundingClientRect();
                if (r.width < 80 || r.height < 18) return false;
                if (r.bottom < 0 || r.top > (window.innerHeight || 900)) return false;
                const st = window.getComputedStyle(el);
                if (st.visibility === 'hidden' || st.display === 'none' || Number(st.opacity) === 0) return false;
                return true;
            };

            const nodes = [...document.querySelectorAll(
                'textarea, input:not([type]), input[type="text"], input[type="search"], [contenteditable="true"], [role="textbox"]'
            )];

            const scored = [];
            for (const el of nodes) {
                if (!isVisible(el)) continue;
                const info = meta(el);
                if (EXCLUDE.test(info)) continue;
                // Skip tiny search boxes in the style cloud
                const r = el.getBoundingClientRect();
                if (r.height < 28 && /search|busca/.test(info)) continue;

                let score = r.width * Math.min(r.height, 160);
                if (PREFER.test(info)) score += 50000;
                if (LABEL.test(info)) score += 20000;
                if ((el.tagName || '').toLowerCase() === 'textarea') score += 5000;
                if (el.getAttribute('contenteditable') === 'true') score += 3000;
                // Prefer center/left editor column over library sidebar
                if (r.left > 70 && r.left < 700) score += 2000;
                scored.push({ el, score, info });
            }
            scored.sort((a, b) => b.score - a.score);
            const best = scored[0] && scored[0].el;
            if (!best) return false;
            best.setAttribute('data-stribo-prompt', '1');
            try { best.scrollIntoView({ block: 'center', inline: 'nearest' }); } catch (e) {}
            return true;
        }"""

    def _prompt_input(self, page: Page):
        """Campo do prompt/# — 'What are the lyrics about?' ou song description."""
        # Marca o melhor candidato via DOM (funciona com TipTap / translate / fake placeholder)
        try:
            if page.evaluate(self._mark_prompt_element_js()):
                marked = page.locator('[data-stribo-prompt="1"]')
                if marked.count():
                    return marked.first
        except Exception:
            pass

        preferred = [
            page.get_by_placeholder(re.compile(r"What are the lyrics about|lyrics about|Sobre o que|letras", re.I)),
            page.get_by_role("textbox", name=re.compile(r"What are the lyrics about|Song description|letras", re.I)),
            page.locator('[data-placeholder*="lyrics about" i], [data-placeholder*="letras" i]'),
            page.locator('textarea[placeholder*="lyrics about" i], textarea[placeholder*="letras" i]'),
            page.locator('input[placeholder*="lyrics about" i]'),
            page.locator('[contenteditable="true"]'),
        ]
        for loc in preferred:
            try:
                if loc.count() and loc.first.is_visible():
                    # Evita search-for-styles / lyrics editor
                    try:
                        ph = (
                            (loc.first.get_attribute("placeholder") or "")
                            + " "
                            + (loc.first.get_attribute("aria-label") or "")
                            + " "
                            + (loc.first.get_attribute("data-placeholder") or "")
                        ).lower()
                    except Exception:
                        ph = ""
                    if "search for styles" in ph or "styles to avoid" in ph:
                        continue
                    if "write your lyrics" in ph:
                        continue
                    return loc.first
            except Exception:
                continue

        candidates = [
            page.get_by_role("textbox", name=re.compile(r"Song description", re.I)),
            page.get_by_placeholder(re.compile(r"breakup song|Country song|Describe|WiFi|prompt|relieved|descreva", re.I)),
            page.locator('textarea[placeholder*="song" i]'),
        ]
        for loc in candidates:
            try:
                if loc.count() and loc.first.is_visible():
                    return loc.first
            except Exception:
                continue
        return None

    def _ensure_dated_project(self, page: Page, project_name: str, log: ProgressCb) -> bool:
        """Create/select/rename project to yyyymmdd on the editor page."""
        # Projeto já existe na grade: selecione-o (não basta encontrar o texto,
        # pois o editor pode estar em outro projeto).
        try:
            matches = page.get_by_text(project_name, exact=True)
            for index in range(matches.count()):
                item = matches.nth(index)
                if not item.is_visible():
                    continue
                old_url = page.url
                item.click(timeout=3000)
                page.wait_for_timeout(1000)
                log(f"  Projeto existente selecionado: {project_name}")
                if page.url != old_url:
                    log(f"  URL do projeto: {page.url}")
                return True
        except Exception:
            pass

        # Pencil / rename next to project title
        for sel in (
            'button[aria-label*="Rename" i]',
            'button[aria-label*="Edit" i]',
            'button[aria-label*="project" i]',
        ):
            btn = page.locator(sel)
            try:
                if btn.count() and btn.first.is_visible():
                    btn.first.click(timeout=1500)
                    page.wait_for_timeout(400)
                    if self._type_into_project_name_dialog(page, project_name):
                        log(f"  Projeto renomeado: {project_name}")
                        return True
            except Exception:
                continue

        # Click the visible project title text then edit
        try:
            title = page.locator("h1, h2, header").filter(has_text=re.compile(r".+", re.I)).first
            # Look for pencil near top-right project name
            pencil = page.locator('svg').locator("xpath=ancestor::button[1]")
        except Exception:
            pass

        for pattern in (
            r"^New project$",
            r"^Create project$",
            r"^New Project$",
            r"New$",
        ):
            btn = page.get_by_role("button", name=re.compile(pattern))
            if btn.count() == 0:
                btn = page.get_by_role("link", name=re.compile(pattern))
            if btn.count():
                try:
                    btn.first.click(timeout=2000)
                    page.wait_for_timeout(600)
                    if self._type_into_project_name_dialog(page, project_name):
                        log(f"  Projeto criado/selecionado: {project_name}")
                        return True
                except Exception:
                    continue

        # Library "+" to create new project/folder
        try:
            plus = page.locator('button[aria-label*="Add" i], button[aria-label*="New" i], button[aria-label*="Create" i]')
            # Also the + next to Your Library
            lib_plus = page.locator('text=Your Library').locator("xpath=ancestor::*[1]").locator("button").first
            for candidate in (lib_plus, plus.first if plus.count() else None):
                if candidate is None:
                    continue
                try:
                    if candidate.is_visible():
                        candidate.click(timeout=1500)
                        page.wait_for_timeout(500)
                        if self._type_into_project_name_dialog(page, project_name):
                            log(f"  Projeto criado via Library +: {project_name}")
                            return True
                except Exception:
                    continue
        except Exception:
            pass

        # Direct fill of any open text input after clicking project name
        for selector in (
            'input[aria-label*="project" i]',
            'input[placeholder*="project" i]',
            'input[name*="project" i]',
            '[contenteditable="true"]',
        ):
            loc = page.locator(selector)
            try:
                if loc.count() and loc.first.is_visible():
                    loc.first.click()
                    loc.first.fill(project_name)
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(500)
                    log(f"  Título do projeto definido: {project_name}")
                    return True
            except Exception:
                continue

        # JS: find editable project title
        try:
            renamed = page.evaluate(
                """(name) => {
                    const exact = [...document.querySelectorAll('button, h1, h2, span, div')]
                        .find(el => (el.innerText || '').trim() === name);
                    if (exact) return true;
                    const candidates = [...document.querySelectorAll('input, textarea, [contenteditable="true"]')];
                    for (const el of candidates) {
                        const label = ((el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('placeholder') || '')).toLowerCase();
                        if (label.includes('project') || label.includes('name') || label.includes('title')) {
                            if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
                                el.focus();
                                el.value = name;
                                el.dispatchEvent(new Event('input', { bubbles: true }));
                                el.dispatchEvent(new Event('change', { bubbles: true }));
                                return 'renamed';
                            }
                        }
                    }
                    return false;
                }""",
                project_name,
            )
            if renamed:
                log(f"  Projeto ok: {project_name}")
                return True
        except Exception:
            pass

        return False

    def _type_into_project_name_dialog(self, page: Page, project_name: str) -> bool:
        dialog = page.locator('[role="dialog"], [data-state="open"]')
        scope = dialog if dialog.count() else page
        fields = scope.locator('input[type="text"], input:not([type]), textarea')
        try:
            if fields.count():
                fields.first.fill(project_name)
                page.wait_for_timeout(200)
                for name in ("Create", "Save", "Confirm", "OK", "Done", "Rename"):
                    btn = scope.get_by_role("button", name=re.compile(rf"^{name}$", re.I))
                    if btn.count():
                        btn.first.click(timeout=1500)
                        page.wait_for_timeout(600)
                        return True
                page.keyboard.press("Enter")
                page.wait_for_timeout(600)
                return True
        except Exception:
            return False
        return False

    def _set_prompt_value_js(self) -> str:
        return r"""(text) => {
            const el = document.querySelector('[data-stribo-prompt="1"]');
            if (!el) return { ok: false, reason: 'no-mark' };
            el.focus();
            const tag = (el.tagName || '').toLowerCase();
            const editable = el.getAttribute('contenteditable') === 'true' || el.getAttribute('role') === 'textbox';

            const nativeSet = (node, value) => {
                const proto = node.tagName === 'TEXTAREA'
                    ? window.HTMLTextAreaElement.prototype
                    : window.HTMLInputElement.prototype;
                const desc = Object.getOwnPropertyDescriptor(proto, 'value');
                if (desc && desc.set) desc.set.call(node, value);
                else node.value = value;
            };

            if (tag === 'textarea' || tag === 'input') {
                nativeSet(el, text);
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
            } else if (editable) {
                // Limpa e insere texto de forma compatível com React/TipTap
                try {
                    document.execCommand('selectAll', false, null);
                    document.execCommand('insertText', false, text);
                } catch (e) {
                    el.textContent = text;
                }
                el.dispatchEvent(new InputEvent('input', { bubbles: true, data: text, inputType: 'insertText' }));
            } else {
                return { ok: false, reason: 'unknown-el' };
            }
            const current = ('value' in el ? el.value : '') || el.innerText || el.textContent || '';
            return { ok: current.includes(text), value: current.slice(0, 80) };
        }"""

    def _fill_prompt(self, page: Page, prompt: str) -> None:
        self._dismiss_popups(page)
        box = self._prompt_input(page)
        if box is None:
            raise TrebloAutomatorError(
                "Campo de prompt não encontrado no editor do Treblo."
            )

        try:
            box.click(timeout=3000)
        except Exception:
            pass
        page.wait_for_timeout(120)

        # 1) Caminho Playwright (input/textarea)
        typed = False
        try:
            tag = str(box.evaluate("el => el.tagName") or "").upper()
        except Exception:
            tag = ""

        if tag in ("TEXTAREA", "INPUT"):
            try:
                box.fill("")
                box.type(prompt, delay=25)
                typed = True
            except Exception:
                try:
                    box.fill(prompt)
                    typed = True
                except Exception:
                    typed = False
        else:
            # contenteditable: prefer keyboard
            try:
                page.keyboard.press("Control+A")
                page.keyboard.type(prompt, delay=25)
                typed = True
            except Exception:
                typed = False

        # 2) Sempre confirma / corrige via JS (React-controlled)
        try:
            result = page.evaluate(self._set_prompt_value_js(), prompt)
        except Exception:
            result = {"ok": False}

        if not (isinstance(result, dict) and result.get("ok")) and not typed:
            # Remarca e tenta de novo
            try:
                page.evaluate(self._mark_prompt_element_js())
                result = page.evaluate(self._set_prompt_value_js(), prompt)
            except Exception:
                result = {"ok": False}

        # 3) Verificação final
        current = ""
        try:
            current = box.input_value()
        except Exception:
            try:
                current = str(box.evaluate("el => el.value || el.innerText || el.textContent || ''") or "")
            except Exception:
                current = str((result or {}).get("value") or "")

        if prompt not in str(current):
            raise TrebloAutomatorError(
                f"Não consegui digitar o prompt {prompt!r} no editor do Treblo."
            )

    def _count_selected_style_chips(self, page: Page) -> int:
        try:
            return page.evaluate(
                """() => {
                    const buttons = [...document.querySelectorAll('button')];
                    let n = 0;
                    for (const b of buttons) {
                        const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                        const text = (b.innerText || '').toLowerCase();
                        if (aria.includes('remove') && !aria.includes('custom style') && !aria.includes('lyrics') && !aria.includes('duration') && !aria.includes('strength') && !aria.includes('avoid')) {
                            n += 1;
                        }
                        // Selected style chips often show the tag name with an x
                        if ((text === 'samba' || text === 'mpb' || text === 'arlindo cruz') && b.closest('[class*="chip"], [class*="tag"], [class*="badge"]')) {
                            n += 1;
                        }
                    }
                    const chips = [...document.querySelectorAll('[class*="tag"], [class*="chip"], [data-tag]')];
                    for (const c of chips) {
                        const t = (c.innerText || '').trim().toLowerCase();
                        if (['samba', 'mpb', 'arlindo cruz'].includes(t)) n += 1;
                    }
                    return n;
                }"""
            )
        except Exception:
            return 0

    def _clear_style_tags(self, page: Page) -> None:
        self._open_custom_style(page, lambda _m: None)
        for _ in range(24):
            removed = False
            removers = page.locator(
                'button[aria-label*="Remove" i]:not([aria-label*="Custom Style" i]):not([aria-label*="lyrics" i]):not([aria-label*="duration" i]):not([aria-label*="strength" i]):not([aria-label*="Avoid" i])'
            )
            try:
                if removers.count() > 0 and removers.first.is_visible():
                    removers.first.click(timeout=800)
                    page.wait_for_timeout(180)
                    removed = True
            except Exception:
                pass
            if not removed:
                break

        style_input = self._style_search_input(page)
        if style_input is not None:
            try:
                style_input.fill("")
            except Exception:
                pass

    def _add_style_tag(self, page: Page, tag: str, log: ProgressCb) -> None:
        if not self._open_custom_style(page, log):
            raise TrebloAutomatorError(
                "Não consegui abrir Custom Style. "
                "Confirme que o editor do Treblo está visível."
            )

        style_input = self._style_search_input(page)
        if style_input is None:
            raise TrebloAutomatorError("Campo 'Search for styles' não encontrado após abrir Custom Style.")

        style_input.click()
        style_input.fill("")
        style_input.type(tag, delay=35)
        page.wait_for_timeout(400)

        # Tags conhecidas como livres (ex.: Arlindo Cruz): só vírgula
        force_comma = tag.strip().lower() in FARM_FREEFORM_TAGS

        option = page.locator('[role="option"]').filter(
            has_text=re.compile(rf"^{re.escape(tag)}$", re.I)
        )
        if option.count() == 0:
            option = page.get_by_role("option", name=re.compile(rf"^{re.escape(tag)}$", re.I))
        if option.count() == 0 and not force_comma:
            option = page.locator('[role="option"]').filter(
                has_text=re.compile(rf"^{re.escape(tag)}$", re.I)
            )
        if option.count() == 0 and not force_comma:
            option = page.locator('button, [role="menuitem"]').filter(
                has_text=re.compile(rf"^{re.escape(tag)}$", re.I)
            )

        if not force_comma and option.count() > 0:
            option.first.click()
            log(f"  ✓ tag: {tag}")
            page.wait_for_timeout(300)
            return

        # Tag livre / sem match: digitar vírgula (Treblo aceita)
        style_input.type(",", delay=40)
        page.wait_for_timeout(350)
        log(f"  ✓ tag (vírgula): {tag}")

        try:
            remaining = style_input.input_value()
            if remaining.strip().lower().rstrip(",") == tag.lower():
                raise TrebloAutomatorError(
                    f"Não consegui adicionar a style tag '{tag}'."
                )
        except TrebloAutomatorError:
            raise
        except Exception:
            pass

    def _fill_lyrics(self, page: Page, lyrics: str) -> None:
        # Ensure Custom Lyrics panel is open on the new editor
        lyrics_btn = page.get_by_role("button", name=re.compile(r"Custom Lyrics", re.I))
        if lyrics_btn.count():
            try:
                lyrics_btn.first.click(timeout=2000)
                page.wait_for_timeout(500)
            except Exception:
                pass

        lyrics_box = page.get_by_placeholder(re.compile(r"Write your lyrics", re.I))
        if lyrics_box.count() == 0:
            lyrics_box = page.locator('textarea[placeholder*="lyrics" i]')
        if lyrics_box.count() == 0:
            raise TrebloAutomatorError("Campo de lyrics não encontrado.")

        lyrics_box.first.click()
        lyrics_box.first.fill("")
        try:
            lyrics_box.first.fill(lyrics)
        except Exception:
            page.evaluate(
                """(text) => {
                    const el = document.querySelector('textarea[placeholder*="Write your lyrics"]')
                        || document.querySelector('textarea[placeholder*="lyrics" i]');
                    if (!el) throw new Error('lyrics textarea missing');
                    el.focus();
                    el.value = text;
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                }""",
                lyrics,
            )

    def _click_generate(self, page: Page) -> None:
        btn = page.get_by_role("button", name=re.compile(r"^Generate$", re.I))
        if btn.count() == 0:
            btn = page.locator('button[aria-label="Generate"]')
        if btn.count() == 0:
            btn = page.locator('button[aria-label*="Generate" i]')
        if btn.count() == 0:
            # Pink circular submit near the prompt (arrow-up)
            try:
                found = page.evaluate(
                    """() => {
                        const buttons = [...document.querySelectorAll('button')];
                        const btn = buttons.find(b => {
                            const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                            const cls = (b.className || '').toString().toLowerCase();
                            if (aria.includes('generate') || aria.includes('submit') || aria.includes('create')) return true;
                            // round-ish button next to prompt
                            const r = b.getBoundingClientRect();
                            const round = Math.abs(r.width - r.height) < 8 && r.width >= 36 && r.width <= 64;
                            return round && r.top > 80;
                        });
                        if (!btn) return false;
                        btn.setAttribute('data-stribo-generate', '1');
                        return true;
                    }"""
                )
                if found:
                    btn = page.locator('[data-stribo-generate="1"]')
            except Exception:
                pass

        if btn.count() == 0:
            raise TrebloAutomatorError("Botão Generate não encontrado no editor.")

        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                if btn.first.is_enabled():
                    break
            except Exception:
                break
            page.wait_for_timeout(400)

        btn.first.click()
