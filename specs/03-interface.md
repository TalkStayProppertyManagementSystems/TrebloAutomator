# 03 — Interface

## Layout

- **Sidebar esquerda**: marca, seções recolhíveis/arrastáveis, Login e Config.
- **Área principal**: `QStackedWidget` com Browser/Farm workspace, Criar, Histórico e estágio ampliado do player.
- **Toggle da sidebar**: recolhe a barra para ampliar o conteúdo.

## Seções da sidebar

IDs persistidos em `sidebar_section_order`:

| ID | Título | Conteúdo |
|----|--------|----------|
| `nav` | Navegação | Browser/Login, Criar, Farm, Histórico |
| `params` | Parâmetros | Estilo, caractere, repetições, ciclo |
| `player` | Player | Lista, transporte, notas, like |
| `account` | Conta Treblo (opcional) | Campos locais opcionais |
| `status` | Status da sessão | Estado textual da sessão |

### Drilldown

Cada seção tem cabeçalho `CollapsibleSection`:

- Clique: expandir/recolher.
- Arrastar pelo cabeçalho: reordenar; a ordem é salva.

### Player ampliado

Botão **Esconder/Ocultar navegador** move o player para a área principal. **Mostrar navegador** (ou qualquer item de navegação) restaura.

## Páginas principais

- Índice 0 de navegação → workspace com browser (parâmetros Farm recolhidos).
- Criar → painel de tags/lyrics/prompt.
- Farm → parâmetros + browser.
- Histórico → jobs locais.

## Aparência

Temas: Normal, Discreto, Escuro discreto. Densidade e tipografia mudam via `theme.py` e `apply_appearance` nos painéis.
