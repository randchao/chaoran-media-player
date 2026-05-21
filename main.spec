# -*- mode: python ; coding: utf-8 -*-

import os

vlc_dir = r"C:\Program Files\VideoLAN\VLC"
vlc_binaries = [
    (vlc_dir + r"\libvlc.dll", "."),
    (vlc_dir + r"\libvlccore.dll", "."),
    (vlc_dir + r"\axvlc.dll", "."),
    (vlc_dir + r"\npvlc.dll", "."),
]

vlc_plugins_dir = vlc_dir + r"\plugins"
vlc_datas = []
for root, _, files in os.walk(vlc_plugins_dir):
    for file in files:
        src = os.path.join(root, file)
        rel_root = os.path.relpath(root, vlc_plugins_dir)
        dest_dir = os.path.join('plugins', rel_root) if rel_root != '.' else 'plugins'
        vlc_datas.append((src, dest_dir))


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=vlc_binaries,
    datas=vlc_datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='超然求索媒体播放器',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
