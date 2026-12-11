from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import websocket


def export_cdp_storage_state(cdp_url: str, output: Path) -> Path:
    """Extrai cookies/localStorage do Qt WebEngine via CDP sem Playwright."""
    base = cdp_url.rstrip("/")
    with urllib.request.urlopen(f"{base}/json/list", timeout=5) as response:
        targets = json.load(response)
    target = next(
        (
            item
            for item in targets
            if item.get("type") == "page"
            and "treblo.com" in str(item.get("url") or "").lower()
        ),
        None,
    )
    if not target:
        raise RuntimeError("Aba Treblo não encontrada no navegador embutido.")

    ws = websocket.create_connection(
        target["webSocketDebuggerUrl"],
        timeout=10,
        origin=base,
    )
    try:
        ws.send(json.dumps({"id": 1, "method": "Network.getAllCookies"}))
        cookies_reply = _wait_reply(ws, 1)

        expression = """JSON.stringify({
          origin: location.origin,
          items: Object.keys(localStorage).map(name => ({
            name, value: localStorage.getItem(name) || ''
          }))
        })"""
        ws.send(
            json.dumps(
                {
                    "id": 2,
                    "method": "Runtime.evaluate",
                    "params": {
                        "expression": expression,
                        "returnByValue": True,
                    },
                }
            )
        )
        storage_reply = _wait_reply(ws, 2)
    finally:
        ws.close()

    cookies: list[dict] = []
    for raw in cookies_reply.get("result", {}).get("cookies", []):
        item = {
            "name": str(raw.get("name") or ""),
            "value": str(raw.get("value") or ""),
            "domain": str(raw.get("domain") or ""),
            "path": str(raw.get("path") or "/"),
            "httpOnly": bool(raw.get("httpOnly", False)),
            "secure": bool(raw.get("secure", False)),
            "sameSite": _same_site(raw.get("sameSite")),
        }
        expires = float(raw.get("expires") or -1)
        if expires > 0:
            item["expires"] = expires
        cookies.append(item)

    origins: list[dict] = []
    value = (
        storage_reply.get("result", {})
        .get("result", {})
        .get("value", "")
    )
    try:
        local = json.loads(value) if value else {}
        origin = str(local.get("origin") or "")
        items = local.get("items") or []
        if origin.startswith("http") and isinstance(items, list):
            origins.append({"origin": origin, "localStorage": items})
    except (TypeError, ValueError):
        pass

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps({"cookies": cookies, "origins": origins}, indent=2),
        encoding="utf-8",
    )
    return output


def _wait_reply(ws, reply_id: int) -> dict:
    for _ in range(50):
        message = json.loads(ws.recv())
        if message.get("id") == reply_id:
            if "error" in message:
                raise RuntimeError(str(message["error"]))
            return message
    raise TimeoutError(f"CDP não respondeu à requisição {reply_id}.")


def _same_site(value) -> str:
    text = str(value or "").lower()
    if text == "strict":
        return "Strict"
    if text == "none":
        return "None"
    return "Lax"
