import queue
import unittest
from unittest.mock import Mock

from bluecrypt import contactos
from bluecrypt.errores import ErrorBlueCrypt
from bluecrypt.terminal_red import InterfazRed
from tests.test_red import sesion


class PruebasInterfazRed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.identidad = contactos.identidad_local(sesion("luis"))

    def setUp(self):
        self.nodo = Mock()
        self.nodo.eventos = queue.Queue()
        self.nodo.identidad = contactos.identidad_local(sesion("ana"))
        self.salida = []
        self.interfaz = InterfazRed(self.nodo, None, {"nombre": "ana"}, self.salida.append)

    def test_lista_conectar_y_aceptacion_con_huella_explicita(self):
        self.nodo.usuarios.return_value = [{"nombre": "luis", "huella": "huella",
                                           "direcciones": ["192.168.1.20"], "puerto": 43123}]
        self.interfaz.comando("/usuarios")
        self.interfaz.comando("/conectar 1")
        self.nodo.conectar.assert_called_once_with("192.168.1.20", 43123, "huella")
        self.nodo.eventos.put({"tipo": "solicitud", "token": "solicitud",
                               "identidad": self.identidad, "conocida": False})
        self.interfaz.eventos()
        self.assertIn("Tu huella: " + contactos.huella(self.nodo.identidad), self.salida)
        self.assertIn("Huella del contacto: " + contactos.huella(self.identidad), self.salida)
        with self.assertRaises(ErrorBlueCrypt):
            self.interfaz.comando("/aceptar")
        self.nodo.responder.assert_not_called()
        self.interfaz.comando("/aceptar VERIFICADA")
        self.nodo.responder.assert_called_once_with("solicitud", True)

    def test_mensaje_salida_y_comandos_invalidos(self):
        self.nodo.enviar.return_value = "a" * 32
        self.interfaz.comando("Hola, Luis")
        self.nodo.enviar.assert_called_once_with("Hola, Luis")
        self.assertTrue(any("esperando confirmación" in linea for linea in self.salida))
        for comando in ("/conectar 0", "/conectar texto", "/ip 127.0.0.1 mal", "/rechazar", "/otro"):
            with self.assertRaises(ErrorBlueCrypt):
                self.interfaz.comando(comando)
        self.assertFalse(self.interfaz.comando("/salir"))

    def test_solicitud_caducada_y_recepcion(self):
        self.interfaz.solicitud = {"token": "antigua"}
        self.nodo.eventos.put({"tipo": "fin", "token": "antigua", "motivo": "Caducada"})
        self.nodo.eventos.put({"tipo": "mensaje", "nombre": "luis", "texto": "Hola Ana"})
        self.interfaz.eventos()
        self.assertIsNone(self.interfaz.solicitud)
        self.assertTrue(any("Hola Ana" in linea for linea in self.salida))
        self.assertTrue(any("integridad verificadas" in linea for linea in self.salida))
