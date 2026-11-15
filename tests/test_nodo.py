import queue
import tempfile
import time
import unittest
from pathlib import Path

from bluecrypt import contactos, servicio
from bluecrypt.errores import ErrorBlueCrypt
from bluecrypt.nodo import Nodo


class PruebasNodo(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.nodos, self.rutas, self.sesiones = [], [], []
        for nombre in ("ana", "luis"):
            ruta = Path(self.temporal.name) / nombre / "base.db"
            base = servicio.abrir_base(ruta)
            servicio.registrar_usuario(base, nombre, "Frase de pruebas para ambos Mac")
            sesion = servicio.iniciar_sesion(base, nombre, "Frase de pruebas para ambos Mac")
            base.close()
            nodo = Nodo(sesion, ruta, interfaz="127.0.0.1", descubrir=False)
            self.addCleanup(nodo.cerrar)
            self.nodos.append(nodo)
            self.rutas.append(ruta)
            self.sesiones.append(sesion)

    def evento(self, nodo, tipo):
        limite = time.monotonic() + 6
        while time.monotonic() < limite:
            try:
                evento = nodo.eventos.get(timeout=0.2)
            except queue.Empty:
                continue
            if evento["tipo"] == tipo:
                return evento
            if evento["tipo"] == "fin" and tipo != "fin":
                self.fail(evento["motivo"])
        self.fail(f"No llegó el evento {tipo}")

    def conectar(self, conocida=False):
        a, b = self.nodos
        a.conectar("127.0.0.1", b.puerto)
        for nodo in (a, b):
            solicitud = self.evento(nodo, "solicitud")
            self.assertEqual(solicitud["conocida"], conocida)
            nodo.responder(solicitud["token"], True)
        for nodo in (a, b):
            self.evento(nodo, "conectado")

    def test_dos_mac_bidireccional_aceptacion_historial_y_una_conversacion(self):
        self.conectar()
        a, b = self.nodos
        with self.assertRaises(ErrorBlueCrypt):
            a.conectar("127.0.0.1", b.puerto)
        with self.assertRaises(ErrorBlueCrypt):
            a.enviar("No debe enviarse a otra conversación", token_esperado="sesion-anterior")
        identificador = a.enviar("Hola desde el primer Mac")
        enviado = self.evento(a, "enviado")
        recibido = self.evento(b, "mensaje")
        self.assertEqual(recibido["texto"], "Hola desde el primer Mac")
        self.assertEqual(enviado["cifrado"], recibido["cifrado"])
        self.assertEqual(recibido["id"], identificador)
        self.assertNotIn("Hola desde el primer Mac", recibido["cifrado"])
        self.assertEqual(self.evento(a, "entregado")["id"], identificador)
        b.enviar("Respuesta desde el segundo Mac")
        self.assertEqual(self.evento(a, "mensaje")["texto"], "Respuesta desde el segundo Mac")
        self.evento(b, "entregado")
        for ruta, sesion in zip(self.rutas, self.sesiones):
            base = servicio.abrir_base(ruta)
            self.assertEqual(len(contactos.historial(base, sesion)), 2)
            base.close()
        a.desconectar()
        self.evento(b, "fin")
        self.evento(a, "fin")
        self.conectar(conocida=True)
        a.enviar("Reconexión con el contacto verificado")
        self.assertEqual(self.evento(b, "mensaje")["texto"],
                         "Reconexión con el contacto verificado")
        self.evento(a, "entregado")

    def test_clave_cambiada_bloqueada_antes_de_pedir_aceptacion(self):
        a, b = self.nodos
        identidad = dict(b.identidad)
        identidad["publica_firma"] = a.identidad["publica_firma"]
        base = servicio.abrir_base(self.rutas[0])
        contactos.preparar(base)
        contactos.confiar(base, "ana", identidad)
        base.close()
        a.conectar("127.0.0.1", b.puerto)
        self.assertIn("ha cambiado", self.evento(a, "fin")["motivo"])

    def test_anuncio_suplantado_no_se_acepta(self):
        a, b = self.nodos
        a.conectar("127.0.0.1", b.puerto, huella_esperada="otra huella")
        self.assertIn("no coincide", self.evento(a, "fin")["motivo"])

    def test_rechazo_no_guarda_contacto_ni_permite_mensajes(self):
        a, b = self.nodos
        a.conectar("127.0.0.1", b.puerto)
        sa = self.evento(a, "solicitud")
        sb = self.evento(b, "solicitud")
        a.responder(sa["token"], True)
        b.responder(sb["token"], False)
        self.evento(a, "fin")
        with self.assertRaises(ErrorBlueCrypt):
            a.enviar("No debe enviarse")
        base = servicio.abrir_base(self.rutas[0])
        self.assertEqual(base.execute("SELECT count(*) FROM contactos_red").fetchone()[0], 0)
        base.close()
