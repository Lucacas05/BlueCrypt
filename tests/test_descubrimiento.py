import socket
import threading
import unittest

from zeroconf import ServiceInfo

from bluecrypt.descubrimiento import Descubrimiento, TIPO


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

    def test_lista_y_retirada_de_anuncio(self):
        self.busqueda._usuarios["servicio"] = self.busqueda._candidato(self.anuncio())
        self.assertEqual(len(self.busqueda.usuarios()), 1)
        self.busqueda.remove_service(None, TIPO, "servicio")
        self.assertEqual(self.busqueda.usuarios(), [])
