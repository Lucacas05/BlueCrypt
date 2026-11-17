import socket
import unittest
from concurrent.futures import ThreadPoolExecutor

from bluecrypt import criptografia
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
