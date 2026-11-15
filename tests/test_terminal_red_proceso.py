"""Dos programas reales, sin mocks de transporte, con bases y puertos distintos."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from bluecrypt import servicio


class Programa:
    def __init__(self, ruta):
        with socket.socket() as reserva:
            reserva.bind(("127.0.0.1", 0))
            self.puerto = reserva.getsockname()[1]
        self.proceso = subprocess.Popen(
            [sys.executable, "-u", "-m", "bluecrypt", "--datos", str(ruta),
             "--interfaz", "127.0.0.1", "--puerto", str(self.puerto), "--sin-descubrimiento"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        self.salida = b""
        self.posicion = 0
        self.condicion = threading.Condition()
        self.lector = threading.Thread(target=self._leer, daemon=True)
        self.lector.start()

    def _leer(self):
        while True:
            bloque = os.read(self.proceso.stdout.fileno(), 4096)
            if not bloque:
                break
            with self.condicion:
                self.salida += bloque
                self.condicion.notify_all()

    def esperar(self, texto):
        patron = texto.encode()
        limite = time.monotonic() + 8
        with self.condicion:
            while True:
                posicion = self.salida.find(patron, self.posicion)
                if posicion >= 0:
                    self.posicion = posicion + len(patron)
                    return
                if time.monotonic() >= limite:
                    raise AssertionError(f"No apareció {texto!r}. Salida: {self.salida.decode(errors='replace')}")
                self.condicion.wait(0.1)

    def escribir(self, texto):
        self.proceso.stdin.write((texto + "\n").encode())
        self.proceso.stdin.flush()

    def cerrar(self):
        if self.proceso.poll() is None:
            self.proceso.terminate()
            try:
                self.proceso.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proceso.kill()
                self.proceso.wait(timeout=2)
        self.proceso.stdin.close()
        self.lector.join(timeout=2)
        self.proceso.stdout.close()


@unittest.skipIf(os.name == "nt", "La consola interactiva usa select POSIX; Windows se prueba con dos ventanas Qt.")
class PruebasProgramasReales(unittest.TestCase):
    def test_login_aceptacion_conversacion_y_cierre_en_dos_procesos(self):
        with tempfile.TemporaryDirectory() as temporal:
            programas = []
            try:
                for nombre in ("ana", "luis"):
                    ruta = Path(temporal) / nombre
                    base = servicio.abrir_base(ruta / "bluecrypt.db")
                    servicio.registrar_usuario(base, nombre, "Frase de pruebas para procesos")
                    base.close()
                    programa = Programa(ruta)
                    programas.append(programa)
                    programa.esperar("Opción: ")
                    programa.escribir("2")
                    programa.esperar("Usuario: ")
                    programa.escribir(nombre)
                    programa.esperar("Contraseña: ")
                    programa.escribir("Frase de pruebas para procesos")
                    programa.esperar("bluecrypt> ")
                a, b = programas
                a.escribir(f"/ip 127.0.0.1 {b.puerto}")
                for programa in programas:
                    programa.esperar("Solo si coincide, escribe /aceptar VERIFICADA")
                    programa.escribir("/aceptar VERIFICADA")
                for programa in programas:
                    programa.esperar("Ya puedes escribir.")
                a.escribir("Hola Luis, chat real")
                b.esperar("ana: Hola Luis, chat real")
                a.esperar("Recepción confirmada por el otro equipo")
                b.escribir("Hola Ana, respuesta real")
                a.esperar("luis: Hola Ana, respuesta real")
                b.esperar("Recepción confirmada por el otro equipo")
                for programa in programas:
                    programa.escribir("/salir")
                    programa.esperar("Sesión cerrada.")
                    programa.esperar("Opción: ")
                    programa.escribir("3")
                    programa.esperar("Hasta pronto.")
                    self.assertEqual(programa.proceso.wait(timeout=3), 0)
            finally:
                for programa in programas:
                    programa.cerrar()
