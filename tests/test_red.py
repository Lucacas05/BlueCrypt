import socket
import struct
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from bluecrypt import contactos, criptografia
from bluecrypt.errores import ErrorBlueCrypt
from bluecrypt.red import Canal, MAX_PAQUETE, enviar_paquete, recibir_paquete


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

    def test_tcp_bidireccional_cifrado_y_firmado(self):
        a, b = self.canales()
        self.aceptar(a, b)
        self.assertEqual(a.id_sesion, b.id_sesion)
        for emisor, receptor, texto in ((a, b, "Hola desde Ana"), (b, a, "Hola desde Luis")):
            sobre = contactos.crear_mensaje(emisor.sesion, emisor.remota, texto)
            emisor.enviar("mensaje", sobre)
            tipo, recibido = receptor.recibir()
            self.assertEqual(tipo, "mensaje")
            self.assertEqual(contactos.abrir_mensaje(receptor.sesion, receptor.remota, recibido, True), texto)

    def test_rechazo_impide_conversacion(self):
        a, b = self.canales()
        with self.assertRaises(ErrorBlueCrypt):
            a.confirmar(False)
        with self.assertRaises(ErrorBlueCrypt):
            b.confirmar(True)
        with self.assertRaises(ErrorBlueCrypt):
            b.enviar("mensaje", {})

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

    def test_sesion_anterior_rechazada(self):
        a, b = self.canales()
        self.aceptar(a, b)
        a.id_sesion = "0" * 64
        a.enviar("mensaje", {})
        with self.assertRaises(ErrorBlueCrypt):
            b.recibir()

    def test_tramas_fragmentadas_y_limite_antes_de_reservar(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        b.settimeout(0.1)
        cuerpo = b'{"texto":"hola"}'
        trama = struct.pack("!I", len(cuerpo)) + cuerpo
        def fragmentar():
            for byte in trama:
                a.sendall(bytes([byte]))
        hilo = threading.Thread(target=fragmentar)
        hilo.start()
        self.assertEqual(recibir_paquete(b), {"texto": "hola"})
        hilo.join()
        a.sendall(struct.pack("!I", MAX_PAQUETE + 1))
        with self.assertRaises(ErrorBlueCrypt):
            recibir_paquete(b)

    def test_json_duplicado_y_cierre_incompleto_rechazados(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        cuerpo = b'{"tipo":1,"tipo":2}'
        a.sendall(struct.pack("!I", len(cuerpo)) + cuerpo)
        with self.assertRaises(ErrorBlueCrypt):
            recibir_paquete(b)
        a.sendall(b"\x00\x00")
        a.close()
        with self.assertRaises(EOFError):
            recibir_paquete(b)
