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

from bluecrypt import contactos, servicio


class Programa:
    def __init__(self, ruta):
        with socket.socket() as reserva:
            reserva.bind(("127.0.0.1", 0))
            self.puerto = reserva.getsockname()[1]
        entrada = ["-m", "bluecrypt"]
        if os.name == "nt":
            # getpass usa la consola de Windows incluso con stdin redirigido.
            # Solo el arnés de pruebas lee las contraseñas ficticias del pipe.
            entrada = ["-c", "import getpass, runpy; getpass.getpass = input; "
                       "runpy.run_module('bluecrypt', run_name='__main__')"]
        self.proceso = subprocess.Popen(
            [sys.executable, "-u", *entrada, "--datos", str(ruta),
             "--interfaz", "127.0.0.1", "--puerto", str(self.puerto), "--sin-descubrimiento"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"},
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


class PruebasProgramasReales(unittest.TestCase):
    def test_login_aceptacion_conversacion_y_cierre_en_dos_procesos(self):
        with tempfile.TemporaryDirectory() as temporal:
            programas = []
            huellas = []
            try:
                for nombre in ("ana", "luis"):
                    ruta = Path(temporal) / nombre
                    base = servicio.abrir_base(ruta / "bluecrypt.db")
                    servicio.registrar_usuario(base, nombre, "Frase de pruebas para procesos")
                    sesion = servicio.iniciar_sesion(base, nombre, "Frase de pruebas para procesos")
                    huellas.append(contactos.huella(contactos.identidad_local(sesion)))
                    servicio.cerrar_sesion(sesion)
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
                for numero, programa in enumerate(programas):
                    programa.esperar("Tu huella: " + huellas[numero])
                    programa.esperar("Huella del contacto: " + huellas[1 - numero])
                    programa.esperar("Solo si coincide, escribe /aceptar VERIFICADA")
                    programa.escribir("/aceptar")
                    programa.esperar("Compara las huellas y usa /aceptar VERIFICADA.")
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

                # Los mismos procesos vuelven al menú y reutilizan sus cuentas.
                # Detecta lectores de stdin que sobrevivan al cierre de sesión.
                for programa, nombre in zip(programas, ("ana", "luis")):
                    programa.escribir("2")
                    programa.esperar("Usuario: ")
                    programa.escribir(nombre)
                    programa.esperar("Contraseña: ")
                    programa.escribir("Frase de pruebas para procesos")
                    programa.esperar("bluecrypt> ")
                a.escribir(f"/ip 127.0.0.1 {b.puerto}")
                for programa in programas:
                    programa.esperar("Coincide con el contacto guardado.")
                    programa.escribir("/aceptar")
                for programa in programas:
                    programa.esperar("Ya puedes escribir.")
                    programa.escribir("/historial")
                    programa.esperar("Hola Luis, chat real")
                    programa.esperar("Hola Ana, respuesta real")
                a.escribir("Reconexión cifrada con tildes: mañana")
                b.esperar("ana: Reconexión cifrada con tildes: mañana")
                a.esperar("Recepción confirmada por el otro equipo")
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
