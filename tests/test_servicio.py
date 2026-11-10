"""Pruebas de usuarios, sesiones, mensajes y almacenamiento de BlueCrypt."""

import base64
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch

from bluecrypt import criptografia, servicio
from bluecrypt.errores import ErrorBlueCrypt


CONTRASENAS = {
    "ana": "Frase de Ana para BlueCrypt 2026",
    "luis": "Frase de Luis para BlueCrypt 2026",
    "carla": "Frase de Carla para BlueCrypt 2026",
}


def alterar_un_byte_en_base64(valor):
    datos = bytearray(base64.b64decode(valor, validate=True))
    datos[0] ^= 1
    return base64.b64encode(bytes(datos)).decode("ascii")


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


class PruebasAlmacen(CasoConBaseTemporal):
    def test_abrir_base_configura_esquema_y_claves_foraneas(self):
        self.assertIs(self.conexion.row_factory, sqlite3.Row)
        self.assertEqual(
            self.conexion.execute("PRAGMA foreign_keys").fetchone()[0], 1
        )

        columnas_usuarios = [
            fila["name"]
            for fila in self.conexion.execute("PRAGMA table_info(usuarios)")
        ]
        self.assertEqual(
            columnas_usuarios,
            [
                "nombre",
                "hash_contrasena",
                "privada_cifrado",
                "publica_cifrado",
                "privada_firma",
                "publica_firma",
            ],
        )
        columnas_mensajes = [
            fila["name"]
            for fila in self.conexion.execute("PRAGMA table_info(mensajes)")
        ]
        self.assertEqual(
            columnas_mensajes, ["id", "emisor", "receptor", "fecha", "sobre"]
        )

        # La clave foránea impide guardar mensajes de usuarios inexistentes.
        with self.assertRaises(sqlite3.IntegrityError):
            with self.conexion:
                self.conexion.execute(
                    """
                    INSERT INTO mensajes (id, emisor, receptor, fecha, sobre)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    ("0" * 32, "nadie", "tampoco", "2026-01-01", "{}"),
                )

    @unittest.skipUnless(os.name == "posix", "Permisos POSIX")
    def test_abrir_base_crea_carpeta_y_archivo_privados_sin_tocar_antepasados(
        self,
    ):
        padre = Path(self.temporal.name) / "proyecto"
        padre.mkdir()
        os.chmod(padre, 0o750)
        carpeta = padre / "datos"
        ruta = carpeta / "bluecrypt.db"

        conexion = servicio.abrir_base(ruta)
        self.addCleanup(conexion.close)

        self.assertEqual(stat.S_IMODE(padre.stat().st_mode), 0o750)
        self.assertEqual(stat.S_IMODE(carpeta.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(ruta.stat().st_mode), 0o600)

    @unittest.skipUnless(os.name == "posix", "Permisos POSIX")
    def test_abrir_base_protege_archivo_y_conserva_permisos_de_carpeta_existente(self):
        carpeta = Path(self.temporal.name) / "otra"
        carpeta.mkdir()
        os.chmod(carpeta, 0o755)
        ruta = carpeta / "existente.db"
        ruta.touch()
        os.chmod(ruta, 0o644)

        conexion = servicio.abrir_base(ruta)
        self.addCleanup(conexion.close)

        self.assertEqual(stat.S_IMODE(carpeta.stat().st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(ruta.stat().st_mode), 0o600)

    @unittest.skipUnless(os.name == "posix", "Enlaces simbólicos POSIX")
    def test_abrir_base_rechaza_carpeta_enlazada_sin_modificar_destino(self):
        destino = Path(self.temporal.name) / "compartida"
        destino.mkdir()
        os.chmod(destino, 0o755)
        enlace = Path(self.temporal.name) / "enlace"
        enlace.symlink_to(destino, target_is_directory=True)

        with self.assertRaises(ErrorBlueCrypt):
            servicio.abrir_base(enlace / "bluecrypt.db")
        self.assertEqual(stat.S_IMODE(destino.stat().st_mode), 0o755)
        self.assertFalse((destino / "bluecrypt.db").exists())

    @unittest.skipUnless(os.name == "posix", "Enlaces simbólicos POSIX")
    def test_abrir_base_rechaza_un_enlace_simbolico(self):
        enlace = Path(self.temporal.name) / "enlace.db"
        enlace.symlink_to(self.ruta)

        with self.assertRaises(ErrorBlueCrypt):
            servicio.abrir_base(enlace)
        self.assertTrue(enlace.is_symlink())
        self.assertTrue(self.ruta.is_file())


class PruebasRegistro(CasoConBaseTemporal):
    def test_registrar_normaliza_nombre_y_guarda_claves_protegidas(self):
        servicio.registrar_usuario(
            self.conexion, "  Ana_01  ", CONTRASENAS["ana"]
        )

        self.assertEqual(servicio.listar_usuarios(self.conexion), ["ana_01"])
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
                b"-----BEGIN ENCRYPTED PRIVATE KEY-----"
            )
        )
        self.assertTrue(
            fila["privada_firma"].startswith(
                b"-----BEGIN ENCRYPTED PRIVATE KEY-----"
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

    def test_registrar_rechaza_nombre_duplicado_sin_alterar_la_base(self):
        self.registrar("ana")

        with self.assertRaises(ErrorBlueCrypt):
            servicio.registrar_usuario(
                self.conexion, "  ANA  ", "Otra frase distinta de 2026"
            )
        self.assertEqual(servicio.listar_usuarios(self.conexion), ["ana"])

    def test_registrar_rechaza_nombres_fuera_del_patron(self):
        nombres_invalidos = [
            "",
            "   ",
            "ab",
            "a" * 31,
            "ana-b",
            "ana ana",
            "ana!",
            "josé",
            "A" * 31,
            None,
        ]
        for nombre in nombres_invalidos:
            with self.subTest(nombre=nombre):
                with self.assertRaises(ErrorBlueCrypt):
                    servicio.registrar_usuario(
                        self.conexion, nombre, CONTRASENAS["ana"]
                    )
        self.assertEqual(servicio.listar_usuarios(self.conexion), [])

    def test_registrar_rechaza_contrasenas_fuera_de_limites(self):
        contrasenas_invalidas = [
            "",
            "corta",
            "x" * 11,
            "x" * 73,
            "ñ" * 37,  # 74 bytes UTF-8
            "\ud800" * 6,  # No se puede codificar como UTF-8.
        ]
        for contrasena in contrasenas_invalidas:
            with self.subTest(longitud=len(contrasena)):
                with self.assertRaises(ErrorBlueCrypt):
                    servicio.registrar_usuario(
                        self.conexion, "ana", contrasena
                    )
        self.assertEqual(servicio.listar_usuarios(self.conexion), [])

    def test_registrar_acepta_contrasenas_de_12_y_72_bytes_utf8(self):
        servicio.registrar_usuario(self.conexion, "ines", "ñ" * 6)
        servicio.registrar_usuario(self.conexion, "maximo", "x" * 72)

        self.assertEqual(
            servicio.iniciar_sesion(self.conexion, "ines", "ñ" * 6)["nombre"],
            "ines",
        )
        self.assertEqual(
            servicio.iniciar_sesion(self.conexion, "maximo", "x" * 72)["nombre"],
            "maximo",
        )

    def test_contrasena_con_espacios_no_se_recorta(self):
        contrasena = "  frase con espacios  "
        servicio.registrar_usuario(self.conexion, "ana", contrasena)

        sesion = servicio.iniciar_sesion(self.conexion, "ana", contrasena)
        self.assertEqual(sesion["nombre"], "ana")
        with self.assertRaises(ErrorBlueCrypt):
            servicio.iniciar_sesion(self.conexion, "ana", contrasena.strip())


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

    def test_iniciar_sesion_desbloquea_claves_y_no_guarda_contrasena(self):
        self.registrar("ana")
        sesion = self.iniciar("ana")

        self.assertEqual(
            set(sesion), {"nombre", "privada_cifrado", "privada_firma"}
        )
        self.assertNotIn("contrasena", sesion)
        self.assertTrue(hasattr(sesion["privada_cifrado"], "private_bytes"))
        self.assertTrue(hasattr(sesion["privada_firma"], "private_bytes"))
        self.assertIsNot(
            sesion["privada_cifrado"], sesion["privada_firma"]
        )

    def test_cerrar_sesion_limpia_el_diccionario_y_bloquea_operaciones(self):
        self.registrar("ana")
        sesion = self.iniciar("ana")

        servicio.cerrar_sesion(sesion)
        self.assertEqual(sesion, {})

        with self.assertRaises(ErrorBlueCrypt):
            servicio.listar_mensajes(self.conexion, sesion)
        with self.assertRaises(ErrorBlueCrypt):
            servicio.enviar_mensaje(
                self.conexion, sesion, "ana", "Mensaje sin sesión"
            )
        # Cerrar de nuevo no debe romper el cierre idempotente.
        servicio.cerrar_sesion(sesion)
        self.assertEqual(sesion, {})

    def test_usuarios_y_mensajes_persisten_tras_reconectar_la_base(self):
        self.registrar("luis")
        self.registrar("ana")
        self.assertEqual(
            servicio.listar_usuarios(self.conexion), ["ana", "luis"]
        )

        sesion_ana = self.iniciar("ana")
        texto = "Este mensaje debe sobrevivir a la reconexión."
        identificador = servicio.enviar_mensaje(
            self.conexion, sesion_ana, "luis", texto
        )
        servicio.cerrar_sesion(sesion_ana)

        self.conexion.close()
        self.conexion = servicio.abrir_base(self.ruta)
        self.addCleanup(self.conexion.close)
        self.assertEqual(
            servicio.listar_usuarios(self.conexion), ["ana", "luis"]
        )

        sesion_luis = self.iniciar("luis")
        resumenes = servicio.listar_mensajes(
            self.conexion, sesion_luis, "recibidos"
        )
        self.assertIn(identificador, [m["id"] for m in resumenes])
        leido = servicio.leer_mensaje(
            self.conexion, sesion_luis, identificador
        )
        self.assertEqual(leido["texto"], texto)

        sesion_ana = self.iniciar("ana")
        historial = servicio.listar_mensajes(
            self.conexion, sesion_ana, "historial"
        )
        self.assertIn(identificador, [m["id"] for m in historial])


class PruebasMensajes(unittest.TestCase):
    """Comparte usuarios y claves para no regenerar RSA en cada prueba."""

    @classmethod
    def setUpClass(cls):
        cls.temporal = tempfile.TemporaryDirectory()
        cls.carpeta = Path(cls.temporal.name) / "datos"
        cls.ruta = cls.carpeta / "bluecrypt.db"
        cls.conexion = servicio.abrir_base(cls.ruta)
        for nombre in ("ana", "luis", "carla"):
            servicio.registrar_usuario(
                cls.conexion, nombre, CONTRASENAS[nombre]
            )
        cls.sesiones = {
            nombre: servicio.iniciar_sesion(
                cls.conexion, nombre, CONTRASENAS[nombre]
            )
            for nombre in ("ana", "luis", "carla")
        }

    @classmethod
    def tearDownClass(cls):
        for sesion in cls.sesiones.values():
            servicio.cerrar_sesion(sesion)
        cls.conexion.close()
        cls.temporal.cleanup()

    def enviar(self, emisor, receptor, texto):
        return servicio.enviar_mensaje(
            self.conexion, self.sesiones[emisor], receptor, texto
        )

    def fila_mensaje(self, identificador):
        return self.conexion.execute(
            "SELECT id, emisor, receptor, fecha, sobre "
            "FROM mensajes WHERE id = ?",
            (identificador,),
        ).fetchone()

    def contar_mensaje(self, identificador):
        return self.conexion.execute(
            "SELECT COUNT(*) FROM mensajes WHERE id = ?", (identificador,)
        ).fetchone()[0]

    def leer_sobre(self, identificador):
        return json.loads(self.fila_mensaje(identificador)["sobre"])

    def publica_cifrado(self, nombre):
        return self.conexion.execute(
            "SELECT publica_cifrado FROM usuarios WHERE nombre = ?", (nombre,)
        ).fetchone()["publica_cifrado"]

    def crear_sobre(
        self,
        emisor,
        receptor,
        texto,
        privada_firma=None,
        publica_receptor=None,
    ):
        return criptografia.crear_sobre(
            emisor,
            receptor,
            texto,
            privada_firma or self.sesiones[emisor]["privada_firma"],
            self.publica_cifrado(emisor),
            publica_receptor or self.publica_cifrado(receptor),
        )

    def restaurar_sobre(self, identificador, serializado):
        with self.conexion:
            self.conexion.execute(
                "UPDATE mensajes SET sobre = ? WHERE id = ?",
                (serializado, identificador),
            )

    def alterar_sobre_guardado(self, identificador, cambio):
        original = self.fila_mensaje(identificador)["sobre"]
        sobre = json.loads(original)
        cambio(sobre)
        self.addCleanup(self.restaurar_sobre, identificador, original)
        with self.conexion:
            self.conexion.execute(
                "UPDATE mensajes SET sobre = ? WHERE id = ?",
                (
                    json.dumps(
                        sobre,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    identificador,
                ),
            )

    def restaurar_fecha(self, identificador, fecha):
        with self.conexion:
            self.conexion.execute(
                "UPDATE mensajes SET fecha = ? WHERE id = ?",
                (fecha, identificador),
            )

    def alterar_fecha_guardada(self, identificador):
        original = self.fila_mensaje(identificador)["fecha"]
        self.addCleanup(self.restaurar_fecha, identificador, original)
        with self.conexion:
            self.conexion.execute(
                "UPDATE mensajes SET fecha = ? WHERE id = ?",
                ("2000-01-01T00:00:00.000000+00:00", identificador),
            )

    def test_emisor_y_receptor_leen_pero_un_tercero_no(self):
        texto = "Mensaje privado de la prueba entre Ana y Luis 2026."
        identificador = self.enviar("ana", "luis", texto)

        self.assertRegex(identificador, r"^[0-9a-f]{32}$")
        self.assertEqual(
            servicio.leer_mensaje(
                self.conexion, self.sesiones["luis"], identificador
            )["texto"],
            texto,
        )
        self.assertEqual(
            servicio.leer_mensaje(
                self.conexion, self.sesiones["ana"], identificador
            )["texto"],
            texto,
        )

        with self.assertRaises(ErrorBlueCrypt):
            servicio.leer_mensaje(
                self.conexion, self.sesiones["carla"], identificador
            )
        recibidos_carla = servicio.listar_mensajes(
            self.conexion, self.sesiones["carla"], "recibidos"
        )
        self.assertNotIn(
            identificador, [mensaje["id"] for mensaje in recibidos_carla]
        )

        with self.assertRaises(ErrorBlueCrypt):
            servicio.leer_mensaje(
                self.conexion, self.sesiones["luis"], "f" * 32
            )
        with self.assertRaises(ErrorBlueCrypt):
            servicio.leer_mensaje(
                self.conexion, self.sesiones["luis"], "identificador-inválido"
            )

    def test_bandejas_separan_recibidos_e_historial_y_ordenan(self):
        id_ana_luis = self.enviar(
            "ana", "luis", "Mensaje uno de Ana para Luis."
        )
        id_luis_ana = self.enviar(
            "luis", "ana", "Mensaje dos de Luis para Ana."
        )

        recibidos_luis = servicio.listar_mensajes(
            self.conexion, self.sesiones["luis"], "recibidos"
        )
        recibidos_ana = servicio.listar_mensajes(
            self.conexion, self.sesiones["ana"], "recibidos"
        )
        historial_ana = servicio.listar_mensajes(
            self.conexion, self.sesiones["ana"], "historial"
        )

        ids_luis = [mensaje["id"] for mensaje in recibidos_luis]
        ids_ana = [mensaje["id"] for mensaje in recibidos_ana]
        ids_historial = [mensaje["id"] for mensaje in historial_ana]
        self.assertIn(id_ana_luis, ids_luis)
        self.assertNotIn(id_luis_ana, ids_luis)
        self.assertIn(id_luis_ana, ids_ana)
        self.assertNotIn(id_ana_luis, ids_ana)
        self.assertIn(id_ana_luis, ids_historial)
        self.assertIn(id_luis_ana, ids_historial)

        for mensajes in (recibidos_luis, recibidos_ana, historial_ana):
            for mensaje in mensajes:
                self.assertEqual(
                    set(mensaje), {"id", "emisor", "receptor", "fecha"}
                )
            pares = [(mensaje["fecha"], mensaje["id"]) for mensaje in mensajes]
            self.assertEqual(pares, sorted(pares))
        for mensaje in recibidos_luis:
            self.assertEqual(mensaje["receptor"], "luis")
        for mensaje in recibidos_ana:
            self.assertEqual(mensaje["receptor"], "ana")
        for mensaje in historial_ana:
            self.assertIn("ana", (mensaje["emisor"], mensaje["receptor"]))

        with patch("bluecrypt.servicio.criptografia.abrir_sobre") as abrir:
            servicio.listar_mensajes(
                self.conexion, self.sesiones["luis"], "recibidos"
            )
            abrir.assert_not_called()

    def test_autoenvio_es_visible_y_descifrable(self):
        texto = "Mensaje de Ana para sí misma."
        identificador = self.enviar("ana", "ana", texto)

        leido = servicio.leer_mensaje(
            self.conexion, self.sesiones["ana"], identificador
        )
        self.assertEqual(leido["texto"], texto)
        self.assertEqual(leido["emisor"], "ana")
        self.assertEqual(leido["receptor"], "ana")
        resumenes = servicio.listar_mensajes(
            self.conexion, self.sesiones["ana"], "recibidos"
        )
        self.assertIn(identificador, [m["id"] for m in resumenes])

    def test_envio_rechaza_destinatario_inexistente_y_bandeja_desconocida(self):
        with self.assertRaises(ErrorBlueCrypt):
            self.enviar("ana", "nadie", "Mensaje para un usuario inexistente.")
        with self.assertRaises(ErrorBlueCrypt):
            servicio.listar_mensajes(
                self.conexion, self.sesiones["ana"], "otra"
            )

    def test_texto_vacio_o_demasiado_largo_se_rechaza_sin_guardar(self):
        antes = self.conexion.execute(
            "SELECT COUNT(*) FROM mensajes"
        ).fetchone()[0]
        for texto in ("", "   \n\t  ", "x" * 10001):
            with self.subTest(longitud=len(texto)):
                with self.assertRaises(ErrorBlueCrypt):
                    self.enviar("ana", "luis", texto)
        despues = self.conexion.execute(
            "SELECT COUNT(*) FROM mensajes"
        ).fetchone()[0]
        self.assertEqual(antes, despues)

    def test_la_base_no_guarda_texto_ni_contrasena_en_claro(self):
        texto = "Contenido confidencial que no debe aparecer en el archivo."
        self.enviar("ana", "luis", texto)

        contenido = self.ruta.read_bytes()
        self.assertNotIn(texto.encode("utf-8"), contenido)
        self.assertNotIn(CONTRASENAS["ana"].encode("utf-8"), contenido)
        self.assertNotIn(CONTRASENAS["luis"].encode("utf-8"), contenido)

    def test_guardar_sobre_rechaza_replay_del_mismo_identificador(self):
        identificador = self.enviar(
            "ana", "luis", "Mensaje que después se intenta repetir."
        )
        sobre = self.leer_sobre(identificador)

        with self.assertRaises(ErrorBlueCrypt):
            servicio.guardar_sobre(self.conexion, sobre)
        self.assertEqual(self.contar_mensaje(identificador), 1)

    def test_guardar_sobre_rechaza_firma_manipulada(self):
        sobre = self.crear_sobre(
            "ana", "luis", "Sobre con una firma que será alterada."
        )
        sobre["firma"] = alterar_un_byte_en_base64(sobre["firma"])

        with self.assertRaises(ErrorBlueCrypt):
            servicio.guardar_sobre(self.conexion, sobre)
        self.assertEqual(self.contar_mensaje(sobre["id"]), 0)

    def test_guardar_sobre_rechaza_contenido_manipulado(self):
        sobre = self.crear_sobre(
            "ana", "luis", "Sobre cuyo contenido será alterado."
        )
        sobre["cifrado"] = alterar_un_byte_en_base64(sobre["cifrado"])

        with self.assertRaises(ErrorBlueCrypt):
            servicio.guardar_sobre(self.conexion, sobre)
        self.assertEqual(self.contar_mensaje(sobre["id"]), 0)

    def test_guardar_sobre_usa_la_clave_publica_del_emisor_de_la_base(self):
        # El sobre dice ser de Ana, pero está firmado con la clave de Luis.
        sobre = self.crear_sobre(
            "ana",
            "luis",
            "Sobre firmado por la persona equivocada.",
            privada_firma=self.sesiones["luis"]["privada_firma"],
        )

        with self.assertRaises(ErrorBlueCrypt):
            servicio.guardar_sobre(self.conexion, sobre)
        self.assertEqual(self.contar_mensaje(sobre["id"]), 0)

    def test_guardar_sobre_rechaza_destinatario_inexistente(self):
        # La firma es válida, pero "nadie" no está registrado en la base.
        sobre = self.crear_sobre(
            "ana",
            "nadie",
            "Sobre dirigido a un usuario que no existe.",
            publica_receptor=self.publica_cifrado("luis"),
        )

        with self.assertRaises(ErrorBlueCrypt):
            servicio.guardar_sobre(self.conexion, sobre)
        self.assertEqual(self.contar_mensaje(sobre["id"]), 0)

    def test_leer_mensaje_verifica_la_firma_antes_de_descifrar(self):
        identificador = self.enviar(
            "ana", "luis", "Mensaje cuyo cifrado se altera en la base."
        )
        self.alterar_sobre_guardado(
            identificador,
            lambda sobre: sobre.__setitem__(
                "cifrado", alterar_un_byte_en_base64(sobre["cifrado"])
            ),
        )

        with patch("bluecrypt.servicio.criptografia.abrir_sobre") as abrir:
            with self.assertRaises(ErrorBlueCrypt):
                servicio.leer_mensaje(
                    self.conexion, self.sesiones["luis"], identificador
                )
            abrir.assert_not_called()

    def test_json_muy_anidado_se_rechaza_con_error_controlado(self):
        identificador = self.enviar("ana", "luis", "Mensaje de prueba.")
        original = self.fila_mensaje(identificador)["sobre"]
        self.addCleanup(self.restaurar_sobre, identificador, original)
        corrupto = '{"x":' + '[' * 10000 + '0' + ']' * 10000 + '}'
        self.restaurar_sobre(identificador, corrupto)

        with self.assertRaisesRegex(ErrorBlueCrypt, "no es verificable"):
            servicio.listar_mensajes(self.conexion, self.sesiones["luis"])
        with self.assertRaisesRegex(ErrorBlueCrypt, "no es verificable"):
            servicio.leer_mensaje(self.conexion, self.sesiones["luis"], identificador)

    def test_listar_rechaza_metadatos_de_fila_alterados(self):
        identificador = self.enviar(
            "ana", "luis", "Mensaje cuya fecha de fila se altera."
        )
        self.alterar_fecha_guardada(identificador)

        with self.assertRaises(ErrorBlueCrypt):
            servicio.listar_mensajes(
                self.conexion, self.sesiones["luis"], "recibidos"
            )

    def test_listar_rechaza_firma_alterada_en_el_sobre_guardado(self):
        identificador = self.enviar(
            "ana", "luis", "Mensaje cuya firma guardada se altera."
        )
        self.alterar_sobre_guardado(
            identificador,
            lambda sobre: sobre.__setitem__(
                "firma", alterar_un_byte_en_base64(sobre["firma"])
            ),
        )

        with self.assertRaises(ErrorBlueCrypt):
            servicio.listar_mensajes(
                self.conexion, self.sesiones["luis"], "recibidos"
            )


if __name__ == "__main__":
    unittest.main()
