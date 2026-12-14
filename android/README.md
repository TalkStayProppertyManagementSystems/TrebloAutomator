# Treblo Companion (Android)

App companion para Galaxy / Android: login no Treblo, player, notas e favoritos.

**Não inclui** Farm/Create automático (Playwright/Chrome) — isso fica no app Windows.

## O que faz

- Login manual em `treblo.com` (WebView)
- Lista projetos e faixas com status `SUCCESS`
- Reproduz áudio (ExoPlayer)
- Favoritar / desfavoritar
- Notas `0, 1, 3, 5, 7, 9, 9.3, 9.5, 9.7, 10` (mesmas regras do desktop; `0` = lixeira)
- Marca `(heard)` após ~10s de reprodução

## APK pronto

```
dist/TrebloCompanion-1.0.0-debug.apk
```

## Instalar no Galaxy S24 Ultra

1. Copie o APK para o celular (USB, Drive, WhatsApp, etc.).
2. Em **Configurações → Segurança / Apps** permita instalar de fontes desconhecidas para o app que abrir o APK (Arquivos, Chrome, Drive).
3. Abra o APK e confirme a instalação.
4. Abra **Treblo Companion** → faça login → **Usar esta sessão**.

### Via USB (opcional)

No PC, com depuração USB ativada:

```powershell
cd android
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
& "$env:ANDROID_HOME\platform-tools\adb.exe" install -r ..\dist\TrebloCompanion-1.0.0-debug.apk
```

## Compilar de novo

```powershell
cd android
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat assembleDebug
```

Saída: `app/build/outputs/apk/debug/app-debug.apk`
