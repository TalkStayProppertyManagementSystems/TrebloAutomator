from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot

from treblo_app.app_log import get_logger
from treblo_app.automator import TrebloAutomator

log = get_logger("treblo.automation")


class AutomationWorker(QObject):
    """Owns Playwright on a single dedicated thread."""

    progress = Signal(str)
    login_done = Signal(str)
    create_done = Signal(int, object)
    farm_done = Signal(object)
    failed = Signal(int, str)
    status = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._automator: TrebloAutomator | None = None
        self._profile_dir = ""
        self._create_url = "https://treblo.com/create"
        self._use_chrome = True
        self._headless = False
        self._cdp_url = "http://127.0.0.1:9333"
        self._attach_existing = False
        self._storage_state = ""
        log.debug("AutomationWorker criado")

    @Slot(str, str, bool, bool, str, bool, str)
    def configure(
        self,
        profile_dir: str,
        create_url: str,
        use_chrome: bool,
        headless: bool,
        cdp_url: str = "http://127.0.0.1:9333",
        attach_existing: bool = False,
        storage_state: str = "",
    ) -> None:
        changed = (
            self._automator is None
            or profile_dir != self._profile_dir
            or create_url != self._create_url
            or use_chrome != self._use_chrome
            or headless != self._headless
            or cdp_url != self._cdp_url
            or attach_existing != self._attach_existing
            or storage_state != self._storage_state
        )
        self._profile_dir = profile_dir
        self._create_url = create_url
        self._use_chrome = use_chrome
        self._headless = headless
        self._cdp_url = cdp_url or "http://127.0.0.1:9333"
        self._attach_existing = bool(attach_existing)
        self._storage_state = storage_state or ""
        log.info(
            "configure changed=%s attach=%s headless=%s chrome=%s cdp=%s",
            changed,
            self._attach_existing,
            self._headless,
            self._use_chrome,
            self._cdp_url,
        )
        if changed and self._automator is not None:
            try:
                self._automator.stop()
            except Exception:
                log.exception("Falha ao parar automator na reconfiguração")
            self._automator = None

    def _ensure(self) -> TrebloAutomator:
        if self._automator is None:
            log.info("Criando TrebloAutomator")
            self._automator = TrebloAutomator(
                profile_dir=Path(self._profile_dir),
                create_url=self._create_url,
                use_system_chrome=self._use_chrome,
                headless=self._headless,
                cdp_url=self._cdp_url,
                attach_existing=self._attach_existing,
                storage_state_path=Path(self._storage_state) if self._storage_state else None,
            )
        elif self._storage_state:
            # Só invalida browser se o path mudou (evita fechar+reabrir a cada Start).
            self._automator.set_storage_state_path(self._storage_state)
        return self._automator

    def _reset_automator(self) -> None:
        """Limpa Playwright após falha — evita access violation no próximo Start."""
        if self._automator is None:
            return
        try:
            self._automator.reset_browser()
        except Exception:
            log.exception("Falha ao resetar browser após erro")
            try:
                self._automator.stop()
            except Exception:
                pass
        self._automator = None

    @Slot(str)
    def apply_storage_state(self, path: str) -> None:
        self._storage_state = path or ""
        if self._automator is not None:
            # Conteúdo do JSON pode ter mudado mesmo com o mesmo path.
            self._automator.reload_storage_state(path)
        self.progress.emit(f"Sessão embutida carregada: {path}")
        self.status.emit("sessão embutida pronta")

    @Slot(str, str, str)
    def open_login(self, email: str = "", password: str = "", login_url: str = "") -> None:
        try:
            auto = self._ensure()
            msg = auto.open_for_login(
                progress=lambda m: self.progress.emit(m),
                email=email,
                password=password,
                login_url=login_url or "https://treblo.com/login",
            )
            self.status.emit("navegador aberto")
            self.login_done.emit(msg)
        except Exception as exc:
            log.exception("open_login falhou")
            self._reset_automator()
            self.failed.emit(0, str(exc))

    @Slot(int, object, str, str)
    def create_song(self, job_id: int, tags: object, lyrics: str, prompt: str) -> None:
        try:
            auto = self._ensure()
            tag_list = [str(t) for t in (tags or [])]
            result = auto.create_song_with_tags_and_lyrics(
                tags=tag_list,
                lyrics=lyrics,
                prompt=prompt,
                progress=lambda m: self.progress.emit(m),
            )
            self.status.emit("ok")
            self.create_done.emit(job_id, result)
            log.info("create_song ok job_id=%s", job_id)
        except Exception as exc:
            log.exception("create_song falhou job_id=%s", job_id)
            self._reset_automator()
            self.failed.emit(job_id, str(exc))

    @Slot(object)
    def start_farm(self, config: object = None) -> None:
        try:
            auto = self._ensure()
            cfg = dict(config or {})
            tag_list = [str(t) for t in (cfg.get("tags") or [])]
            log.warning(
                "Farm start | tags=%s char=%r repeats=%s-%s interval=%ss project=%r",
                len(tag_list),
                cfg.get("character"),
                cfg.get("repeat_min"),
                cfg.get("repeat_max"),
                cfg.get("interval_seconds"),
                cfg.get("project_name"),
            )
            result = auto.run_samba_hash_farm(
                progress=lambda m: self.progress.emit(m),
                tags=tag_list or None,
                prompt_character=str(cfg.get("character") or "#"),
                repeat_min=int(cfg.get("repeat_min") or 1),
                repeat_max=int(cfg.get("repeat_max") or 10),
                interval_seconds=float(cfg.get("interval_seconds") or 20.0),
                project_name=str(cfg.get("project_name") or ""),
            )
            # Encerra Playwright neste thread ANTES do farm_done chegar na UI.
            # Deixar o driver vivo com Chrome aberto causa access violation em
            # greenlets no Windows quando o Qt processa o modal / event loop.
            try:
                log.info("Encerrando Playwright após farm…")
                auto.reset_browser()
            except Exception:
                log.exception("Falha ao encerrar browser após farm")
            self._automator = None
            self.status.emit("farm parado")
            self.farm_done.emit(result)
            log.warning("Farm finalizado")
        except Exception as exc:
            log.exception("Farm falhou")
            self._reset_automator()
            self.failed.emit(-1, str(exc))

    @Slot()
    def stop_farm(self) -> None:
        log.info("stop_farm solicitado")
        if self._automator is not None:
            self._automator.request_farm_stop()
            self.progress.emit("Parada solicitada — aguardando fim do ciclo atual...")

    @Slot()
    def shutdown(self) -> None:
        log.warning("AutomationWorker.shutdown")
        if self._automator is not None:
            try:
                self._automator.request_farm_stop()
                self._automator.stop()
            except Exception:
                log.exception("Erro no shutdown do automator")
            self._automator = None


class AutomationService(QObject):
    """Public facade used by the UI thread."""

    progress = Signal(str)
    login_done = Signal(str)
    create_done = Signal(int, object)
    farm_done = Signal(object)
    failed = Signal(int, str)
    status = Signal(str)

    _req_configure = Signal(str, str, bool, bool, str, bool, str)
    _req_login = Signal(str, str, str)
    _req_create = Signal(int, object, str, str)
    _req_start_farm = Signal(object)
    _req_stop_farm = Signal()
    _req_shutdown = Signal()
    _req_storage = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        log.info("AutomationService: iniciando QThread do worker")
        self._thread = QThread()
        self._thread.setObjectName("TrebloAutomationThread")
        self._worker = AutomationWorker()
        self._worker.moveToThread(self._thread)

        self._worker.progress.connect(self.progress)
        self._worker.login_done.connect(self.login_done)
        self._worker.create_done.connect(self.create_done)
        self._worker.farm_done.connect(self.farm_done)
        self._worker.failed.connect(self.failed)
        self._worker.status.connect(self.status)

        self._req_configure.connect(self._worker.configure)
        self._req_login.connect(self._worker.open_login)
        self._req_create.connect(self._worker.create_song)
        self._req_start_farm.connect(self._worker.start_farm)
        self._req_stop_farm.connect(self._worker.stop_farm)
        self._req_shutdown.connect(self._worker.shutdown)
        self._req_storage.connect(self._worker.apply_storage_state)

        self._thread.started.connect(
            lambda: log.info("QThread de automação started")
        )
        self._thread.finished.connect(
            lambda: log.warning("QThread de automação finished")
        )
        self._thread.start()

    def configure(
        self,
        profile_dir: str,
        create_url: str,
        use_chrome: bool,
        headless: bool,
        cdp_url: str = "http://127.0.0.1:9333",
        attach_existing: bool = False,
        storage_state: str = "",
    ) -> None:
        self._req_configure.emit(
            profile_dir,
            create_url,
            use_chrome,
            headless,
            cdp_url,
            attach_existing,
            storage_state,
        )

    def apply_storage_state(self, path: str) -> None:
        self._req_storage.emit(path)

    def open_login(
        self,
        email: str = "",
        password: str = "",
        login_url: str = "https://treblo.com/login",
    ) -> None:
        self._req_login.emit(email, password, login_url)

    def create_song(self, job_id: int, tags: list[str], lyrics: str, prompt: str) -> None:
        self._req_create.emit(job_id, tags, lyrics, prompt)

    def start_farm(self, config: dict) -> None:
        self._req_start_farm.emit(dict(config))

    def stop_farm(self) -> None:
        # start_farm ocupa a event loop da QThread durante o loop. Um signal
        # enfileirado só seria processado depois que o farm terminasse.
        # stop_farm apenas seta threading.Event, portanto é seguro chamá-lo
        # diretamente a partir da UI para interrupção imediata.
        self._worker.stop_farm()

    def shutdown(self) -> None:
        log.warning("AutomationService.shutdown begin")
        self._worker.stop_farm()
        self._req_shutdown.emit()
        self._thread.quit()
        finished = self._thread.wait(8000)
        log.warning("AutomationService.shutdown end | thread_finished=%s", finished)
