from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from PySide6.QtCore import QByteArray, QDateTime, QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkCookie
from PySide6.QtWebEngineCore import QWebEngineCookieStore, QWebEngineProfile

from treblo_app.app_log import get_logger

log = get_logger("treblo.session")


def _cookie_text(value: Any) -> str:
    """Normaliza QByteArray/bytes/str vindos do Qt (PySide pode devolver str)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, QByteArray):
        raw = bytes(value)
        return raw.decode("utf-8", "ignore")
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "ignore")
    try:
        raw = bytes(value)
        return raw.decode("utf-8", "ignore")
    except (TypeError, ValueError):
        return str(value)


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
            _cookie_text(cookie.domain()),
            _cookie_text(cookie.path()) or "/",
            _cookie_text(cookie.name()),
        )

    def _on_added(self, cookie: QNetworkCookie) -> None:
        try:
            self._cookies[self._key(cookie)] = QNetworkCookie(cookie)
            self.changed.emit()
        except Exception:
            log.exception("cookieAdded falhou")

    def _on_removed(self, cookie: QNetworkCookie) -> None:
        try:
            self._cookies.pop(self._key(cookie), None)
            self.changed.emit()
        except Exception:
            log.exception("cookieRemoved falhou")

    def clear(self) -> None:
        self._cookies.clear()
        self.changed.emit()

    def count(self) -> int:
        return len(self._cookies)

    @staticmethod
    def _is_auth_cookie(cookie: QNetworkCookie) -> bool:
        domain = _cookie_text(cookie.domain()).lower()
        name = _cookie_text(cookie.name()).lower()
        value = _cookie_text(cookie.value())
        if not value:
            return False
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
            "refresh",
        )
        relevant = any(
            token in domain
            for token in ("treblo", "clerk", "accounts.dev", "clerk.accounts", "supabase")
        ) or name.startswith("__session") or name.startswith("__client")
        if not relevant:
            return False
        return (
            any(token in name for token in auth_names)
            or name == "session"
            or name.startswith("__session")
            or name.startswith("__client")
        )

    def has_treblo_session(self) -> bool:
        """Detecta cookie de autenticação Clerk/Treblo."""
        return any(self._is_auth_cookie(cookie) for cookie in self._cookies.values())

    def access_token(self) -> str:
        """JWT Supabase (`sb-db-auth-token`) para APIs em p.treblo.com."""
        for cookie in self._cookies.values():
            if _cookie_text(cookie.name()) != "sb-db-auth-token":
                continue
            raw = unquote(_cookie_text(cookie.value())).strip()
            if not raw:
                continue
            payload = raw
            if payload.startswith("base64-"):
                try:
                    payload = base64.b64decode(payload[len("base64-") :]).decode(
                        "utf-8", "ignore"
                    )
                except Exception:
                    continue
            try:
                data = json.loads(payload)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            token = (
                data.get("access_token")
                or (data.get("currentSession") or {}).get("access_token")
                or data.get("accessToken")
            )
            if isinstance(token, str) and token.strip():
                return token.strip()
        return ""

    def auth_cookies(self) -> list[QNetworkCookie]:
        return [
            QNetworkCookie(cookie)
            for cookie in self._cookies.values()
            if self._is_auth_cookie(cookie)
        ]

    def to_playwright_cookies(self) -> list[dict]:
        out: list[dict] = []
        for cookie in self._cookies.values():
            domain = _cookie_text(cookie.domain())
            path = _cookie_text(cookie.path()) or "/"
            name = _cookie_text(cookie.name())
            value = _cookie_text(cookie.value())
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


def clear_auth_cookies(profile: QWebEngineProfile, jar: SessionCookieJar) -> int:
    """Remove cookies de autenticação inválidos/expirados do perfil e do jar."""
    store = profile.cookieStore()
    removed = 0
    for cookie in jar.auth_cookies():
        try:
            store.deleteCookie(cookie)
        except Exception:
            log.exception("Falha ao apagar cookie auth no store")
        key = (
            _cookie_text(cookie.domain()),
            _cookie_text(cookie.path()) or "/",
            _cookie_text(cookie.name()),
        )
        if jar._cookies.pop(key, None) is not None:
            removed += 1
    if removed:
        jar.changed.emit()
    return removed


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
