#Requires -Version 5.1
<#
.SYNOPSIS
  Compila o Treblo Automator (PyInstaller) e reinstala no Windows.

.DESCRIPTION
  - Gera dist\TrebloAutomator\
  - Copia para %LOCALAPPDATA%\Programs\TrebloAutomator\
  - Cria atalhos na Área de Trabalho e no Menu Iniciar
  Use este script após qualquer alteração no código.
#>

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"
$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\TrebloAutomator"
$DistDir = Join-Path $Root "dist\TrebloAutomator"
$ExeName = "TrebloAutomator.exe"

function Stop-InstalledApp {
    Write-Host "==> Encerrando instancias em execucao..." -ForegroundColor Cyan
    # Repete para capturar subprocessos do WebEngine que encerram alguns
    # milissegundos depois do processo principal.
    for ($attempt = 0; $attempt -lt 3; $attempt++) {
        Get-Process -Name "TrebloAutomator" -ErrorAction SilentlyContinue |
            Stop-Process -Force -ErrorAction SilentlyContinue
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object {
                $_.ExecutablePath -and
                $_.ExecutablePath.StartsWith($InstallDir, [StringComparison]::OrdinalIgnoreCase)
            } |
            ForEach-Object {
                Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            }
        Start-Sleep -Milliseconds 700
    }
}

Stop-InstalledApp

if (-not (Test-Path $VenvPython)) {
    Write-Host "==> Criando venv..." -ForegroundColor Cyan
    python -m venv .venv
}

Write-Host "==> Garantindo dependencias..." -ForegroundColor Cyan
& $VenvPython -m pip install -q -r requirements.txt
& $VenvPython -m pip install -q pyinstaller pywin32

Write-Host "==> Compilando com PyInstaller..." -ForegroundColor Cyan
if (Test-Path (Join-Path $Root "build")) {
    Remove-Item -Recurse -Force (Join-Path $Root "build")
}
if (Test-Path (Join-Path $Root "dist")) {
    Remove-Item -Recurse -Force (Join-Path $Root "dist")
}

& $VenvPyInstaller --noconfirm --clean TrebloAutomator.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller falhou com codigo $LASTEXITCODE"
}

if (-not (Test-Path (Join-Path $DistDir $ExeName))) {
    throw "EXE nao gerado em $DistDir\$ExeName"
}

Write-Host "==> Instalando em $InstallDir ..." -ForegroundColor Cyan
# A compilacao pode levar minutos; encerra novamente caso o app tenha sido
# reaberto durante esse intervalo.
Stop-InstalledApp
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
# Limpa destino (mantem nada antigo)
Get-ChildItem -Force $InstallDir -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item -Path (Join-Path $DistDir "*") -Destination $InstallDir -Recurse -Force

$ExePath = Join-Path $InstallDir $ExeName

function New-Shortcut {
    param(
        [string]$ShortcutPath,
        [string]$TargetPath,
        [string]$WorkingDirectory,
        [string]$Description,
        [string]$IconLocation
    )
    $wsh = New-Object -ComObject WScript.Shell
    $sc = $wsh.CreateShortcut($ShortcutPath)
    $sc.TargetPath = $TargetPath
    $sc.WorkingDirectory = $WorkingDirectory
    $sc.Description = $Description
    if ($IconLocation) {
        $sc.IconLocation = $IconLocation
    }
    $sc.Save()
}

$Desktop = [Environment]::GetFolderPath("Desktop")
$StartMenu = Join-Path ([Environment]::GetFolderPath("StartMenu")) "Programs"
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
$IconPath = Join-Path $InstallDir "_internal\treblo_app\assets\treblo-mark.ico"
if (-not (Test-Path $IconPath)) {
    $IconPath = $ExePath
}

Write-Host "==> Criando atalhos..." -ForegroundColor Cyan
New-Shortcut -ShortcutPath (Join-Path $Desktop "Treblo Automator.lnk") `
    -TargetPath $ExePath -WorkingDirectory $InstallDir `
    -Description "Treblo Automator — automatiza o Treblo com plano anual" `
    -IconLocation "$IconPath,0"

New-Shortcut -ShortcutPath (Join-Path $StartMenu "Treblo Automator.lnk") `
    -TargetPath $ExePath -WorkingDirectory $InstallDir `
    -Description "Treblo Automator — automatiza o Treblo com plano anual" `
    -IconLocation "$IconPath,0"

# Atualiza o cache visual dos atalhos sem depender do cache antigo do Explorer.
ie4uinit.exe -show 2>$null

# Uninstaller simples
$UninstallPs1 = Join-Path $InstallDir "Uninstall.ps1"
@"
`$ErrorActionPreference = 'SilentlyContinue'
Stop-Process -Name 'TrebloAutomator' -Force
Remove-Item -LiteralPath '$InstallDir' -Recurse -Force
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Treblo Automator.lnk') -Force
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('StartMenu')) 'Programs\Treblo Automator.lnk') -Force
Write-Host 'Treblo Automator removido.'
"@ | Set-Content -Path $UninstallPs1 -Encoding UTF8

Write-Host ""
Write-Host "Instalacao concluida." -ForegroundColor Green
Write-Host "  EXE:      $ExePath"
Write-Host "  Atalho:   Area de Trabalho / Menu Iniciar"
Write-Host "  Dados:    $env:LOCALAPPDATA\TrebloAutomator"
Write-Host ""

# Abre o app instalado
Start-Process -FilePath $ExePath -WorkingDirectory $InstallDir
Write-Host "App iniciado." -ForegroundColor Green
