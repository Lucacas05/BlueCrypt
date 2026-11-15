"""Pruebas Qt opcionales; instalar requirements-gui.txt para ejecutarlas.

Se usan ventanas fuera de pantalla y dos nodos TCP reales. No se elimina la
verificación de huellas ni se simula el cifrado para probar la interfaz.
"""

from argparse import Namespace
import base64
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from bluecrypt.grafica.componentes import Mensaje, Verificacion
    from bluecrypt.grafica.estilo import ESTILO
    from bluecrypt.grafica.ventana import Ventana
    HAY_QT = True
except ModuleNotFoundError:
    HAY_QT = False

from bluecrypt import contactos, servicio
from bluecrypt.errores import ErrorBlueCrypt

CLAVE = "Frase de pruebas para ventanas"


@unittest.skipUnless(HAY_QT, "Interfaz opcional: instala requirements-gui.txt")
class PruebasGrafica(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.app.setStyle("Fusion")
        cls.app.setFont(QFont("Menlo", 12))
        cls.app.setStyleSheet(ESTILO)

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.ventanas = []

    def esperar(self, condicion, segundos=8):
        limite = time.monotonic() + segundos
        while not condicion() and time.monotonic() < limite:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        self.assertTrue(condicion(), "La interfaz no alcanzó el estado esperado.")

    def ventana(self, nombre, crear=True):
        ruta = Path(self.temporal.name) / nombre
        if crear:
            base = servicio.abrir_base(ruta / "bluecrypt.db")
            servicio.registrar_usuario(base, nombre, CLAVE)
            base.close()
        ventana = Ventana(Namespace(datos=ruta, puerto=0, interfaz="127.0.0.1",
                                    sin_descubrimiento=True))
        self.ventanas.append(ventana)
        ventana.show()
        return ventana

    def entrar(self, ventana, nombre):
        ventana.usuario.setText(nombre)
        ventana.clave.setText(CLAVE)
        QTest.mouseClick(ventana.entrar, Qt.MouseButton.LeftButton)
        self.esperar(lambda: ventana.nodo is not None and not ventana.tareas)

    def conectar_ventanas(self, a, b, conocido=False, esperar_historial=True):
        a._conectar("127.0.0.1", b.nodo.puerto)
        self.esperar(lambda: a.dialogo is not None and b.dialogo is not None)
        for ventana in (a, b):
            self.assertEqual(ventana.dialogo.conocida, conocido)
            if not conocido:
                ventana.dialogo.comparada.setChecked(True)
            ventana.dialogo.accept()
        if esperar_historial:
            self.esperar(lambda: all(v.estado.text() == "● CONECTADO / identidad verificada" for v in (a, b)))
        else:
            self.esperar(lambda: all(v.conversacion_token for v in (a, b)))

    def tearDown(self):
        for ventana in self.ventanas:
            ventana.close()
        self.esperar(lambda: all(not v.tareas and v.nodo is None for v in self.ventanas))
        for ventana in self.ventanas:
            ventana.deleteLater()
        self.app.processEvents()
        self.temporal.cleanup()

    def test_crear_cuenta_y_cerrar_sesion_limpia_la_interfaz(self):
        ventana = self.ventana("ana", crear=False)
        ventana._modo(True)
        ventana.usuario.setText("ana")
        ventana.clave.setText(CLAVE)
        ventana.repetida.setText(CLAVE)
        ventana.autenticar()
        self.esperar(lambda: ventana.nodo is not None and not ventana.tareas)
        self.assertEqual(ventana.paginas.currentIndex(), 1)
        self.assertEqual(ventana.clave.text(), "")
        self.assertEqual(ventana.repetida.text(), "")
        self.assertFalse(ventana.enviar_btn.isEnabled())
        ventana.cerrar_sesion()
        self.esperar(lambda: ventana.nodo is None and not ventana.tareas)
        self.assertIsNone(ventana.sesion)
        self.assertEqual(ventana.paginas.currentIndex(), 0)
        self.assertFalse(ventana.mensajes)

    def test_login_incorrecto_no_abre_la_red(self):
        ventana = self.ventana("ana")
        ventana.usuario.setText("ana")
        ventana.clave.setText("Contrasena incorrecta de prueba")
        ventana.autenticar()
        self.esperar(lambda: not ventana.tareas)
        self.assertIsNone(ventana.nodo)
        self.assertIn("incorrectos", ventana.error_acceso.text())
        self.assertEqual(ventana.clave.text(), "")

    def test_dos_ventanas_lista_verificacion_y_chat_real_animado(self):
        a, b = self.ventana("ana"), self.ventana("luis")
        self.entrar(a, "ana")
        self.entrar(b, "luis")
        a.nodo.usuarios = lambda: [{"nombre": "luis", "direcciones": ["127.0.0.1"],
                                  "puerto": b.nodo.puerto,
                                  "huella": contactos.huella(b.nodo.identidad)}]
        a.actualizar_usuarios()
        a.lista.setCurrentRow(0)
        QTest.mouseClick(a.conectar, Qt.MouseButton.LeftButton)
        self.esperar(lambda: a.dialogo is not None and b.dialogo is not None)
        for ventana in (a, b):
            dialogo = ventana.dialogo
            self.assertFalse(dialogo.aceptar.isEnabled())
            dialogo.accept()
            self.assertTrue(dialogo.isVisible())
            QTest.mouseClick(dialogo.comparada, Qt.MouseButton.LeftButton)
            QTest.mouseClick(dialogo.aceptar, Qt.MouseButton.LeftButton)
        self.esperar(lambda: all(v.estado.text() == "● CONECTADO / identidad verificada" for v in (a, b)))
        self.assertFalse(a.conectar.isEnabled())
        texto = "<b>Hola, Luis</b> & mensaje cifrado"
        a.borrador.setText(texto)
        QTest.mouseClick(a.enviar_btn, Qt.MouseButton.LeftButton)
        self.esperar(lambda: bool(a.mensajes) and bool(b.mensajes))
        enviado, recibido = next(iter(a.mensajes.values())), next(iter(b.mensajes.values()))
        self.assertEqual(enviado.cifrado, recibido.cifrado)
        self.assertNotIn(texto, recibido.cifrado)
        self.assertEqual(recibido.cuerpo.textFormat(), Qt.TextFormat.PlainText)
        self.esperar(lambda: recibido.terminado and enviado.terminado and enviado.confirmado)
        self.assertEqual(recibido.cuerpo.text(), texto)
        self.assertIn("confirmada", enviado.estado.text())
        b.efectos.setChecked(False)
        b.borrador.setText("Respuesta sin animación")
        b.enviar()
        self.esperar(lambda: len(a.mensajes) == 2 and len(b.mensajes) == 2)
        self.assertTrue(list(b.mensajes.values())[-1].terminado)
        self.esperar(lambda: not b.tareas)
        sobre = contactos.crear_mensaje(a.sesion, b.nodo.identidad, "NO REVELAR ESTE TEXTO")
        firma = bytearray(base64.b64decode(sobre["firma"]))
        firma[0] ^= 1
        sobre["firma"] = base64.b64encode(firma).decode()
        a.nodo._actual.canal.enviar("mensaje", sobre)
        self.esperar(lambda: not a.ocupado and not b.ocupado)
        self.assertEqual(len(b.mensajes), 0)
        self.assertIn("RECHAZADA", b.aviso.text())
        self.assertFalse(b.enviar_btn.isEnabled())

    def test_cerrar_durante_login_no_anuncia_una_sesion_nueva(self):
        ventana = self.ventana("ana")
        ventana.usuario.setText("ana")
        ventana.clave.setText(CLAVE)
        with patch("bluecrypt.grafica.ventana.Nodo") as crear_nodo:
            ventana.autenticar()
            ventana.close()
            self.esperar(lambda: not ventana.tareas and ventana.sesion is None)
            crear_nodo.assert_not_called()

    def test_desconectar_limpia_y_reconectar_carga_solo_el_historial_del_contacto(self):
        from tests.test_red import sesion
        a, b = self.ventana("ana"), self.ventana("luis")
        self.entrar(a, "ana")
        self.entrar(b, "luis")
        self.conectar_ventanas(a, b)
        self.esperar(lambda: not a.tareas and not b.tareas)
        a.borrador.setText("Este mensaje debe volver al reconectar")
        a.enviar()
        self.esperar(lambda: len(a.mensajes) == len(b.mensajes) == 1)
        self.esperar(lambda: next(iter(a.mensajes.values())).confirmado and not a.tareas)
        identificador = next(iter(a.mensajes))
        carla = contactos.identidad_local(sesion("carla"))
        base = servicio.abrir_base(a.ruta)
        contactos.confiar(base, "ana", carla)
        otro = contactos.crear_mensaje(a.sesion, carla, "No debe aparecer en el chat de Luis")
        contactos.guardar_mensaje(base, a.sesion, carla, otro, False)
        base.close()
        a.borrador.setText("Borrador privado")
        a._desconectar()
        self.assertFalse(a.mensajes)
        self.assertEqual(a.borrador.text(), "")
        self.esperar(lambda: not a.ocupado and not b.ocupado)
        self.assertFalse(b.mensajes)
        self.assertEqual(a.titulo_chat.text(), "> esperando conexión")
        self.conectar_ventanas(a, b, conocido=True)
        self.esperar(lambda: not a.tareas and not b.tareas)
        for ventana in (a, b):
            self.assertEqual(list(ventana.mensajes), [identificador])
            mensaje = ventana.mensajes[identificador]
            self.assertEqual(mensaje.texto, "Este mensaje debe volver al reconectar")
            self.assertTrue(mensaje.terminado)
            self.assertIn("Historial", mensaje.estado.text())
            ventana.efectos.setChecked(False)
            self.assertIn("Historial", mensaje.estado.text())
        b.borrador.setText("Y este es un mensaje nuevo")
        b.enviar()
        self.esperar(lambda: len(a.mensajes) == len(b.mensajes) == 2)

    def test_historial_lento_no_duplica_mensajes_ni_reaparece_tras_desconectar(self):
        a, b = self.ventana("ana"), self.ventana("luis")
        self.entrar(a, "ana")
        self.entrar(b, "luis")
        self.conectar_ventanas(a, b)
        a.borrador.setText("Mensaje anterior")
        a.enviar()
        self.esperar(lambda: len(a.mensajes) == len(b.mensajes) == 1 and not a.tareas)
        self.esperar(lambda: next(iter(a.mensajes.values())).confirmado)
        a._desconectar()
        self.esperar(lambda: not a.ocupado and not b.ocupado)
        original = contactos.historial
        for cancelar in (False, True):
            iniciada, liberar = threading.Event(), threading.Event()
            def lenta(base, sesion, **kwargs):
                if sesion["nombre"] == "ana":
                    iniciada.set()
                    if not liberar.wait(6):
                        raise ErrorBlueCrypt("La prueba no liberó la carga del historial.")
                return original(base, sesion, **kwargs)
            try:
                with patch("bluecrypt.grafica.ventana.contactos.historial", side_effect=lenta):
                    self.conectar_ventanas(a, b, conocido=True, esperar_historial=False)
                    self.esperar(lambda: iniciada.is_set() and not b.cargando_conversacion)
                    if cancelar:
                        a._desconectar()
                        self.esperar(lambda: not a.ocupado and not b.ocupado)
                    else:
                        b.borrador.setText("Llega mientras se carga el historial")
                        b.enviar()
                        self.esperar(lambda: bool(a.eventos_pendientes) and not b.tareas)
                    liberar.set()
                    self.esperar(lambda: not a.tareas)
            finally:
                liberar.set()
            if cancelar:
                self.assertFalse(a.mensajes)
                self.assertFalse(b.mensajes)
                self.assertEqual(a.titulo_chat.text(), "> esperando conexión")
            else:
                self.assertEqual(len(a.mensajes), 2)
                self.assertEqual([m.texto for m in a.mensajes.values()],
                                 ["Mensaje anterior", "Llega mientras se carga el historial"])
                a._desconectar()
                self.esperar(lambda: not a.ocupado and not b.ocupado)

    def test_mensaje_no_verificado_no_se_revela(self):
        ventana = self.ventana("ana")
        self.entrar(ventana, "ana")
        ventana.nodo.eventos.put({"tipo": "mensaje", "texto": "NO MOSTRAR",
                                  "cifrado": "falso", "nombre": "luis", "id": "id"})
        ventana._eventos()
        self.assertFalse(ventana.mensajes)
        self.assertIn("RECHAZADO", ventana.aviso.text())
        with self.assertRaises(ErrorBlueCrypt):
            Mensaje("luis", "NO MOSTRAR", "falso", False, verificado=False)

    def test_desactivar_efecto_revela_solo_el_texto_ya_verificado(self):
        ventana = self.ventana("ana")
        ventana._agregar_mensaje({"nombre": "luis", "id": "prueba", "texto": "Texto validado",
                                  "cifrado": "YWJjZGVmZ2hpamtsbW5vcHFyc3R1dnd4eXo="}, False)
        mensaje = ventana.mensajes["prueba"]
        self.assertFalse(mensaje.terminado)
        ventana.efectos.setChecked(False)
        self.assertTrue(mensaje.terminado)
        self.assertEqual(mensaje.cuerpo.text(), "Texto validado")
