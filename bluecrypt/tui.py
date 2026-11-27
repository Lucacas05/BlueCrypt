"""Interfaz visual de BlueCrypt: autenticación y chat cifrado por IP."""

import argparse
import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial
from pathlib import Path
import os
import sqlite3
import unicodedata

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, ContentSwitcher, Input, Label, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from bluecrypt import servicio
from bluecrypt.contactos import huella
from bluecrypt.criptografia import ALGORITMOS
from bluecrypt.errores import ErrorBlueCrypt
from bluecrypt.tui_red import RedVisual


COMANDOS = [
    ("/ip DIRECCION PUERTO", "Conectar con el otro equipo"),
    ("/aceptar VERIFICADA", "Aceptar tras comparar las huellas"),
    ("/aceptar", "Aceptar un contacto ya verificado"),
    ("/rechazar", "Rechazar la solicitud pendiente"),
    ("/historial", "Leer el historial verificado"),
    ("/desconectar", "Terminar la conversación"),
    ("/ayuda", "Mostrar todos los comandos"),
    ("/salir", "Cerrar sesión y detener la escucha"),
]

# Paleta Vice City (GTA VI), igual que en tui.tcss.
ROSA, NARANJA, DURAZNO = "#FF3C78", "#FF8A3D", "#FFC46B"
AQUA, MENTA, TEXTO = "#2DE2E6", "#3DF5B0", "#FFF1F8"

AYUDA_VISUAL = "\n".join(f"{comando:<24} {descripcion}" for comando, descripcion in COMANDOS)
AYUDA_VISUAL += "\n\nEscribe un texto sin / para enviarlo al contacto conectado."


def texto_visible(texto):
    """Muestra los controles recibidos como texto, sin ejecutarlos en la terminal."""
    resultado = []
    for caracter in str(texto):
        if unicodedata.category(caracter).startswith("C") and caracter not in "\n\t":
            resultado.append(f"\\u{ord(caracter):04x}")
        else:
            resultado.append(caracter)
    return "".join(resultado)


def degradado(texto, inicio=ROSA, fin=NARANJA):
    """Pinta el texto letra por letra, como el atardecer del logo de Vice City."""
    a = [int(inicio[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(fin[i:i + 2], 16) for i in (1, 3, 5)]
    resultado = Text()
    pasos = max(len(texto) - 1, 1)
    for i, letra in enumerate(texto):
        color = "".join(f"{round(x + (y - x) * i / pasos):02X}" for x, y in zip(a, b))
        resultado.append(letra, style=f"bold #{color}")
    return resultado


def texto_seguro(texto, estilo=None):
    return Text(texto_visible(texto), style=estilo or "")


class ConfirmacionSalida(Static):
    can_focus = True

    def on_key(self, evento) -> None:
        evento.stop()
        evento.prevent_default()
        if evento.key != "escape":
            self.app.cancelar_salida()


class BlueCryptApp(App):
    """Una caja compacta bajo el prompt, o a pantalla completa en Windows."""

    CSS_PATH = "tui.tcss"
    BINDINGS = [
        Binding("escape", "escapar", "Volver / salir", priority=True),
        Binding("ctrl+b", "volver", "Volver"),
        Binding("ctrl+c,ctrl+q", "cancelar_salida", show=False, priority=True),
    ]
    INLINE_PADDING = 1

    def __init__(self, datos: Path | None = None, *, puerto=0, interfaz=None, depuracion=False):
        super().__init__()
        self.ruta_base = (datos or Path(__file__).resolve().parent.parent / "datos") / "bluecrypt.db"
        self.opciones_red = dict(puerto=puerto, interfaz=interfaz)
        self.depuracion = depuracion
        self.sesion = None
        self.red = None
        self.ejecutor = None
        self.info_red = {}
        self.token = None
        self.contacto = None
        self.estado_chat = "Desconectado"
        self.ids_mensajes = set()
        self.lineas_chat = deque(maxlen=1000)
        self.procesando_red = False
        self.modo = "login"
        self.ocupada = False
        self.salida_pendiente = False
        self.despidiendose = False
        self.foco_anterior = None

    def compose(self) -> ComposeResult:
        with Vertical(id="caja"):
            yield Static(id="cabecera")
            with ContentSwitcher(initial="principal", id="vistas"):
                with Horizontal(id="principal"):
                    with Vertical(classes="panel", id="panel-menu"):
                        yield Static("▸ MENÚ PRINCIPAL", classes="titulo")
                        yield OptionList(
                            Option("1. Registrarse", id="registro"),
                            Option("2. Iniciar sesión", id="login"),
                            Option("3. Salir", id="salir"), id="menu",
                        )
                    with Vertical(classes="panel", id="panel-estado"):
                        yield Static("📶 ESTADO DEL SISTEMA", classes="titulo")
                        yield Static(id="estado")
                with Vertical(id="formulario"):
                    with VerticalScroll(classes="panel", id="tarjeta-acceso"):
                        yield Static(id="titulo-formulario", classes="titulo")
                        yield Static(id="subtitulo-formulario")
                        with Horizontal(classes="campo"):
                            yield Label("👤 Usuario:")
                            yield Input(placeholder="Usuario", id="nombre")
                        with Horizontal(classes="campo"):
                            yield Label("🔒 Contraseña:")
                            yield Input(placeholder="Contraseña", password=True, id="clave")
                        with Horizontal(classes="campo", id="fila-repetida"):
                            yield Label("🔒 Repite contraseña:")
                            yield Input(password=True, id="repetida")
                        with Horizontal(id="botones"):
                            yield Button("▸ Entrar", id="confirmar")
                            yield Button("× Cancelar", id="cancelar")
                with Vertical(id="red"):
                    yield Static(id="direcciones", markup=False)
                    yield Static(id="huella-resumen", markup=False)
                    with ContentSwitcher(initial="dashboard", id="red-vistas"):
                        with Horizontal(id="dashboard"):
                            with Vertical(classes="panel", id="estado-red"):
                                yield Static("📶 ESTADO", classes="titulo")
                                yield Static(id="estado-red-texto")
                            with VerticalScroll(classes="panel", id="comandos-panel"):
                                yield Static("▸ COMANDOS", classes="titulo")
                                yield Static(id="comandos")
                        with VerticalScroll(classes="panel", id="detalle-panel"):
                            yield Static(id="titulo-detalle", classes="titulo")
                            yield Static(id="detalle", markup=False)
                        yield RichLog(id="chat", wrap=True, markup=False, highlight=False, max_lines=1000)
                    with Horizontal(id="entrada-red"):
                        yield Static("bluecrypt>", id="prompt")
                        yield Input(placeholder="/ip DIRECCION PUERTO, /ayuda o un mensaje…", id="linea")
            yield Static("", id="aviso", markup=False)
            yield Static(id="atajos")
            with Horizontal(id="salida-contenedor"):
                with Vertical(id="salida-panel"):
                    yield Static("⇥ CONFIRMAR SALIDA", classes="titulo", id="titulo-salida")
                    yield ConfirmacionSalida("", id="salida", markup=False)
                    yield Static(id="atajos-salida")

    def cabecera(self, titulo="Chat cifrado por IP") -> None:
        texto = Text.assemble((">_  ", f"bold {AQUA}"), degradado("BlueCrypt"), (" | " + titulo, TEXTO))
        self.query_one("#cabecera", Static).update(texto)

    def atajos(self, formulario=False) -> None:
        pares = [("Tab", "Campos"), ("Enter", "Confirmar"), ("Ctrl+B", "Volver")] if formulario else [("↑↓", "Navegar"), ("Enter", "Seleccionar")]
        if self.sesion is not None and not formulario:
            pares = [("Enter", "Enviar"), ("Ctrl+B", "Panel")]
        texto = Text()
        interna = formulario or (
            self.sesion is not None
            and self.query_one("#red-vistas", ContentSwitcher).current != "dashboard"
        )
        for tecla, accion in [*pares, ("Esc", "Volver" if interna else "Salir")]:
            texto.append(f"[{tecla}]", style=f"bold {DURAZNO}")
            texto.append(f" {accion}   ")
        self.query_one("#atajos", Static).update(texto)

    def on_mount(self) -> None:
        self.cabecera()
        self.atajos()
        self.actualizar_estado()
        self.query_one("#menu", OptionList).highlighted = 0
        self.query_one("#menu").focus()
        comandos = Text()
        for comando, descripcion in COMANDOS:
            comandos.append(comando.ljust(24), style=f"bold {AQUA}")
            comandos.append(descripcion + "\n")
        self.query_one("#comandos", Static).update(comandos)
        self.adaptar_ancho(self.size.width)
        self.set_interval(0.2, self.recoger_eventos)

    def on_resize(self, evento) -> None:
        self.adaptar_ancho(evento.size.width)

    def adaptar_ancho(self, ancho) -> None:
        if self.is_mounted:
            self.query_one("#caja").set_class(ancho < 65, "estrecha")

    def avisar(self, texto, error=False) -> None:
        aviso = self.query_one("#aviso", Static)
        aviso.update(texto_seguro(texto))
        aviso.set_class(bool(texto), "visible")
        aviso.set_class(error, "error")

    def limpiar_claves(self) -> None:
        for identificador in ("#clave", "#repetida"):
            self.query_one(identificador, Input).value = ""

    def action_volver(self) -> None:
        if self.ocupada or self.salida_pendiente:
            return
        self.limpiar_claves()
        self.avisar("")
        if self.sesion is not None:
            self.query_one("#vistas", ContentSwitcher).current = "red"
            self.query_one("#red-vistas", ContentSwitcher).current = "dashboard"
            self.cabecera(f"Red local | {self.sesion['nombre']} | TCP {self.info_red.get('puerto', '—')}")
            self.query_one("#linea").focus()
        else:
            self.query_one("#vistas", ContentSwitcher).current = "principal"
            self.cabecera()
            self.query_one("#menu").focus()
        self.atajos()

    async def action_quit(self) -> None:
        await self.action_solicitar_salida()

    async def action_escapar(self) -> None:
        if self.salida_pendiente:
            await self.action_solicitar_salida()
            return
        vista = self.query_one("#vistas", ContentSwitcher).current
        if vista == "formulario" or (
            vista == "red"
            and self.query_one("#red-vistas", ContentSwitcher).current != "dashboard"
        ):
            self.action_volver()
            return
        await self.action_solicitar_salida()

    async def action_solicitar_salida(self) -> None:
        if self.despidiendose:
            return
        if self.ocupada or self.procesando_red:
            self.avisar("Terminando la operación… espera un momento.")
            return
        if self.salida_pendiente:
            self.despidiendose = True
            self.limpiar_claves()
            self.query_one("#salida", Static).update("Cerrando BlueCrypt…\n\nTus secretos se quedan aquí. Yo me voy a por un café.\n\n¡Hasta la próxima!")
            self.query_one("#titulo-salida", Static).update("🔒 HASTA LA PRÓXIMA")
            self.query_one("#atajos-salida", Static).update("")
            await self.cerrar_red()
            self.set_timer(1.6, self.exit)
            return
        self.salida_pendiente = True
        self.foco_anterior = self.focused
        texto = Text(justify="center")
        texto.append("   ╭────╮   \n   │    │   \n ╭─┴────┴─╮ \n │  ^  ^  │ \n │   ◡    │ \n ╰────────╯ ", style=AQUA)
        texto.append("\n\n¿Seguro que quieres salir?\n\n", style=f"bold {AQUA}")
        texto.append("BlueCrypt todavía no está listo para superarte.\n\n")
        texto.append("Pulsa ")
        texto.append("Esc", style=f"bold {DURAZNO}")
        texto.append(" otra vez para cerrar la misión.\n")
        texto.append("Cualquier otra tecla le da otra oportunidad a esta historia.")
        self.query_one("#salida", Static).update(texto)
        self.query_one("#titulo-salida", Static).update("⇥ CONFIRMAR SALIDA")
        self.query_one("#atajos-salida", Static).update(
            Text.assemble(("[Esc]", f"bold {DURAZNO}"), " Confirmar salida  │  ",
                          ("[Cualquier tecla]", f"bold {DURAZNO}"), " Cancelar y continuar")
        )
        self.query_one("#caja").add_class("saliendo")
        self.query_one("#salida").focus()

    def action_cancelar_salida(self) -> None:
        self.cancelar_salida()

    def cancelar_salida(self) -> None:
        if not self.salida_pendiente or self.despidiendose:
            return
        self.salida_pendiente = False
        self.query_one("#caja").remove_class("saliendo")
        if self.foco_anterior is not None:
            self.foco_anterior.focus()
        self.foco_anterior = None

    def liberar_sesion(self) -> None:
        """Limpieza de respaldo si el bucle termina inesperadamente."""
        if self.red is not None and self.ejecutor is not None:
            self.ejecutor.submit(self.red.cerrar).result()
            self.red = None
        if self.ejecutor is not None:
            self.ejecutor.shutdown(wait=True)
            self.ejecutor = None
        if self.sesion is not None:
            servicio.cerrar_sesion(self.sesion)
            self.sesion = None

    async def cerrar_red(self) -> None:
        self.ocupada = True
        try:
            if self.red is not None:
                red, self.red = self.red, None
                await self.en_hilo(red.cerrar)
            self.liberar_sesion()
            self.token = self.contacto = None
            self.estado_chat = "Desconectado"
            self.info_red = {}
            self.limpiar_chat()
            self.query_one("#linea", Input).value = ""
        finally:
            self.ocupada = False

    async def en_hilo(self, funcion, *args):
        if self.ejecutor is None:
            self.ejecutor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bluecrypt-tui")
        return await asyncio.get_running_loop().run_in_executor(self.ejecutor, partial(funcion, *args))

    async def on_option_list_option_selected(self, evento: OptionList.OptionSelected) -> None:
        opcion = evento.option.id
        self.avisar("")
        if opcion == "salir":
            await self.action_solicitar_salida()
        elif opcion in ("registro", "login"):
            self.modo = opcion
            registro = opcion == "registro"
            self.limpiar_claves()
            self.query_one("#nombre", Input).value = ""
            self.query_one("#nombre", Input).placeholder = "3–30 letras, números o _" if registro else "Usuario"
            self.query_one("#clave", Input).placeholder = "Entre 12 y 72 bytes UTF-8" if registro else "Contraseña"
            self.query_one("#fila-repetida").display = registro
            self.query_one("#tarjeta-acceso").set_class(registro, "registro")
            self.query_one("#titulo-formulario", Static).update("👤 REGISTRAR USUARIO" if registro else "🔒 INICIAR SESIÓN")
            self.query_one("#subtitulo-formulario", Static).update("Crea una nueva cuenta en BlueCrypt." if registro else "Accede a tu cuenta de BlueCrypt.")
            self.query_one("#confirmar", Button).label = "✓ Registrar" if registro else "▸ Entrar"
            self.query_one("#vistas", ContentSwitcher).current = "formulario"
            self.cabecera()
            self.atajos(formulario=True)
            self.query_one("#nombre").focus()

    def actualizar_estado(self) -> None:
        nombre = self.sesion["nombre"] if self.sesion is not None else "Sin iniciar"
        texto = Text()
        texto.append("📶 Red:     ")
        texto.append("Escuchando" if self.red else "Sin sesión", style=MENTA if self.red else DURAZNO)
        texto.append("\n\n🔒 Cifrado: ")
        texto.append("Activo (AES-256-GCM)" if self.estado_chat == "Conectado" else "Sin conversación", style=MENTA if self.estado_chat == "Conectado" else DURAZNO)
        texto.append("\n\n👤 Sesión:  ")
        texto.append(nombre, style=MENTA if self.sesion else DURAZNO)
        texto.append("\n\nChat:    " + self.estado_chat)
        if self.contacto:
            texto.append(" · " + self.contacto)
        self.query_one("#estado", Static).update(texto)
        self.query_one("#estado-red-texto", Static).update(texto.copy())

    def operar(self, modo, nombre, clave):
        with closing(servicio.abrir_base(self.ruta_base)) as conexion:
            if modo == "registro":
                servicio.registrar_usuario(conexion, nombre, clave)
                return None
            return servicio.iniciar_sesion(conexion, nombre, clave)

    async def on_button_pressed(self, evento: Button.Pressed) -> None:
        if evento.button.id == "confirmar":
            await self.confirmar()
        elif evento.button.id == "cancelar":
            self.action_volver()

    async def on_input_submitted(self, evento: Input.Submitted) -> None:
        if evento.input.id == "linea":
            await self.ejecutar_linea()
            return
        siguiente = {"nombre": "clave", "clave": "repetida" if self.modo == "registro" else None}
        destino = siguiente.get(evento.input.id)
        if destino:
            self.query_one(f"#{destino}").focus()
        else:
            await self.confirmar()

    async def confirmar(self) -> None:
        if self.ocupada:
            return
        nombre = self.query_one("#nombre", Input).value
        clave = self.query_one("#clave", Input).value
        if self.modo == "registro" and clave != self.query_one("#repetida", Input).value:
            self.avisar("Las contraseñas no coinciden.", error=True)
            self.limpiar_claves()
            self.query_one("#clave").focus()
            return
        self.ocupada = True
        formulario = self.query_one("#formulario")
        formulario.disabled = True
        self.avisar("Procesando…")
        correcto = False
        try:
            self.sesion = await asyncio.to_thread(self.operar, self.modo, nombre, clave)
            if self.sesion is not None:
                self.red = await self.en_hilo(partial(RedVisual, self.sesion, self.ruta_base, **self.opciones_red))
                self.info_red = await self.en_hilo(self.red.inicio)
            correcto = True
        except ErrorBlueCrypt as error:
            self.avisar(str(error), error=True)
            self.liberar_sesion()
        except (sqlite3.Error, OSError):
            self.avisar("No se ha podido abrir el almacén o la escucha de red.", error=True)
            self.liberar_sesion()
        finally:
            clave = None
            self.limpiar_claves()
            formulario.disabled = False
            self.ocupada = False
        if correcto:
            self.action_volver()
            self.actualizar_estado()
            if self.sesion is None:
                self.avisar("Cuenta creada. Ya puedes iniciar sesión.")
            else:
                direccion = self.info_red["ipv4"]
                puerto = self.info_red["puerto"]
                comando = (
                    f"Para conectar contigo: /ip {direccion} {puerto}" if direccion
                    else f"TCP {puerto} | Consulta tu IPv4 en los ajustes de red."
                )
                self.query_one("#direcciones", Static).update(texto_seguro("📶 " + comando))
                self.query_one("#huella-resumen", Static).update(texto_seguro("🔒 Tu huella: " + self.info_red["huella"]))
        else:
            self.query_one("#clave").focus()

    def detalle(self, titulo, texto, centrado=False) -> None:
        self.query_one("#titulo-detalle", Static).update(texto_seguro(titulo, f"bold {AQUA}"))
        self.query_one("#detalle", Static).update(texto_seguro(texto))
        self.query_one("#detalle").styles.text_align = "center" if centrado else "left"
        self.query_one("#red-vistas", ContentSwitcher).current = "detalle-panel"
        self.query_one("#detalle-panel").scroll_home(animate=False)
        self.cabecera(titulo)
        self.atajos()

    async def ejecutar_linea(self) -> None:
        campo = self.query_one("#linea", Input)
        linea = campo.value
        if not linea.strip() or self.red is None or self.procesando_red or self.ocupada:
            return
        self.procesando_red = True
        campo.disabled = True
        self.avisar("")
        try:
            # Primero recibe las solicitudes que hayan llegado antes de /aceptar.
            self.mostrar_eventos(await self.en_hilo(self.red.eventos))
            comando = linea.split()[0] if linea.startswith("/") else ""
            if linea.strip() == "/salir":
                await self.cerrar_red()
                self.action_volver()
                self.actualizar_estado()
                self.avisar("Sesión cerrada. Se ha detenido la escucha de red.")
                campo.value = ""
                return
            if linea.strip() == "/ayuda":
                salida = []
            else:
                salida = await self.en_hilo(self.red.comando, linea, self.token)
            campo.value = ""
            if comando == "/historial":
                self.detalle("📜 Historial de red verificado", "\n\n".join(salida), centrado=len(salida) == 2)
            elif comando == "/ayuda":
                self.detalle("ⓘ Comandos disponibles", AYUDA_VISUAL)
            elif comando:
                self.avisar("\n".join(salida))
                if comando == "/ip":
                    self.token = self.contacto = None
                    self.estado_chat = "Conectando"
                elif comando == "/desconectar":
                    self.terminar_conversacion()
            self.mostrar_eventos(await self.en_hilo(self.red.eventos))
            self.actualizar_estado()
        except (ErrorBlueCrypt, sqlite3.Error, OSError) as error:
            self.avisar(str(error), error=True)
        finally:
            self.procesando_red = False
            campo.disabled = False
            if self.red is not None and not self.salida_pendiente:
                campo.focus()

    async def recoger_eventos(self) -> None:
        if self.red is None or self.procesando_red or self.ocupada or self.despidiendose:
            return
        self.procesando_red = True
        try:
            self.mostrar_eventos(await self.en_hilo(self.red.eventos))
        except (ErrorBlueCrypt, OSError, sqlite3.Error) as error:
            self.avisar(str(error), error=True)
        finally:
            self.procesando_red = False

    def limpiar_chat(self) -> None:
        self.ids_mensajes.clear()
        self.lineas_chat.clear()
        self.query_one("#chat", RichLog).clear()

    def escribir_chat(self, texto, estilo=None, *, recibo=None) -> None:
        linea = texto_seguro(texto, estilo)
        self.lineas_chat.append((recibo, linea))
        self.query_one("#chat", RichLog).write(linea)

    def confirmar_recepcion(self, identificador) -> None:
        for indice, (recibo, _) in enumerate(self.lineas_chat):
            if recibo == identificador:
                self.lineas_chat[indice] = (
                    None, texto_seguro("  ✓ Entregado", MENTA),
                )
                break
        else:
            return

        chat = self.query_one("#chat", RichLog)
        al_final = chat.is_vertical_scroll_end
        posicion = chat.scroll_y
        chat.clear()
        for _, linea in self.lineas_chat:
            chat.write(linea, scroll_end=False)
        if al_final:
            chat.scroll_end(animate=False)
        else:
            chat.scroll_to(y=posicion, animate=False)

    def terminar_conversacion(self) -> None:
        self.token = self.contacto = None
        self.estado_chat = "Desconectado"
        self.limpiar_chat()
        self.query_one("#linea", Input).value = ""
        self.query_one("#red-vistas", ContentSwitcher).current = "dashboard"
        if self.sesion is not None:
            self.cabecera(f"Red local | {self.sesion['nombre']} | TCP {self.info_red.get('puerto', '—')}")
        self.atajos()

    def mostrar_eventos(self, eventos) -> None:
        for evento in eventos:
            tipo = evento["tipo"]
            if tipo == "solicitud":
                self.token = evento["token"]
                self.contacto = evento["identidad"]["nombre"]
                self.estado_chat = "Pendiente de verificar"
                instrucciones = "Contacto ya guardado: /aceptar" if evento["conocida"] else "Compara ambas huellas por un canal fiable.\nSolo si coinciden: /aceptar VERIFICADA"
                self.detalle("Verificar contacto: " + self.contacto, "Tu huella:\n" + self.info_red["huella"] + "\n\nHuella del contacto:\n" + huella(evento["identidad"]) + "\n\n" + instrucciones + "\n/rechazar para cancelar. Ambos debéis aceptar.")
            elif evento.get("token") != self.token and not (
                tipo == "fin" and self.token is None and self.estado_chat == "Conectando"
            ):
                continue
            elif tipo == "conectado":
                self.contacto = evento["nombre"]
                self.estado_chat = "Conectado"
                self.limpiar_chat()
                for mensaje in evento.get("historial", []):
                    self.ids_mensajes.add(mensaje["id"])
                    self.escribir_chat(f"{mensaje['fecha']} · {mensaje['emisor']}: {mensaje['texto']}")
                self.escribir_chat("Conectado con " + self.contacto, MENTA)
                self.query_one("#red-vistas", ContentSwitcher).current = "chat"
                self.cabecera("Chat con " + self.contacto)
                self.atajos()
                if evento.get("error_historial"):
                    self.avisar(evento["error_historial"], error=True)
            elif tipo in ("mensaje", "enviado"):
                if evento["id"] not in self.ids_mensajes:
                    self.ids_mensajes.add(evento["id"])
                    autor = "Tú" if tipo == "enviado" else evento["nombre"]
                    self.escribir_chat(f"{autor}: {evento['texto']}", AQUA if tipo == "enviado" else TEXTO)
                    if tipo == "enviado":
                        self.escribir_chat("  ◷ Pendiente", DURAZNO, recibo=evento["id"])
                    else:
                        self.escribir_chat("  ✓ Verificado", MENTA)
                    if self.depuracion:
                        self.escribir_chat(f"  {ALGORITMOS} · cifrado: {evento['cifrado'][:24]}…", "dim")
                self.query_one("#red-vistas", ContentSwitcher).current = "chat"
                self.atajos()
            elif tipo == "entregado":
                self.confirmar_recepcion(evento["id"])
            elif tipo == "fin":
                self.terminar_conversacion()
                self.avisar("Conversación terminada: " + evento["motivo"])
        if eventos:
            self.actualizar_estado()


def main() -> None:
    parser = argparse.ArgumentParser(description="BlueCrypt: interfaz compacta en la terminal.")
    parser.add_argument("--datos", type=Path, help="Carpeta de cuentas y claves.")
    parser.add_argument("--puerto", type=int, default=0)
    parser.add_argument("--interfaz", help="IPv4 local de escucha.")
    parser.add_argument("--sin-color", action="store_true", help="Mostrar la interfaz en escala de grises.")
    parser.add_argument("--depuracion", action="store_true", help="Mostrar los algoritmos y un fragmento cifrado en el chat.")
    argumentos = parser.parse_args()
    if not 0 <= argumentos.puerto <= 65535:
        parser.error("El puerto debe estar entre 0 y 65535.")
    # Textual lee NO_COLOR al crear la aplicación. BlueCrypt usa su tema por defecto.
    if argumentos.sin_color:
        os.environ["NO_COLOR"] = "1"
    else:
        os.environ.pop("NO_COLOR", None)
    app = BlueCryptApp(
        argumentos.datos, puerto=argumentos.puerto, interfaz=argumentos.interfaz,
        depuracion=argumentos.depuracion,
    )
    try:
        app.run(inline=os.name != "nt")
    finally:
        app.liberar_sesion()


if __name__ == "__main__":
    main()
