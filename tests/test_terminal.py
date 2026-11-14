"""Recorrido completo por los menús con una base temporal."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bluecrypt import terminal


class PruebasTerminal(unittest.TestCase):
    def ejecutar_menu(self, carpeta, entradas, contrasenas):
        salida = io.StringIO()
        with patch("sys.argv", ["bluecrypt", "--local", "--datos", str(carpeta), "--detalles"]):
            with patch("builtins.input", side_effect=entradas):
                with patch("getpass.getpass", side_effect=contrasenas):
                    with redirect_stdout(salida):
                        terminal.main()
        return salida.getvalue()

    def test_registro_envio_lectura_y_persistencia_desde_menus(self):
        with tempfile.TemporaryDirectory() as temporal:
            carpeta = Path(temporal) / "datos"
            texto = "Hola Luis, mañana revisamos BlueCrypt."
            password_ana = "Frase de Ana para la prueba 2026"
            password_luis = "Frase de Luis para la prueba 2026"
            salida = self.ejecutar_menu(
                carpeta,
                ["1", "ana", "1", "luis", "2", "ana", "1", "2", "luis", texto,
                 "4", "1", "5", "2", "luis", "3", "1", "5", "3"],
                [password_ana, password_ana, password_luis, password_luis,
                 password_ana, password_luis],
            )
            self.assertEqual(salida.count("Usuario registrado."), 2)
            self.assertEqual(salida.count("Firma e integridad verificadas."), 2)
            self.assertEqual(salida.count(texto), 2)
            self.assertIn("AES-256-GCM", salida)
            self.assertNotIn(password_ana, salida)
            self.assertNotIn(password_luis, salida)
            self.assertNotIn(texto.encode(), (carpeta / "bluecrypt.db").read_bytes())

            # Una segunda ejecución abre el mismo archivo y conserva el mensaje.
            salida = self.ejecutar_menu(
                carpeta, ["2", "luis", "3", "1", "5", "3"], [password_luis]
            )
            self.assertIn(texto, salida)
            self.assertIn("Firma e integridad verificadas.", salida)

    def test_entradas_invalidas_y_contrasenas_distintas_no_cierran_menu(self):
        with tempfile.TemporaryDirectory() as temporal:
            salida = self.ejecutar_menu(
                Path(temporal) / "datos", ["9", "1", "ana", "3"],
                ["Primera frase de prueba", "Otra frase de prueba"],
            )
            self.assertIn("Elige una opción", salida)
            self.assertIn("Las contraseñas no coinciden", salida)
            self.assertIn("Hasta pronto", salida)

    def test_fin_de_entrada_sale_sin_traceback(self):
        with tempfile.TemporaryDirectory() as temporal:
            salida = io.StringIO()
            with patch("sys.argv", ["bluecrypt", "--datos", temporal]):
                with patch("builtins.input", side_effect=EOFError):
                    with redirect_stdout(salida):
                        terminal.main()
            self.assertIn("Salida solicitada", salida.getvalue())

    def test_mensaje_no_puede_controlar_terminal(self):
        visible = terminal.texto_visible("Hola\x1b[2J\x07\r\u202e mundo\nsegunda línea")
        self.assertNotIn("\x1b", visible)
        self.assertNotIn("\x07", visible)
        self.assertNotIn("\r", visible)
        self.assertNotIn("\u202e", visible)
        self.assertIn("\nsegunda línea", visible)


if __name__ == "__main__":
    unittest.main()
