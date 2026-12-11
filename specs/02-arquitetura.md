# 02 — Arquitetura

## Entrada

- `main.py` — bootstrap Qt, flags do Chromium embutido, cria `MainWindow`.
- `treblo_app/` — pacote da aplicação.

## Camadas

```
┌─────────────────────────────────────────────┐
│ UI (PySide6)                                │
│  main_window, panels, project_player, theme │
├─────────────────────────────────────────────┤
│ Serviços                                    │
│  AutomationService (QThread + worker)       │
│  BrowserPanel (QWebEngine)                  │
├─────────────────────────────────────────────┤
│ Automação / sessão                          │
│  automator (Playwright), cdp_session,       │
│  session_cookies                            │
├─────────────────────────────────────────────┤
│ Persistência local                          │
│  AppConfig (QSettings), JobDB (SQLite)      │
└─────────────────────────────────────────────┘
```

## Componentes principais

| Módulo | Função |
|--------|--------|
| `ui/main_window.py` | Shell: sidebar, stack, ordem de seções, preferências |
| `ui/browser_panel_clean.py` | Navegador embutido ativo (login manual) |
| `ui/project_player.py` | Player, notas, like, sync visual no site |
| `ui/farm_panel_v2.py` | Farm + `SidebarFarmParams` espelhados |
| `ui/settings_dialog.py` | Aparência e opções de automação |
| `ui/theme.py` | QSS do app + CSS injetado no site |
| `automation_service.py` | Ponte UI ↔ Playwright em thread dedicada |
| `automator.py` | Fluxos Create/Farm via Playwright/CDP |
| `config.py` | Preferências locais |
| `database.py` | Histórico de jobs |
| `session_cookies.py` | Export/import de cookies e localStorage |

## Threading

- UI roda na thread principal Qt.
- Playwright roda em `QThread` via `AutomationWorker`.
- Comunicação por sinais Qt (`progress`, `create_done`, `farm_done`, `failed`).

## Fluxo resumido

1. Usuário autentica **manualmente** no browser embutido.
2. App detecta sessão e exporta estado local (cookies + localStorage do origin).
3. Player consulta API do Treblo **no contexto do WebEngine** (já autenticado).
4. Farm/Create usam Playwright anexado ao CDP ou Chrome do sistema, com storage state local.
