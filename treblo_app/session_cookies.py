from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QDateTime, QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkCookie
from PySide6.QtWebEngineCore import QWebEngineCookieStore, QWebEngineProfile


class SessionCookieJar(QObject):
    """Captura cookies (incl. HttpOnly) do perfil WebEngine para o Playwright."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._cookies: dict[tuple[str, str, str], QNetworkCookie] = {}

    def attach(self, store: QWebEngineCookieStore) -> None:
        store.cookieAdded.connect(self._on_added)
        store.cookieRemoved.connect(self._on_removed)

    def _key(self, cookie: QNetworkCookie) -> tuple[str, str, str]:
        return (
            bytes(cookie.domain()).decode("utf-8", "ignore"),
            bytes(cookie.path()).decode("utf-8", "ignore") or "/",
            bytes(cookie.name()).decode("utf-8", "ignore"),
        )

    def _on_added(self, cookie: QNetworkCookie) -> None:
        self._cookies[self._key(cookie)] = QNetworkCookie(cookie)
        self.changed.emit()

    def _on_removed(self, cookie: QNetworkCookie) -> None:
        self._cookies.pop(self._key(cookie), None)
        self.changed.emit()

    def clear(self) -> None:
        self._cookies.clear()
        self.changed.emit()

    def count(self) -> int:
        return len(self._cookies)

    def has_treblo_session(self) -> bool:
        """Detecta cookie de autenticação Clerk/Treblo."""
        auth_names = (
            "__session",
            "__client",
            "client_uat",
            "__clerk",
            "clerk_active",
            "sb-access",
            "sb-refresh",
            "sb-db-auth-token",
            "auth-token",
        )
        for cookie in self._cookies.values():
            domain = bytes(cookie.domain()).decode("utf-8", "ignore").lower()
            name = bytes(cookie.name()).decode("utf-8", "ignore").lower()
            value = bytes(cookie.value())
            if not value:
                continue
            relevant = any(
                token in domain
                for token in ("treblo", "clerk", "accounts.dev", "clerk.accounts")
            ) or name.startswith("__session") or name.startswith("__client")
            if not relevant:
                continue
            if any(token in name for token in auth_names) or name == "session":
                return True
            # Sessão Clerk costuma ser __session / __client_*
            if name.startswith("__session") or name.startswith("__client"):
                return True
        return False

    def to_playwright_cookies(self) -> list[dict]:
        out: list[dict] = []
        for cookie in self._cookies.values():
            domain = bytes(cookie.domain()).decode("utf-8", "ignore")
            path = bytes(cookie.path()).decode("utf-8", "ignore") or "/"
            name = bytes(cookie.name()).decode("utf-8", "ignore")
            value = bytes(cookie.value()).decode("utf-8", "ignore")
            item: dict = {
                "name": name,
                "value": value,
                "domain": domain,
                "path": path,
                "httpOnly": bool(cookie.isHttpOnly()),
                "secure": bool(cookie.isSecure()),
                "sameSite": "Lax",
            }
            exp = cookie.expirationDate()
            if exp.isValid():
                item["expires"] = float(exp.toSecsSinceEpoch())
            out.append(item)
        return out

    def save_storage_state(
        self, path: Path, origins: list[dict] | None = None
    ) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cookies": self.to_playwright_cookies(),
            "origins": list(origins or []),
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path


def bind_profile_cookies(profile: QWebEngineProfile, jar: SessionCookieJar) -> None:
    store = profile.cookieStore()
    jar.attach(store)
    # Cookies persistidos no disco não disparam cookieAdded automaticamente
    # até serem explicitamente carregados.
    store.loadAllCookies()


def load_storage_state(state_path: Path) -> dict:
    path = Path(state_path)
    if not path.is_file():
        return {"cookies": [], "origins": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {"cookies": [], "origins": []}
    if not isinstance(payload, dict):
        return {"cookies": [], "origins": []}
    return {
        "cookies": list(payload.get("cookies") or []),
        "origins": list(payload.get("origins") or []),
    }


def local_storage_for_origin(state_path: Path, page_url: str) -> list[dict]:
    """Itens de localStorage salvos para a origem da página atual."""
    payload = load_storage_state(state_path)
    try:
        current = QUrl(page_url)
        current_origin = f"{current.scheme()}://{current.host()}"
        if current.port() > 0:
            current_origin = f"{current_origin}:{current.port()}"
    except Exception:
        return []
    items: list[dict] = []
    for origin_entry in payload.get("origins") or []:
        if not isinstance(origin_entry, dict):
            continue
        origin = str(origin_entry.get("origin") or "").rstrip("/")
        if not origin or origin != current_origin.rstrip("/"):
            continue
        raw_items = origin_entry.get("localStorage") or []
        if isinstance(raw_items, list):
            items.extend(
                item for item in raw_items if isinstance(item, dict) and item.get("name")
            )
    return items


def restore_profile_cookies(profile: QWebEngineProfile, state_path: Path) -> int:
    """Reaplica cookies exportados quando o perfil WebEngine não os carregou."""
    payload = load_storage_state(state_path)
    restored = 0
    store = profile.cookieStore()
    for raw in payload.get("cookies") or []:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "")
        value = str(raw.get("value") or "")
        domain = str(raw.get("domain") or "")
        if not name or not value or not domain:
            continue
        cookie = QNetworkCookie(name.encode("utf-8"), value.encode("utf-8"))
        cookie.setDomain(domain)
        cookie.setPath(str(raw.get("path") or "/"))
        cookie.setHttpOnly(bool(raw.get("httpOnly", False)))
        cookie.setSecure(bool(raw.get("secure", False)))
        expires = float(raw.get("expires") or 0)
        if expires > 0:
            cookie.setExpirationDate(QDateTime.fromSecsSinceEpoch(int(expires)))
        scheme = "https" if cookie.isSecure() else "http"
        source = QUrl(f"{scheme}://{domain.lstrip('.')}/")
        store.setCookie(cookie, source)
        restored += 1
    return restored
