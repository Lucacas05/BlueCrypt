# Paquete portátil x64 de Windows. Usa la misma entrada y criptografía que Mac.
from pathlib import Path

raiz = Path(SPECPATH)
analisis = Analysis(
    [str(raiz / "scripts" / "entrada_app.py")],
    pathex=[str(raiz)],
    binaries=[],
    datas=[(str(raiz / "assets" / "icon.svg"), "assets")],
    hiddenimports=["zeroconf", "ifaddr"],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=["PySide6.QtTest", "tkinter", "unittest"],
    noarchive=False,
)
archivo_python = PYZ(analisis.pure)
ejecutable = EXE(
    archivo_python, analisis.scripts, [],
    exclude_binaries=True, name="BlueCrypt", debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, icon=str(raiz / "build" / "BlueCrypt.ico"),
    uac_admin=False,
)
coleccion = COLLECT(ejecutable, analisis.binaries, analisis.datas,
                    strip=False, upx=False, name="BlueCrypt")
