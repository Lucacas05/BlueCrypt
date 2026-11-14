import socket
import threading
import unittest
from unittest.mock import patch

from zeroconf import ServiceInfo

from bluecrypt.descubrimiento import Descubrimiento, TIPO, direcciones_locales
from bluecrypt.errores import ErrorBlueCrypt


class PruebasDescubrimiento(unittest.TestCase):
    def setUp(self):
        # Prueba del tratamiento de anuncios; sin depender del multicast del router.
        self.busqueda = object.__new__(Descubrimiento)
        self.busqueda._huella = "a" * 64
        self.busqueda._usuarios = {}
        self.busqueda._bloqueo = threading.Lock()

    def anuncio(self, **propiedades):
        return ServiceInfo(TIPO, "prueba." + TIPO, port=43123,
                           addresses=[socket.inet_aton("192.168.1.20")],
                           properties={"version": "1", "nombre": "ana",
                                       "huella": "b" * 64, **propiedades})

    def test_solo_anuncios_validos_y_no_la_propia_identidad(self):
        self.assertEqual(self.busqueda._candidato(self.anuncio())["nombre"], "ana")
        for propiedades in ({"nombre": "\x1b[2J"}, {"version": "99"},
                            {"huella": "a" * 64}, {"huella": "invalida"},
                            {"nombre": None}, {"huella": None}):
            self.assertIsNone(self.busqueda._candidato(self.anuncio(**propiedades)))

    def test_lista_y_retirada_de_anuncio(self):
        self.busqueda._usuarios["servicio"] = self.busqueda._candidato(self.anuncio())
        self.assertEqual(len(self.busqueda.usuarios()), 1)
        self.busqueda.remove_service(None, TIPO, "servicio")
        self.assertEqual(self.busqueda.usuarios(), [])

    def test_interfaz_explicita_y_ausencia_de_red(self):
        self.assertEqual(direcciones_locales("127.0.0.1"), ["127.0.0.1"])
        with self.assertRaises(ErrorBlueCrypt):
            direcciones_locales("no-es-ip")
        with patch("ifaddr.get_adapters", return_value=[]):
            with self.assertRaises(ErrorBlueCrypt):
                direcciones_locales()
