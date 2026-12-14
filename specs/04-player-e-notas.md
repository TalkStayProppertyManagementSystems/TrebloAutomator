# 04 — Player e notas

## Fonte de dados

O player lista projetos e faixas via `fetch` no WebEngine (mesma sessão do site). Só entram faixas com `status === SUCCESS` e `songPath`.

## Reprodução

- Áudio local com `QMediaPlayer` + `QAudioOutput`.
- Modos: sequência, aleatório, repetir 1.
- Faixa atual marcada na lista e destacada no site embutido.
- Botão **próxima sem (heard)** pula para a próxima faixa ainda não marcada como ouvida.
- Slider de **volume do app** (não altera o volume do sistema).
- Slider **Pular em %** (padrão 50%): ao atingir o percentual da duração, avança automaticamente para a próxima faixa.

## Like (coração)

- Botão ♡ / ♥ chama API de favorito do Treblo (`PUT` / `DELETE`).
- Após sucesso, a lista local e o DOM do browser são atualizados.

## Notas (prefixo no título)

Botões: `0`, `1`, `3`, `5`, `7`, `9`, `9.3`, `9.5`, `9.7`, `10`.

| Nota | Efeito no título | Favorito |
|------|------------------|----------|
| `0` | Remove qualquer prefixo `+nota` | Desfavorita |
| `1`–`5` | Aplica `+nota` no início do título | Não força like |
| `> 5` | Aplica `+nota` | Favorita automaticamente |

Regras de limpeza:

- Prefixos anteriores (`+5`, `++9.3`, `+` solto) são removidos antes de aplicar a nova nota.
- Sufixo `(heard)` é preservado quando existir.
- Após 10s de reprodução, o player pode acrescentar `(heard)` automaticamente.

## Sincronização com o browser

Depois de rename/favorite bem-sucedidos, o app injeta script para:

- atualizar textos do título antigo → novo;
- ajustar botões claramente identificados como favorite/like/heart;
- tentar invalidação leve de cache da página.

Pedidos de lista de faixas usam sequência + `project_id` para ignorar respostas atrasadas quando o usuário troca de projeto rápido.
