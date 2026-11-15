"""Crea el bundle y ZIP de Apple Silicon. Ejecutar con requirements-build.txt."""

from pathlib import Path
import platform
import subprocess
import sys
import sysconfig


def comprobar_compatibilidad(bundle):
    """El plist no basta: revisa el mínimo real de cada binario incluido."""
    from macholib.MachO import MachO
    from macholib import mach_o

    binarios = 0
    for archivo in bundle.rglob("*"):
        if archivo.is_symlink() or not archivo.is_file():
            continue
        with archivo.open("rb") as entrada:
            magic = entrada.read(4)
        if magic not in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
                         b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"):
            continue
        binarios += 1
        for cabecera in MachO(str(archivo)).headers:
            for comando, datos, _ in cabecera.commands:
                if comando.cmd == mach_o.LC_BUILD_VERSION:
                    valor = datos.minos
                elif comando.cmd == mach_o.LC_VERSION_MIN_MACOSX:
                    valor = datos.version
                else:
                    continue
                version = (valor >> 16, (valor >> 8) & 255, valor & 255)
                if version > (14, 4, 0):
                    raise SystemExit(f"El binario {archivo.name} requiere macOS {version}, superior a 14.4.")
    if not binarios:
        raise SystemExit("No se encontraron binarios para verificar en el paquete.")
    if list(bundle.rglob("*.db")):
        raise SystemExit("El paquete no debe incluir bases de datos de usuarios.")
    print(f"Compatibilidad comprobada en {binarios} binarios; no se incluyen bases de usuarios.")


def main():
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise SystemExit("Esta receta crea una .app para Mac con Apple Silicon.")
    destino = sysconfig.get_config_var("MACOSX_DEPLOYMENT_TARGET") or "0.0"
    if tuple(map(int, destino.split(".")[:2])) > (14, 4):
        raise SystemExit(
            "Este Python requiere un macOS demasiado reciente. Usa un Python "
            "independiente, como el instalado por uv, y crea .venv-build con él."
        )
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    raiz = Path(__file__).resolve().parent.parent
    build = raiz / "build"
    iconset = build / "BlueCrypt.iconset"
    iconset.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication.instance() or QGuiApplication([])
    svg = QSvgRenderer(str(raiz / "assets" / "icon.svg"))
    for tamano in (16, 32, 128, 256, 512):
        for escala in (1, 2):
            pixels = tamano * escala
            imagen = QImage(pixels, pixels, QImage.Format.Format_ARGB32)
            imagen.fill(Qt.GlobalColor.transparent)
            pintor = QPainter(imagen)
            svg.render(pintor)
            pintor.end()
            nombre = f"icon_{tamano}x{tamano}" + ("@2x" if escala == 2 else "") + ".png"
            if not imagen.save(str(iconset / nombre)):
                raise SystemExit("No se pudo generar el icono de la aplicación.")
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(build / "BlueCrypt.icns")], check=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    str(raiz / "BlueCrypt.spec")], cwd=raiz, check=True)
    bundle = raiz / "dist" / "BlueCrypt.app"
    comprobar_compatibilidad(bundle)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)
    archivo = raiz / "dist" / "BlueCrypt-Apple-Silicon.zip"
    subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(bundle), str(archivo)], check=True)
    print(f"Aplicación creada: {bundle}")
    print(f"ZIP para compartir: {archivo}")
    print("Requiere Apple Silicon y macOS 14.4 o posterior. Firma local, sin notarización de Apple.")


if __name__ == "__main__":
    main()
