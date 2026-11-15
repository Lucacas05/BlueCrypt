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
    import queue
    import tempfile
    import time
    from PySide6.QtCore import qVersion
    from PySide6.QtWidgets import QApplication
    from . import contactos, servicio
    from .grafica.estilo import ESTILO
    from .grafica.ventana import Ventana
    from .nodo import Nodo

    def esperar(nodo, tipo):
        limite = time.monotonic() + 15
        while time.monotonic() < limite:
            try:
                evento = nodo.eventos.get(timeout=0.5)
            except queue.Empty:
                continue
            if evento["tipo"] == tipo:
                return evento
            if evento["tipo"] == "fin":
                raise RuntimeError("Falló el chat del paquete: " + evento["motivo"])
        raise RuntimeError("El paquete no recibió el evento de red: " + tipo)

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setStyle("Fusion")
    app.setStyleSheet(ESTILO)
    with tempfile.TemporaryDirectory(prefix="bluecrypt-paquete-") as temporal:
        nodos, sesiones = [], []
        try:
            for nombre in ("prueba_ana", "prueba_luis"):
                ruta = Path(temporal) / nombre / "prueba.db"
                with closing(servicio.abrir_base(ruta)) as base:
                    contactos.preparar(base)
                    servicio.registrar_usuario(base, nombre, "Frase temporal de autocomprobacion")
                    sesion = servicio.iniciar_sesion(base, nombre, "Frase temporal de autocomprobacion")
                sesiones.append(sesion)
                nodos.append(Nodo(sesion, ruta, interfaz="127.0.0.1", descubrir=False))
            ana, luis = nodos
            ana.conectar("127.0.0.1", luis.puerto)
            for nodo, otro in ((ana, luis), (luis, ana)):
                solicitud = esperar(nodo, "solicitud")
                if contactos.huella(solicitud["identidad"]) != contactos.huella(otro.identidad):
                    raise RuntimeError("La huella del paquete no coincide con la del interlocutor.")
                nodo.responder(solicitud["token"], True)
            for nodo in nodos:
                esperar(nodo, "conectado")
            for emisor, receptor in ((ana, luis), (luis, ana)):
                texto = "Comprobacion del paquete BlueCrypt: " + emisor.identidad["nombre"]
                identificador = emisor.enviar(texto)
                recibido = esperar(receptor, "mensaje")
                confirmacion = esperar(emisor, "entregado")
                if (recibido["texto"] != texto or recibido["verificado"] is not True
                        or recibido["id"] != identificador or confirmacion["id"] != identificador):
                    raise RuntimeError("Falló la comprobación del chat cifrado del paquete.")
        finally:
            for nodo in nodos:
                nodo.cerrar()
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
        "chat_tcp": "correcto",
        "cuentas_creadas": "solo temporales; eliminadas al terminar",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def main():
    args = argumentos()
    if args.verificar_instalacion:
        return verificar_instalacion(args.verificar_instalacion)
    from .grafica import iniciar
    return iniciar(args)
