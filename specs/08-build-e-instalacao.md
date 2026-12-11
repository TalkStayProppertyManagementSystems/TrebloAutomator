# 08 — Build e instalação

## Desenvolvimento

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Instalação oficial do fluxo local

```powershell
powershell -ExecutionPolicy Bypass -File .\build_install.ps1
```

O script:

1. encerra instâncias em execução;
2. garante dependências do venv;
3. compila com PyInstaller (`TrebloAutomator.spec`);
4. instala em `%LOCALAPPDATA%\Programs\TrebloAutomator`;
5. atualiza atalhos;
6. abre o app instalado.

## Artefatos

- Saída PyInstaller: `dist/` (ignorada no Git).
- App instalado: `%LOCALAPPDATA%\Programs\TrebloAutomator`.
- Dados do usuário: `%LOCALAPPDATA%\TrebloAutomator` (fora do repositório).

## Observação Playwright

O modo sem Chrome do sistema exige browsers Playwright instalados no ambiente. Em produção o fluxo padrão usa Chrome do sistema / CDP.
