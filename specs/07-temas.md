# 07 — Temas

## Opções do usuário

| Nome na UI | Código | Comportamento |
|------------|--------|---------------|
| Normal | `normal` | Marca verde, tipografia padrão do app |
| Discreto | `discrete` | Densidade menor, pesos regulares |
| Escuro discreto | `dark` | Monocromático + densidade discreta |

Aliases antigos (`corporate_teams`, `dark_studio`, `dark_discrete`) são normalizados em `theme.py`.

## Dois eixos

1. **Densidade** — tamanhos, paddings, pesos.
2. **Paleta** — marca (verde) vs monocromática.

## Site embutido

`site_css_for(theme)` injeta CSS no WebEngine:

- discreto: tipografia corporativa, ícones menores;
- escuro: grayscale + variáveis de cor neutras + tipografia corporativa.

## Player

- Na sidebar: objeto `#PlayerInline` (sem moldura dupla).
- Ampliado: `#PlayerCard`.
