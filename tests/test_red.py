import socket
import tempfile
import time
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from bluecrypt import criptografia
from bluecrypt.nodo import Nodo
from bluecrypt.errores import ErrorBlueCrypt
from bluecrypt.red import Canal, enviar_paquete


def sesion(nombre):
    claves = criptografia.crear_claves("Frase de prueba para la red")
    return {"nombre": nombre, **{
        campo: criptografia.cargar_privada(claves[campo], "Frase de prueba para la red")
        for campo in ("privada_cifrado", "privada_firma")
    }}


class PruebasRed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ana, cls.luis = sesion("ana"), sesion("luis")

    def canales(self):
        # TCP real sobre loopback, con el mismo transporte usado en Wi-Fi.
        servidor = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(servidor.close)
        cliente = socket.create_connection(servidor.getsockname(), timeout=2)
        remoto, _ = servidor.accept()
        a, b = Canal(cliente, self.ana, True), Canal(remoto, self.luis, False)
        self.addCleanup(a.cerrar)
        self.addCleanup(b.cerrar)
        with ThreadPoolExecutor(2) as tareas:
            fa, fb = tareas.submit(a.identificar), tareas.submit(b.identificar)
            fa.result(5)
            fb.result(5)
        return a, b

    def aceptar(self, a, b):
        with ThreadPoolExecutor(2) as tareas:
            fa, fb = tareas.submit(a.confirmar, True), tareas.submit(b.confirmar, True)
            fa.result(5)
            fb.result(5)

    def test_replay_y_firma_de_red_modificada_rechazados(self):
        a, b = self.canales()
        self.aceptar(a, b)
        a.enviar("recibo", "id")
        self.assertEqual(b.recibir(), ("recibo", "id"))
        a._envios = 0
        a.enviar("recibo", "id")
        with self.assertRaises(ErrorBlueCrypt):
            b.recibir()
        enviar_paquete(a.socket, {"datos": {"tipo": "recibo", "sesion": a.id_sesion,
                                          "secuencia": 1, "contenido": "id"},
                                 "firma": "invalida"})
        with self.assertRaises(ErrorBlueCrypt):
            b.recibir()


class PruebasHueco(unittest.TestCase):
    """Una solicitud entrante sin aceptar no debe bloquear el nodo."""

    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.nodo = Nodo(sesion("ana"), Path(temporal.name) / "b.db", interfaz="127.0.0.1")
        self.addCleanup(self.nodo.cerrar)

    def ocupar(self):
        # Un equipo cualquiera abre TCP y se queda callado ocupando el hueco.
        intruso = socket.create_connection(("127.0.0.1", self.nodo.puerto))
        self.addCleanup(intruso.close)
        limite = time.monotonic() + 3
        while self.nodo._actual is None and time.monotonic() < limite:
            time.sleep(0.02)
        self.assertIsNotNone(self.nodo._actual)
        return self.nodo._actual

    def test_conectar_cancela_la_solicitud_entrante_pendiente(self):
        ocupada = self.ocupar()
        self.nodo.conectar("127.0.0.1", 9)
        self.assertTrue(ocupada.cancelada)
        self.assertIsNot(self.nodo._actual, ocupada)

    def test_rechazar_bloquea_la_ip_durante_la_sesion(self):
        ocupada = self.ocupar()
        self.nodo.responder(ocupada.token, False)
        self.assertIn("127.0.0.1", self.nodo._bloqueadas)
        canal = socket.socket()
        self.assertIsNone(self.nodo._reservar(canal, "127.0.0.1", entrante=True))
