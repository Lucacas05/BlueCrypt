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

    def test_dos_bases_sin_compartir_privadas_historial_y_replay(self):
        ana, luis = self.sesiones
        ia, il = map(contactos.identidad_local, self.sesiones)
        a, b = self.bases
        contactos.confiar(a, "ana", il)
        contactos.confiar(b, "luis", ia)
        sobre = contactos.crear_mensaje(ana, il, "Mensaje entre dos Mac")
        contactos.guardar_mensaje(a, ana, il, sobre, False)
        self.assertEqual(contactos.guardar_mensaje(b, luis, ia, sobre, True),
                         "Mensaje entre dos Mac")
        with self.assertRaises(ErrorBlueCrypt):
            contactos.guardar_mensaje(b, luis, ia, sobre, True)
        self.assertEqual(contactos.historial(b, luis)[-1]["texto"], "Mensaje entre dos Mac")
        self.assertEqual(servicio.listar_usuarios(a), ["ana"])
        self.assertEqual(servicio.listar_usuarios(b), ["luis"])
        self.assertNotIn(b"Mensaje entre dos Mac", Path(b.execute("PRAGMA database_list").fetchone()[2]).read_bytes())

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

    def test_mensaje_manipulado_o_destinatario_incorrecto_rechazados(self):
        ana, luis = self.sesiones
        ia, il = map(contactos.identidad_local, self.sesiones)
        sobre = contactos.crear_mensaje(ana, il, "Texto original")
        sobre["receptor"] = "otro"
        with self.assertRaises(ErrorBlueCrypt):
            contactos.abrir_mensaje(luis, ia, sobre, True)

    def test_historial_filtra_el_contacto_y_conserva_id_fecha_y_cifrado(self):
        from tests.test_red import sesion
        ana = self.sesiones[0]
        luis = contactos.identidad_local(self.sesiones[1])
        carla = contactos.identidad_local(sesion("carla"))
        base = self.bases[0]
        for identidad in (luis, carla):
            contactos.confiar(base, "ana", identidad)
        sobre = contactos.crear_mensaje(ana, luis, "Historial de Luis")
        contactos.guardar_mensaje(base, ana, luis, sobre, False)
        otro = contactos.crear_mensaje(ana, carla, "Historial de Carla")
        contactos.guardar_mensaje(base, ana, carla, otro, False)
        mensajes = contactos.historial(base, ana, nombre_contacto="luis")
        self.assertNotIn("Historial de Carla", [m["texto"] for m in mensajes])
        mensaje = next(m for m in mensajes if m["id"] == sobre["id"])
        self.assertEqual(mensaje["fecha"], sobre["fecha"])
        self.assertEqual(mensaje["cifrado"], sobre["cifrado"])
        with self.assertRaises(ErrorBlueCrypt):
            contactos.historial(base, ana, nombre_contacto="nombre inválido")
