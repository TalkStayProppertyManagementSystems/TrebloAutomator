# Treblo Automator

Aplicativo desktop para Windows que automatiza fluxos do Treblo por meio de uma interface em PySide6 e integração com navegador.

## Requisitos

- Windows
- Python 3.12 ou superior
- Google Chrome

## Desenvolvimento

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Compilação e instalação

```powershell
powershell -ExecutionPolicy Bypass -File .\build_install.ps1
```

O script compila o aplicativo com PyInstaller, instala em `%LOCALAPPDATA%\Programs\TrebloAutomator` e atualiza os atalhos do Windows.

## Android (Companion)

Player + login + notas/favoritos para Galaxy/Android. Sem Farm automático.

- Projeto: [`android/`](android/README.md)
- APK: `dist/TrebloCompanion-1.0.0-debug.apk`

## Especificação

Documentação funcional e técnica em [`specs/`](specs/README.md).

## Segurança

Perfis de navegador, cookies, sessões, bancos de dados e configurações locais não fazem parte deste repositório. Nunca adicione o diretório `data/`, arquivos `.env`, estados de sessão, credenciais ou dumps de perfil ao controle de versão. A pasta `specs/` também não deve conter segredos.

## Direitos

Copyright © Copacabana Vibes Studios. Todos os direitos reservados.

Este código é disponibilizado publicamente apenas para consulta. Nenhuma licença para copiar, modificar, distribuir ou usar o software é concedida.
