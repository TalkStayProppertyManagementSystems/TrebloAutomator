# Especificação — Treblo Automator

Documentação funcional e técnica do aplicativo desktop **Treblo Automator**.

## Escopo

O Treblo Automator é um cliente Windows que:

- embute um navegador Chromium (Qt WebEngine) para uso manual do site Treblo;
- oferece e organiza músicas de projetos via player local;
- automatiza criação em lote (Farm) por Playwright/CDP;
- persiste preferências de interface e estado de sessão **apenas na máquina local**.

## Índice

| Documento | Conteúdo |
|-----------|----------|
| [01 — Visão geral](01-visao-geral.md) | Produto, objetivos, público |
| [02 — Arquitetura](02-arquitetura.md) | Módulos, threads, fluxos |
| [03 — Interface](03-interface.md) | Sidebar, seções, navegação |
| [04 — Player e notas](04-player-e-notas.md) | Reprodução, like, notas |
| [05 — Farm e parâmetros](05-farm-e-parametros.md) | Criação automática |
| [06 — Sessão e navegador](06-sessao-e-navegador.md) | Browser embutido e automação |
| [07 — Temas](07-temas.md) | Aparência e CSS do site |
| [08 — Build e instalação](08-build-e-instalacao.md) | PyInstaller e install |
| [09 — Persistência local](09-persistencia-local.md) | O que fica no PC |
| [10 — Segurança](10-seguranca.md) | Regras de repositório e dados |

## Regras desta documentação

- Não documentar, exemplificar ou versionar senhas, tokens, cookies, estados de sessão ou dumps de perfil.
- Não incluir exemplos com e-mails reais de contas.
- Dados sensíveis existem só no ambiente local do usuário e estão fora do Git.

## Versão

Especificação alinhada ao código em `treblo_app/` e `main.py` na branch de desenvolvimento atual.
