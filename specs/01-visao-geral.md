# 01 — Visão geral

## Produto

**Treblo Automator** é um aplicativo desktop para Windows que combina:

1. **Navegador embutido** para operar o site Treblo com CAPTCHA e login manuais;
2. **Player de projeto** sincronizado com a API do site (lista, toca, nota, favorita);
3. **Farm** para criar músicas em ciclo automático com parâmetros configuráveis.

## Objetivos

- Reduzir atrito na escuta e classificação de faixas geradas.
- Permitir criação contínua (Farm) sem reabrir o site a cada ciclo.
- Oferecer interface discreta/corporativa quando o usuário precisa de aparência contida.
- Manter dados sensíveis fora do repositório e apenas no PC do usuário.

## Fora de escopo

- Conta/billing do Treblo.
- Servidor próprio ou backend além do site Treblo.
- Distribuição de credenciais ou perfis de navegador pelo Git.

## Plataforma

- Windows 10/11
- Python 3.12+ (desenvolvimento)
- Pacote instalado via PyInstaller em `%LOCALAPPDATA%\Programs\TrebloAutomator`
