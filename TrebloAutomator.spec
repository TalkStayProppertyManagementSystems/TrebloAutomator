# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Treblo Automator (onedir)."""

from PyInstaller.utils.hooks import collect_all, collect_data_files

block_cipher = None

pyside_datas, pyside_binaries, pyside_hidden = collect_all("PySide6")
pw_datas, pw_binaries, pw_hidden = collect_all("playwright")
brand_datas = [
    ("treblo_app/assets/treblo-mark.svg", "treblo_app/assets"),
    ("treblo_app/assets/treblo-mark.png", "treblo_app/assets"),
    ("treblo_app/assets/treblo-mark.ico", "treblo_app/assets"),
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=pyside_binaries + pw_binaries,
    datas=pyside_datas + pw_datas + collect_data_files("treblo_app") + brand_datas,
    hiddenimports=list(set(pyside_hidden + pw_hidden + [
        "playwright",
        "playwright.sync_api",
        "websocket",
        "greenlet",
        "treblo_app",
        "treblo_app.branding",
        "treblo_app.automator",
        "treblo_app.automation_service",
        "treblo_app.config",
        "treblo_app.database",
        "treblo_app.cdp_session",
        "treblo_app.ui.main_window",
        "treblo_app.ui.browser_panel",
        "treblo_app.ui.browser_panel_clean",
        "treblo_app.ui.create_panel",
        "treblo_app.ui.farm_panel",
        "treblo_app.ui.farm_panel_v2",
        "treblo_app.ui.history_panel",
        "treblo_app.ui.project_player",
        "treblo_app.ui.settings_dialog",
        "treblo_app.ui.theme",
        "treblo_app.session_cookies",
        "PySide6.QtMultimedia",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineCore",
    ])),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TrebloAutomator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="treblo_app/assets/treblo-mark.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TrebloAutomator",
)
