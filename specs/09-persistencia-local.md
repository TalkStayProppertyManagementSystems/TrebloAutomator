# 09 — Persistência local

Tudo abaixo fica **somente na máquina do usuário**. Nada disso deve ir para o Git.

## Preferências de interface

Armazenadas via `QSettings` do aplicativo (organização/app locais), incluindo:

- geometria da janela;
- tema;
- ordem e estado (aberto/fechado) das seções da sidebar;
- últimos valores de Create/Farm (tags, intervalos, modos);
- projeto preferido do player;
- navegador oculto ou não.

## Histórico de jobs

SQLite local (`JobDB`) com status de Create/Farm.

## Sessão do site

Arquivo local de storage state com cookies e, quando disponível, localStorage por origin. Usado para retomar navegação e alimentar a automação.

## Perfis de navegador

Pastas locais de perfil WebEngine e Playwright. Contêm estado de browser e **não** devem ser versionadas.

## Conta opcional na sidebar

Campos opcionais de conta existem apenas para conveniência local do usuário. Não são enviados a repositórios nem inclusos nesta especificação com exemplos de valores.

## Logs de diagnóstico

Arquivo rotativo em `%LOCALAPPDATA%\TrebloAutomator\logs\treblo-automator.log`.

Níveis: `baixo` (default), `medio`, `alto`. Em modo de diagnóstico forçado o app sobe para `alto`. Logs não devem ser versionados.
