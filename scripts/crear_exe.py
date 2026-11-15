"""Compila el paquete portátil de Windows x64, sin requerir administrador."""

from pathlib import Path
import platform
import shutil
import subprocess
import sys


def crear_icono(raiz):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication.instance() or QGuiApplication([])
    imagen = QImage(256, 256, QImage.Format.Format_ARGB32)
    imagen.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(imagen)
    QSvgRenderer(str(raiz / "assets" / "icon.svg")).render(pintor)
    pintor.end()
    destino = raiz / "build" / "BlueCrypt.ico"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not imagen.save(str(destino), "ICO"):
        raise SystemExit("No se pudo crear el icono de Windows.")


def main():
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("Compila esta receta en Windows x64 con Python de 64 bits.")
    raiz = Path(__file__).resolve().parent.parent
    crear_icono(raiz)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    str(raiz / "BlueCryptWindows.spec")], cwd=raiz, check=True)
    carpeta = raiz / "dist" / "BlueCrypt"
    if not (carpeta / "BlueCrypt.exe").is_file() or not (carpeta / "_internal").is_dir():
        raise SystemExit("No se ha generado el paquete completo de Windows.")
    if list(carpeta.rglob("*.db")):
        raise SystemExit("El paquete no debe contener bases de datos de usuarios.")
    (carpeta / "LEEME.txt").write_text(
        "BlueCrypt para Windows x64\n\n"
        "Extrae todos los archivos y abre BlueCrypt.exe con doble clic.\n"
        "Conserva la carpeta _internal junto al ejecutable. No necesitas Python.\n\n"
        "Conecta ambos equipos a la misma red local. Permite BlueCrypt en redes\n"
        "privadas cuando Windows solicite acceso. No desactives el cortafuegos.\n"
        "Elige al otro usuario, compara las huellas y acepta en ambos equipos.\n"
        "También puedes conectar por IP si el descubrimiento está bloqueado.\n\n"
        "Los datos se guardan en %LOCALAPPDATA%\\BlueCrypt, fuera de esta carpeta.\n"
        "No compartas la base de datos ni las claves privadas. El programa es\n"
        "compatible con la versión de Mac del mismo protocolo.\n\n"
        "Este ejecutable académico no tiene certificado de firma de Windows.\n",
        encoding="utf-8",
    )
    archivo = shutil.make_archive(str(raiz / "dist" / "BlueCrypt-Windows-x64"),
                                  "zip", root_dir=raiz / "dist", base_dir="BlueCrypt")
    print(f"Ejecutable creado: {carpeta / 'BlueCrypt.exe'}")
    print(f"ZIP para compartir: {archivo}")


if __name__ == "__main__":
    main()
