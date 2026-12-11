# 10 — Segurança

## Princípios

1. O repositório público/consulta **não** contém senhas, tokens, cookies, storage state nem perfis de browser.
2. Autenticação no Treblo é feita pelo usuário no browser embutido; o app não automatiza CAPTCHA.
3. Dados sensíveis permanecem em pastas/configurações locais do Windows do usuário.

## Git — proibido versionar

Conforme `.gitignore`:

- `data/`, bancos `*.db` / SQLite;
- `treblo_storage_state.json`, `storage_state*.json`;
- `browser_profile/`, `webengine_profile/`;
- `.env*`, `credentials*`, `secrets*`, chaves `*.pem` / `*.key`.

## Documentação

Esta pasta `specs/` não deve receber:

- dumps de sessão;
- prints com painéis de login preenchidos;
- exemplos com e-mails/senhas reais;
- instruções para extrair segredos de outros usuários.

## Build

Scripts de build/instalação não embutem credenciais. Atalhos apontam apenas para o executável instalado localmente.

## Responsabilidade do operador

Quem usa o app em máquina compartilhada deve encerrar sessões do site e proteger o perfil de usuário do Windows, pois aí residem os dados locais.
