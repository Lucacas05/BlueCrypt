from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bluecrypt.escritorio import argumentos, carpeta_datos


class PruebasAplicacionMac(unittest.TestCase):
    def test_guarda_los_datos_fuera_de_la_aplicacion(self):
        with tempfile.TemporaryDirectory() as temporal, patch("pathlib.Path.home", return_value=Path(temporal)):
            esperado = Path(temporal) / "Library" / "Application Support" / "BlueCrypt"
            self.assertEqual(carpeta_datos(), esperado)
            self.assertEqual(argumentos([]).datos, esperado)
            self.assertFalse(esperado.exists())

    def test_permite_un_perfil_independiente_para_pruebas(self):
        args = argumentos(["--datos", "/tmp/bluecrypt-prueba", "--puerto", "43123",
                           "--interfaz", "127.0.0.1", "--sin-descubrimiento"])
        self.assertEqual(args.datos, Path("/tmp/bluecrypt-prueba"))
        self.assertEqual(args.puerto, 43123)
        self.assertEqual(args.interfaz, "127.0.0.1")
        self.assertTrue(args.sin_descubrimiento)
