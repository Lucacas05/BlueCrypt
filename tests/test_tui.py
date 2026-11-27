"""Pruebas de la interfaz visual con cuentas exclusivamente temporales."""

from pathlib import Path
import tempfile
import unittest

from bluecrypt.tui import BlueCryptApp
from textual.widgets import ContentSwitcher, Input, OptionList


class PruebasTui(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.app = BlueCryptApp(Path(self.temporal.name), interfaz="127.0.0.1")
        self.addCleanup(self.app.liberar_sesion)

    async def abrir_formulario(self, pilot, indice):
        menu = self.app.query_one("#menu", OptionList)
        menu.highlighted = indice
        menu.focus()
        await pilot.press("enter")
        await pilot.pause()

    def rellenar(self, clave, repetida=None):
        self.app.query_one("#nombre", Input).value = "ana_prueba"
        self.app.query_one("#clave", Input).value = clave
        if repetida is not None:
            self.app.query_one("#repetida", Input).value = repetida

    async def test_registro_login_error_y_cierre(self):
        async with self.app.run_test(size=(120, 40)) as pilot:
            await self.abrir_formulario(pilot, 0)
            self.rellenar("Frase de prueba 2026", "otra")
            await self.app.confirmar()
            self.assertIn("no coinciden", str(self.app.query_one("#aviso").render()))
            self.assertFalse(self.app.ruta_base.exists())
            self.rellenar("Frase de prueba 2026", "Frase de prueba 2026")
            await self.app.confirmar()
            await pilot.pause()
            self.assertEqual(self.app.query_one("#vistas", ContentSwitcher).current, "principal")
            await self.abrir_formulario(pilot, 1)
            self.rellenar("Contrasena equivocada")
            await self.app.confirmar()
            self.assertIsNone(self.app.sesion)
            self.assertIn("incorrectos", str(self.app.query_one("#aviso").render()))
            self.assertEqual(self.app.query_one("#clave", Input).value, "")
            self.rellenar("Frase de prueba 2026")
            await self.app.confirmar()
            await pilot.pause()
            self.assertEqual(self.app.sesion["nombre"], "ana_prueba")
            self.assertIn("Desconectado", str(self.app.query_one("#estado").render()))
            sesion = self.app.sesion
            self.app.query_one("#linea", Input).value = "/salir"
            await self.app.ejecutar_linea()
            self.assertIsNone(self.app.sesion)
            self.assertEqual(sesion, {})

    async def test_caja_compacta_redimensionado_y_escape(self):
        async with self.app.run_test(size=(140, 45)) as pilot:
            await pilot.pause()
            caja = self.app.query_one("#caja")
            self.assertEqual(caja.outer_size.width, 108)
            self.assertEqual(caja.outer_size.height, 26)
            await self.abrir_formulario(pilot, 0)
            self.rellenar("Secreto temporal")
            await pilot.press("ctrl+b")
            self.assertEqual(self.app.query_one("#clave", Input).value, "")
            self.assertEqual(self.app.query_one("#vistas", ContentSwitcher).current, "principal")
            await pilot.resize_terminal(55, 24)
            await pilot.pause()
            self.assertFalse(self.app.query_one("#panel-estado").display)
            self.assertLessEqual(caja.outer_size.width, 55)

    async def test_doble_escape_confirma_y_muestra_despedida(self):
        async with self.app.run_test(size=(120, 40)) as pilot:
            await self.abrir_formulario(pilot, 1)
            self.rellenar("Secreto temporal")
            await pilot.press("escape")
            self.assertFalse(self.app.salida_pendiente)
            self.assertEqual(self.app.query_one("#vistas", ContentSwitcher).current, "principal")
            foco = self.app.focused
            await pilot.press("escape")
            self.assertTrue(self.app.salida_pendiente)
            self.assertFalse(self.app.despidiendose)
            self.assertIn("¿Seguro", str(self.app.query_one("#salida").render()))
            await pilot.press("x")
            self.assertFalse(self.app.salida_pendiente)
            self.assertIs(self.app.focused, foco)
            self.assertEqual(self.app.query_one("#clave", Input).value, "")
            await pilot.press("ctrl+c")
            self.assertFalse(self.app.salida_pendiente)
            self.app.sesion = {"nombre": "prueba"}
            sesion = self.app.sesion
            await pilot.press("escape", "escape")
            self.assertTrue(self.app.despidiendose)
            self.assertIsNone(self.app.sesion)
            self.assertEqual(sesion, {})
            self.assertEqual(self.app.query_one("#clave", Input).value, "")
            self.assertIn("café", str(self.app.query_one("#salida").render()))
            await pilot.pause(1.8)
            self.assertFalse(self.app.is_running)

    async def test_comandos_por_ip_rechazan_entradas_invalidas(self):
        from bluecrypt import servicio
        from bluecrypt.errores import ErrorBlueCrypt
        from bluecrypt.tui_red import RedVisual

        base = servicio.abrir_base(self.app.ruta_base)
        try:
            servicio.registrar_usuario(base, "ana", "Frase de pruebas para comandos")
            sesion = servicio.iniciar_sesion(base, "ana", "Frase de pruebas para comandos")
        finally:
            base.close()
        red = RedVisual(sesion, self.app.ruta_base, interfaz="127.0.0.1")
        self.addCleanup(servicio.cerrar_sesion, sesion)
        self.addCleanup(red.cerrar)
        self.assertEqual(red.comando("   "), [])
        for comando in (
            "/usuarios", "/conectar 1", "/ip", "/ip no-es-ip 43123",
            "/ip 127.0.0.1 cero", "/ip 127.0.0.1 0", "/ip 127.0.0.1 65536",
            "/aceptar VERIFICADA", "/rechazar", "Mensaje sin conversación",
        ):
            with self.subTest(comando=comando):
                with self.assertRaises(ErrorBlueCrypt):
                    red.comando(comando)

    async def test_recibo_actualiza_solo_el_envio_correspondiente(self):
        from textual.widgets import RichLog

        async with self.app.run_test(size=(108, 35)) as pilot:
            self.app.query_one("#vistas", ContentSwitcher).current = "red"
            self.app.query_one("#red-vistas", ContentSwitcher).current = "chat"
            await pilot.pause()
            self.app.token = "sesion"
            for identificador in ("primero", "segundo"):
                self.app.mostrar_eventos([{
                    "tipo": "enviado", "token": "sesion", "id": identificador,
                    "texto": identificador, "cifrado": "cifrado de prueba",
                }])
            self.app.mostrar_eventos([{
                "tipo": "entregado", "token": "sesion", "id": "segundo",
            }])
            chat = self.app.query_one("#chat", RichLog)
            lineas = [linea.text.strip() for linea in chat.lines]
            self.assertEqual(lineas[lineas.index("Tú: primero") + 1], "◷ Pendiente")
            self.assertEqual(lineas[lineas.index("Tú: segundo") + 1], "✓ Entregado")
            self.assertNotIn("cifrado:", "\n".join(lineas))

    async def test_chat_real_vistas_y_reconexion(self):
        import asyncio
        from bluecrypt import servicio
        from bluecrypt.tui_red import RedVisual
        from textual.widgets import RichLog

        self.app.depuracion = True
        ruta = Path(self.temporal.name) / 'compa' / 'bluecrypt.db'
        conexion = servicio.abrir_base(ruta)
        try:
            servicio.registrar_usuario(conexion, 'luis', 'Frase de prueba de Luis 2026')
            sesion = servicio.iniciar_sesion(conexion, 'luis', 'Frase de prueba de Luis 2026')
        finally:
            conexion.close()
        compa = RedVisual(sesion, ruta, interfaz='127.0.0.1')
        self.addCleanup(servicio.cerrar_sesion, sesion)
        self.addCleanup(compa.cerrar)

        async def comando(linea):
            # La prueba llama al método directamente; espera al sondeo de eventos.
            await esperar(lambda: not self.app.procesando_red)
            self.app.query_one('#linea', Input).value = linea
            await self.app.ejecutar_linea()

        async def esperar(condicion):
            for _ in range(100):
                await self.app.recoger_eventos()
                compa.eventos()
                if condicion():
                    return
                await asyncio.sleep(0.05)
            self.fail('No llegó el evento de red esperado')

        async with self.app.run_test(size=(108, 35)) as pilot:
            await self.abrir_formulario(pilot, 0)
            self.rellenar('Frase de prueba 2026', 'Frase de prueba 2026')
            await self.app.confirmar()
            await self.abrir_formulario(pilot, 1)
            self.rellenar('Frase de prueba 2026')
            await self.app.confirmar()
            mostrar_ip = str(self.app.query_one("#direcciones").render())
            self.assertIn(f"/ip 127.0.0.1 {self.app.red.nodo.puerto}", mostrar_ip)
            for cmd, titulo in [('/historial', 'Historial'), ('/ayuda', 'Comandos')]:
                await comando(cmd)
                self.assertIn(titulo, str(self.app.query_one('#titulo-detalle').render()))
                await pilot.press('escape')
                self.assertEqual(self.app.query_one('#red-vistas', ContentSwitcher).current, 'dashboard')
                self.assertFalse(self.app.salida_pendiente)
                self.assertIsNotNone(self.app.sesion)
            self.assertNotIn('/huella', str(self.app.query_one('#detalle').render()))
            self.assertNotIn('/usuarios', str(self.app.query_one('#detalle').render()))
            self.assertNotIn('/conectar', str(self.app.query_one('#detalle').render()))
            self.assertIn('/ip DIRECCION PUERTO', str(self.app.query_one('#detalle').render()))
            await comando(f'/ip 127.0.0.1 {compa.nodo.puerto}')
            await esperar(lambda: self.app.token is not None and compa.solicitud is not None)
            token_compa = compa.solicitud['token']
            await comando('/aceptar')
            self.assertIn('Compara las huellas', str(self.app.query_one('#aviso').render()))
            await comando('/aceptar VERIFICADA')
            compa.comando('/aceptar VERIFICADA')
            await esperar(lambda: self.app.estado_chat == 'Conectado')
            await comando('Hola desde la TUI [bold]literal[/bold]')
            await esperar(lambda: any(
                "✓ Entregado" in linea.text
                for linea in self.app.query_one("#chat", RichLog).lines
            ))
            compa.comando('Respuesta cifrada', token_compa)
            await esperar(lambda: len(self.app.ids_mensajes) == 2)
            self.assertTrue(self.app.query_one('#chat', RichLog).lines)
            chat = '\n'.join(linea.text for linea in self.app.query_one('#chat', RichLog).lines)
            # La línea de depuración muestra algoritmos y parámetros, nunca la clave.
            self.assertNotIn('◷ Pendiente', chat)
            self.assertIn('✓ Verificado', chat)
            self.assertIn('AES-256-GCM', chat)
            self.assertIn('RSA-PSS-2048/SHA-256', chat)
            await comando('/desconectar')
            self.assertEqual(self.app.query_one('#chat', RichLog).lines, [])
            self.assertIsNone(self.app.token)
            await esperar(lambda: compa.nodo._actual is None)
            await comando(f'/ip 127.0.0.1 {compa.nodo.puerto}')
            await esperar(lambda: self.app.token is not None and compa.solicitud is not None)
            await comando('/aceptar')
            compa.comando('/aceptar')
            await esperar(lambda: self.app.estado_chat == 'Conectado')
            self.assertEqual(len(self.app.ids_mensajes), 2)
            await comando('/salir')
            self.assertIsNone(self.app.red)
            self.assertIsNone(self.app.sesion)
