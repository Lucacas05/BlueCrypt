from pathlib import Path
import tempfile
import os
import unittest
from unittest.mock import patch

from bluecrypt.escritorio import argumentos, carpeta_datos


class PruebasAplicacionEscritorio(unittest.TestCase):
    def test_guarda_los_datos_fuera_de_la_aplicacion(self):
        with tempfile.TemporaryDirectory() as temporal, patch("pathlib.Path.home", return_value=Path(temporal)), \
                patch("bluecrypt.escritorio.sys.platform", "darwin"):
            esperado = Path(temporal) / "Library" / "Application Support" / "BlueCrypt"
            self.assertEqual(carpeta_datos(), esperado)
            self.assertEqual(argumentos([]).datos, esperado)
            self.assertFalse(esperado.exists())

    def test_windows_utiliza_localappdata_sin_depender_del_directorio_actual(self):
        with tempfile.TemporaryDirectory() as temporal, \
                patch("bluecrypt.escritorio.sys.platform", "win32"), \
                patch.dict(os.environ, {"LOCALAPPDATA": temporal}):
            esperado = Path(temporal) / "BlueCrypt"
            self.assertEqual(carpeta_datos(), esperado)
            self.assertEqual(argumentos([]).datos, esperado)
            self.assertFalse(esperado.exists())

    def test_windows_tiene_una_ruta_por_defecto_sin_localappdata(self):
        with tempfile.TemporaryDirectory() as temporal, \
                patch("bluecrypt.escritorio.sys.platform", "win32"), \
                patch("pathlib.Path.home", return_value=Path(temporal)), \
                patch.dict(os.environ):
            os.environ.pop("LOCALAPPDATA", None)
            self.assertEqual(carpeta_datos(), Path(temporal) / "AppData" / "Local" / "BlueCrypt")

    def test_linux_respeta_la_carpeta_de_datos_del_usuario(self):
        with tempfile.TemporaryDirectory() as temporal, \
                patch("bluecrypt.escritorio.sys.platform", "linux"), \
                patch.dict(os.environ, {"XDG_DATA_HOME": temporal}):
            self.assertEqual(carpeta_datos(), Path(temporal) / "BlueCrypt")

    def test_permite_un_perfil_independiente_para_pruebas(self):
        args = argumentos(["--datos", "/tmp/bluecrypt-prueba", "--puerto", "43123",
                           "--interfaz", "127.0.0.1", "--sin-descubrimiento"])
        self.assertEqual(args.datos, Path("/tmp/bluecrypt-prueba"))
        self.assertEqual(args.puerto, 43123)
        self.assertEqual(args.interfaz, "127.0.0.1")
        self.assertTrue(args.sin_descubrimiento)
