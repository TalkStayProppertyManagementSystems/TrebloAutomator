# 05 — Farm e parâmetros

## Parâmetros de criação

Disponíveis na sidebar (**Parâmetros**) e no painel Farm (espelhados):

| Campo | Significado |
|-------|-------------|
| Caractere | Texto base repetido no prompt (ex.: `#`) |
| Repetições mín/máx | Faixa aleatória de vezes que o caractere entra no prompt |
| Estilo | Lista de tags/estilos (Custom Style) |
| Ciclo | Intervalo entre criações (segundos / minutos / horas) |

Campos adicionais só no painel Farm:

- Modo de nome de projeto (data `yyyymmdd` ou nome personalizado).
- Start / Parar.
- Log do farm.

## Espelhamento

`SidebarFarmParams.bind_farm_panel` sincroniza bidirecionalmente com bloqueio de sinais, evitando loop. Enquanto o farm roda, os inputs ficam desabilitados nos dois lados.

## Ciclo de execução

1. Usuário inicia Farm com sessão válida.
2. Primeira criação é imediata.
3. Próximas respeitam o intervalo configurado.
4. A cada ciclo, a quantidade de repetição do caractere é sorteada entre mín e máx.

## Create manual

A aba **Criar** envia tags, lyrics e prompt sob demanda (job no SQLite local + automação Playwright).
