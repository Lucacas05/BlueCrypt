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

    def setUp(self):
        for base in self.bases:
            with base:
                base.execute("DELETE FROM mensajes_red")
                base.execute("DELETE FROM contactos_red")

    def test_mensaje_persiste_cifrado_y_repeticion_se_rechaza(self):
        ana, luis = self.sesiones
        identidad_ana = contactos.identidad_local(ana)
        identidad_luis = contactos.identidad_local(luis)
        contactos.confiar(self.bases[0], "ana", identidad_luis)
        contactos.confiar(self.bases[1], "luis", identidad_ana)
        sobre = contactos.crear_mensaje(ana, identidad_luis, "Mensaje privado de prueba")

        contactos.guardar_mensaje(self.bases[0], ana, identidad_luis, sobre, False)
        texto = contactos.guardar_mensaje(self.bases[1], luis, identidad_ana, sobre, True)
        self.assertEqual(texto, "Mensaje privado de prueba")
        with self.assertRaisesRegex(ErrorBlueCrypt, "repetición rechazada"):
            contactos.guardar_mensaje(self.bases[1], luis, identidad_ana, sobre, True)

        guardado = self.bases[1].execute("SELECT sobre FROM mensajes_red").fetchone()[0]
        self.assertNotIn("Mensaje privado de prueba", guardado)
        base = servicio.abrir_base(Path(self.temporal.name) / "luis" / "base.db")
        try:
            historial = contactos.historial(base, luis, "ana")
            self.assertEqual(len(historial), 1)
            self.assertEqual(historial[0]["texto"], texto)
        finally:
            base.close()

    def test_contacto_sin_verificar_no_guarda_mensajes(self):
        ana, luis = self.sesiones
        identidad = contactos.identidad_local(ana)
        sobre = contactos.crear_mensaje(ana, contactos.identidad_local(luis), "Hola")
        with self.assertRaisesRegex(ErrorBlueCrypt, "todavía no está verificado"):
            contactos.guardar_mensaje(self.bases[1], luis, identidad, sobre, True)
        self.assertEqual(self.bases[1].execute("SELECT COUNT(*) FROM mensajes_red").fetchone()[0], 0)

    def test_historial_manipulado_no_muestra_el_texto(self):
        ana, luis = self.sesiones
        identidad = contactos.identidad_local(ana)
        contactos.confiar(self.bases[1], "luis", identidad)
        sobre = contactos.crear_mensaje(ana, contactos.identidad_local(luis), "Texto original")
        contactos.guardar_mensaje(self.bases[1], luis, identidad, sobre, True)
        sobre["receptor"] = "otro"
        with self.bases[1]:
            self.bases[1].execute(
                "UPDATE mensajes_red SET sobre = ?", (contactos.json_bytes(sobre).decode(),)
            )
        with self.assertRaises(ErrorBlueCrypt):
            contactos.historial(self.bases[1], luis)

    def test_historial_rechaza_sobres_que_no_son_objetos(self):
        ana, luis = self.sesiones
        identidad = contactos.identidad_local(ana)
        base = self.bases[1]
        contactos.confiar(base, "luis", identidad)
        sobre = contactos.crear_mensaje(ana, contactos.identidad_local(luis), "Hola")
        contactos.guardar_mensaje(base, luis, identidad, sobre, True)

        for serializado in ("[]", "null"):
            with self.subTest(serializado=serializado):
                with base:
                    base.execute("UPDATE mensajes_red SET sobre = ?", (serializado,))
                with self.assertRaisesRegex(ErrorBlueCrypt, "mensaje no verificable"):
                    contactos.historial(base, luis)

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
