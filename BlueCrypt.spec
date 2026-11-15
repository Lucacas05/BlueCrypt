# Ejecutar con PyInstaller desde la raíz del proyecto. No incluye datos privados.
from pathlib import Path

raiz = Path(SPECPATH)
analisis = Analysis(
    [str(raiz / "scripts" / "entrada_app.py")],
    pathex=[str(raiz)],
    binaries=[],
    datas=[(str(raiz / "assets" / "icon.svg"), "assets")],
    hiddenimports=["zeroconf", "ifaddr"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6.QtTest", "tkinter", "unittest"],
    noarchive=False,
)
archivo_python = PYZ(analisis.pure)
ejecutable = EXE(
    archivo_python, analisis.scripts, [],
    exclude_binaries=True, name="BlueCrypt", debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, argv_emulation=False, target_arch="arm64",
    codesign_identity=None, entitlements_file=None,
)
coleccion = COLLECT(ejecutable, analisis.binaries, analisis.datas,
                    strip=False, upx=False, name="BlueCrypt")
app = BUNDLE(
    coleccion, name="BlueCrypt.app", icon=str(raiz / "build" / "BlueCrypt.icns"),
    bundle_identifier="org.bluecrypt.desktop", version="1.0.0",
    info_plist={
        "CFBundleDisplayName": "BlueCrypt",
        "CFBundleShortVersionString": "1.0.0",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "14.4",
        "NSLocalNetworkUsageDescription": (
            "BlueCrypt utiliza la red local para descubrir otros usuarios de la app "
            "y conversar con ellos mediante mensajes cifrados."
        ),
        "NSBonjourServices": ["_bluecrypt._tcp"],
        "NSHumanReadableCopyright": "BlueCrypt · proyecto académico",
    },
)
