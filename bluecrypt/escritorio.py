"""Entrada de escritorio para Mac y Windows, sin depender del repositorio."""

import argparse
import os
from pathlib import Path
import sys


def carpeta_datos():
    """Fuera del bundle: mover o actualizar la .app no elimina las cuentas."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "BlueCrypt"
    if sys.platform != "darwin":
        base = os.environ.get("XDG_DATA_HOME")
        return (Path(base) if base else Path.home() / ".local" / "share") / "BlueCrypt"
    return Path.home() / "Library" / "Application Support" / "BlueCrypt"


def argumentos(argv=None):
    parser = argparse.ArgumentParser(description="BlueCrypt para escritorio")
    parser.add_argument("--datos", type=Path, default=carpeta_datos())
    parser.add_argument("--puerto", type=int, default=0)
    parser.add_argument("--interfaz")
    parser.add_argument("--sin-descubrimiento", action="store_true")
    parser.add_argument("--verificar-instalacion", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not 0 <= args.puerto <= 65535:
        parser.error("El puerto debe estar entre 0 y 65535.")
    return args


def verificar_instalacion(informe):
    """Comprobación reproducible del ejecutable, con datos solo temporales."""
    from contextlib import closing
    import json
    import platform
    import tempfile
    from PySide6.QtCore import qVersion
    from PySide6.QtWidgets import QApplication
    from . import contactos, servicio
    from .grafica.estilo import ESTILO
    from .grafica.ventana import Ventana

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setStyle("Fusion")
    app.setStyleSheet(ESTILO)
    with tempfile.TemporaryDirectory(prefix="bluecrypt-paquete-") as temporal:
        with closing(servicio.abrir_base(Path(temporal) / "prueba.db")) as base:
            contactos.preparar(base)
            sesiones = []
            for nombre in ("prueba_ana", "prueba_luis"):
                servicio.registrar_usuario(base, nombre, "Frase temporal de autocomprobacion")
                sesiones.append(servicio.iniciar_sesion(base, nombre, "Frase temporal de autocomprobacion"))
            ana, luis = sesiones
            identidad_ana, identidad_luis = map(contactos.identidad_local, sesiones)
            contactos.confiar(base, ana["nombre"], identidad_luis)
            contactos.confiar(base, luis["nombre"], identidad_ana)
            sobre = contactos.crear_mensaje(ana, identidad_luis, "Comprobacion del paquete BlueCrypt")
            texto = contactos.guardar_mensaje(base, luis, identidad_ana, sobre, True)
            if texto != "Comprobacion del paquete BlueCrypt":
                raise RuntimeError("Falló la comprobación criptográfica del paquete.")
            for sesion in sesiones:
                servicio.cerrar_sesion(sesion)
        ventana = Ventana(argumentos(["--datos", temporal, "--sin-descubrimiento"]))
        ventana.show()
        app.processEvents()
        if ventana.paginas.currentIndex() != 0:
            raise RuntimeError("No se abrió la pantalla de acceso.")
        ventana.close()
        ventana.deleteLater()
        app.processEvents()
    informe.write_text(json.dumps({
        "resultado": "correcto", "empaquetada": bool(getattr(sys, "frozen", False)),
        "arquitectura": platform.machine(), "python": platform.python_version(),
        "qt": qVersion(), "interfaz": "correcta", "cifrado_y_firma": "correctos",
        "cuentas_creadas": "solo temporales; eliminadas al terminar",
    }, ensure_ascii=False, indent=2) + "\n")
    return 0


def main():
    args = argumentos()
    if args.verificar_instalacion:
        return verificar_instalacion(args.verificar_instalacion)
    from .grafica import iniciar
    return iniciar(args)
