# 06 — Sessão e navegador

## Navegador embutido (ativo)

Implementação: `ui/browser_panel_clean.py`.

- Perfil WebEngine persistente em pasta local do usuário.
- Login e CAPTCHA são **manuais**; o app não preenche formulário de autenticação.
- Após sessão detectada, exporta cookies e localStorage do origin para arquivo local de storage state.
- Na reabertura, reaplica cookies e, quando a origem bate, reaplica localStorage salvo.

## Automação Playwright

Implementação: `automator.py` + `automation_service.py`.

Opções (Configurações → Avançado):

- Perfil Playwright (pasta local de automação).
- Anexar via CDP a um Chromium/Chrome já aberto.
- URL CDP.
- Fallback para Chrome do sistema.
- Headless (não recomendado).

Essas opções alimentam `AutomationService.configure` e são respeitadas em runtime.

## Detecção de sessão

Sinais típicos:

- cookies de sessão do domínio Treblo/Clerk;
- chaves de localStorage relacionadas a autenticação.

O status na sidebar é informativo. Se a sessão expirar no site, o usuário precisa autenticar de novo no browser embutido.

## Separação importante

| Caminho | Uso |
|---------|-----|
| WebEngine embutido | Login visual, CAPTCHA, player/API no contexto da página |
| Playwright/CDP | Create/Farm automatizados |

Não misturar mentalmente: alterar “perfil Playwright” não muda o perfil do browser embutido.
