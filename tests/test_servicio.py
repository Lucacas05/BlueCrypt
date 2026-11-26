"""Pruebas de registro, sesiones y almacenamiento de usuarios."""

from pathlib import Path
import tempfile
import unittest

from unittest import mock

from cryptography.hazmat.primitives import serialization

from bluecrypt import criptografia, servicio
from bluecrypt.errores import ErrorBlueCrypt


CONTRASENAS = {
    "ana": "Frase de Ana para BlueCrypt 2026",
    "luis": "Frase de Luis para BlueCrypt 2026",
}


class CasoConBaseTemporal(unittest.TestCase):
    """Crea una carpeta y una base nuevas para cada prueba."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.carpeta = Path(self.temporal.name) / "datos"
        self.ruta = self.carpeta / "bluecrypt.db"
        self.conexion = servicio.abrir_base(self.ruta)
        self.addCleanup(self.conexion.close)

    def registrar(self, nombre):
        servicio.registrar_usuario(
            self.conexion, nombre, CONTRASENAS[nombre]
        )

    def iniciar(self, nombre):
        return servicio.iniciar_sesion(
            self.conexion, nombre, CONTRASENAS[nombre]
        )


class PruebasRegistro(CasoConBaseTemporal):
    def test_registrar_normaliza_nombre_y_guarda_claves_protegidas(self):
        servicio.registrar_usuario(
            self.conexion, "  Ana_01  ", CONTRASENAS["ana"]
        )

        self.assertEqual(self.conexion.execute("SELECT nombre FROM usuarios").fetchone()[0], "ana_01")
        fila = self.conexion.execute(
            "SELECT * FROM usuarios WHERE nombre = ?", ("ana_01",)
        ).fetchone()
        self.assertIsNotNone(fila)
        self.assertIsInstance(fila["hash_contrasena"], bytes)
        self.assertNotEqual(
            fila["hash_contrasena"], CONTRASENAS["ana"].encode("utf-8")
        )
        self.assertTrue(
            fila["privada_cifrado"].startswith(
                b"BlueCrypt/privada/v1\x00"
            )
        )
        self.assertTrue(
            fila["privada_firma"].startswith(
                b"BlueCrypt/privada/v1\x00"
            )
        )
        self.assertTrue(
            fila["publica_cifrado"].startswith(b"-----BEGIN PUBLIC KEY-----")
        )
        self.assertTrue(
            fila["publica_firma"].startswith(b"-----BEGIN PUBLIC KEY-----")
        )
        self.assertNotEqual(fila["publica_cifrado"], fila["publica_firma"])
        for campo in (
            "privada_cifrado",
            "publica_cifrado",
            "privada_firma",
            "publica_firma",
        ):
            self.assertNotIn(CONTRASENAS["ana"].encode("utf-8"), fila[campo])

        sesion = servicio.iniciar_sesion(
            self.conexion, "ANA_01", CONTRASENAS["ana"]
        )
        self.assertEqual(sesion["nombre"], "ana_01")


class PruebasSesion(CasoConBaseTemporal):
    def test_iniciar_sesion_falla_con_un_mensaje_generico(self):
        self.registrar("ana")

        with self.assertRaises(ErrorBlueCrypt) as error_clave:
            servicio.iniciar_sesion(
                self.conexion, "ana", "Frase equivocada de prueba"
            )
        with self.assertRaises(ErrorBlueCrypt) as error_usuario:
            servicio.iniciar_sesion(
                self.conexion, "nadie", CONTRASENAS["ana"]
            )
        with self.assertRaises(ErrorBlueCrypt) as error_nombre:
            servicio.iniciar_sesion(
                self.conexion, "ana!", CONTRASENAS["ana"]
            )

        mensaje = "Usuario o contraseña incorrectos."
        self.assertEqual(str(error_clave.exception), mensaje)
        self.assertEqual(str(error_usuario.exception), mensaje)
        self.assertEqual(str(error_nombre.exception), mensaje)

    def test_usuario_inexistente_tambien_ejecuta_bcrypt(self):
        with mock.patch.object(
            criptografia.bcrypt, "checkpw", wraps=criptografia.bcrypt.checkpw
        ) as checkpw:
            for nombre in ("nadie", "ana!"):
                with self.assertRaises(ErrorBlueCrypt):
                    servicio.iniciar_sesion(self.conexion, nombre, CONTRASENAS["ana"])
        self.assertEqual(checkpw.call_count, 2)

    def test_privadas_antiguas_en_pem_se_migran_al_iniciar_sesion(self):
        self.registrar("ana")
        sesion = self.iniciar("ana")
        antiguas = [
            sesion[campo].private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(CONTRASENAS["ana"].encode()),
            )
            for campo in ("privada_cifrado", "privada_firma")
        ]
        with self.conexion:
            self.conexion.execute(
                "UPDATE usuarios SET privada_cifrado = ?, privada_firma = ?",
                antiguas,
            )
        self.iniciar("ana")
        fila = self.conexion.execute("SELECT * FROM usuarios").fetchone()
        for campo in ("privada_cifrado", "privada_firma"):
            self.assertTrue(fila[campo].startswith(b"BlueCrypt/privada/v1\x00"))
        self.assertEqual(self.iniciar("ana")["nombre"], "ana")

    def test_privada_manipulada_no_se_desbloquea(self):
        self.registrar("ana")
        fila = self.conexion.execute("SELECT privada_firma FROM usuarios").fetchone()
        dañada = bytearray(fila[0])
        dañada[-1] ^= 1
        with self.assertRaises(ErrorBlueCrypt):
            criptografia.cargar_privada(bytes(dañada), CONTRASENAS["ana"])

    def test_cuenta_persiste_tras_reabrir_la_base(self):
        self.registrar("ana")
        self.conexion.close()
        self.conexion = servicio.abrir_base(self.ruta)
        self.addCleanup(self.conexion.close)

        sesion = self.iniciar("ana")
        self.assertEqual(sesion["nombre"], "ana")
        servicio.cerrar_sesion(sesion)
        self.assertEqual(sesion, {})

    def test_base_nueva_no_crea_mensajeria_local_antigua(self):
        tablas = {
            fila[0] for fila in self.conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        self.assertEqual(tablas, {"usuarios"})

    def test_abrir_base_no_borra_tablas_antiguas(self):
        with self.conexion:
            self.conexion.execute("CREATE TABLE mensajes (texto TEXT)")
            self.conexion.execute("INSERT INTO mensajes VALUES ('dato antiguo')")
        self.conexion.close()
        self.conexion = servicio.abrir_base(self.ruta)
        self.addCleanup(self.conexion.close)
        self.assertEqual(
            self.conexion.execute("SELECT texto FROM mensajes").fetchone()[0],
            "dato antiguo",
        )


if __name__ == "__main__":
    unittest.main()
