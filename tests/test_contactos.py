import tempfile
import unittest
from pathlib import Path

from bluecrypt import contactos, servicio
from bluecrypt.errores import ErrorBlueCrypt


class PruebasContactos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporal = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporal.cleanup)
        cls.bases, cls.sesiones = [], []
        for nombre in ("ana", "luis"):
            base = servicio.abrir_base(Path(cls.temporal.name) / nombre / "base.db")
            cls.addClassCleanup(base.close)
            contactos.preparar(base)
            servicio.registrar_usuario(base, nombre, "Frase larga de pruebas 2026")
            cls.bases.append(base)
            cls.sesiones.append(servicio.iniciar_sesion(base, nombre, "Frase larga de pruebas 2026"))

    def test_cambio_de_clave_bloqueado_y_contacto_sin_privadas(self):
        identidad = contactos.identidad_local(self.sesiones[1])
        contactos.confiar(self.bases[0], "ana", identidad)
        cambiada = dict(identidad)
        cambiada["publica_firma"] = contactos.identidad_local(self.sesiones[0])["publica_firma"]
        with self.assertRaises(ErrorBlueCrypt):
            contactos.confiar(self.bases[0], "ana", cambiada)
        self.assertNotEqual(contactos.huella(identidad), contactos.huella(cambiada))
        with self.assertRaises(ErrorBlueCrypt):
            contactos.validar_identidad({**identidad, "privada_firma": "secreto"})
