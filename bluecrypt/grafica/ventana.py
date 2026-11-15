"""Ventana de consola gráfica; las operaciones lentas no bloquean Qt.

Los widgets se actualizan únicamente en el hilo principal. Cada tarea de base
de datos abre su propia conexión. El cierre espera a las tareas antes de liberar
las claves, y la misma instancia de Nodo sigue imponiendo la aceptación mutua.
"""

from contextlib import closing
from datetime import datetime
from pathlib import Path
import queue
import sqlite3

from PySide6.QtCore import QThread, QTime, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFormLayout, QFrame, QHBoxLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .. import contactos, servicio
from ..errores import ErrorBlueCrypt
from ..nodo import Nodo
from ..terminal import texto_visible
from .componentes import Mensaje, Verificacion, boton, etiqueta, huella_en_lineas


class Tarea(QThread):
    resultado = Signal(object)
    fallo = Signal(object)

    def __init__(self, funcion, parent):
        super().__init__(parent)
        self.funcion = funcion

    def run(self):
        try:
            self.resultado.emit((self, self.funcion()))
        except (ErrorBlueCrypt, OSError, sqlite3.Error, ValueError) as exc:
            self.fallo.emit((self, str(exc)))
        except Exception:
            self.fallo.emit((self, "No se pudo completar la operación. Revisa la instalación y vuelve a intentarlo."))
        finally:
            self.funcion = None


class Ventana(QMainWindow):
    def __init__(self, argumentos):
        super().__init__()
        self.argumentos = argumentos
        self.ruta = Path(argumentos.datos) / "bluecrypt.db"
        self.sesion = None
        self.nodo = None
        self.tareas = {}
        self.saliendo = False
        self.cerrar_ventana = False
        self.apagando = False
        self.ocupado = False
        self.enviando = False
        self.cargando_historial = False
        self.cargando_conversacion = False
        self.conversacion_token = None
        self.version_chat = 0
        self.eventos_pendientes = []
        self.registro = False
        self.dialogo = None
        self._lista_anterior = None
        self.mensajes = {}
        self.setWindowTitle("BlueCrypt · chat privado por Wi-Fi")
        self.resize(1120, 780)
        self.setMinimumSize(860, 620)
        self.paginas = QStackedWidget()
        self.setCentralWidget(self.paginas)
        self._crear_acceso()
        self._crear_chat()
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(100)
        self.temporizador.timeout.connect(self._eventos)
        self.busqueda = QTimer(self)
        self.busqueda.setInterval(1500)
        self.busqueda.timeout.connect(self.actualizar_usuarios)

    # Acceso: un panel compacto, tipografía de terminal y ningún anuncio sin login.
    def _crear_acceso(self):
        pagina = QWidget()
        exterior = QVBoxLayout(pagina)
        exterior.setContentsMargins(48, 32, 48, 32)
        marca = QHBoxLayout()
        marca.addWidget(etiqueta("bluecrypt_", "marca"))
        marca.addStretch()
        marca.addWidget(etiqueta("LOCAL NETWORK / PRIVATE MESSAGING", "subtitulo"))
        exterior.addLayout(marca)
        exterior.addStretch()
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumWidth(500)
        panel.setMaximumWidth(540)
        caja = QVBoxLayout(panel)
        caja.setContentsMargins(32, 32, 32, 32)
        caja.setSpacing(16)
        caja.addWidget(etiqueta("// TU IDENTIDAD SE QUEDA EN ESTE EQUIPO", "seccion"))
        self.titulo_acceso = etiqueta("> iniciar sesión", "titulo")
        caja.addWidget(self.titulo_acceso)
        caja.addWidget(etiqueta("Encuentra al otro usuario en tu Wi-Fi y abre una conversación privada.", "subtitulo", True))
        modos = QHBoxLayout()
        self.modo_login = boton("[ iniciar sesión ]", lambda: self._modo(False))
        self.modo_registro = boton("[ crear cuenta ]", lambda: self._modo(True))
        modos.addWidget(self.modo_login)
        modos.addWidget(self.modo_registro)
        caja.addLayout(modos)
        caja.addWidget(etiqueta("USUARIO", "seccion"))
        self.usuario = QLineEdit()
        self.usuario.setPlaceholderText("tu_nombre")
        self.usuario.setMaxLength(30)
        self.usuario.setAccessibleName("Nombre de usuario")
        caja.addWidget(self.usuario)
        caja.addWidget(etiqueta("CONTRASEÑA", "seccion"))
        self.clave = QLineEdit()
        self.clave.setEchoMode(QLineEdit.EchoMode.Password)
        self.clave.setMaxLength(72)
        self.clave.setAccessibleName("Contraseña")
        caja.addWidget(self.clave)
        self.repetida = QLineEdit()
        self.repetida.setEchoMode(QLineEdit.EchoMode.Password)
        self.repetida.setPlaceholderText("Repite la contraseña")
        self.repetida.setAccessibleName("Repetir contraseña")
        self.repetida.setMaxLength(72)
        self.repetida.hide()
        caja.addWidget(self.repetida)
        self.error_acceso = etiqueta("", "error", True)
        caja.addWidget(self.error_acceso)
        self.entrar = boton("[ entrar a la red ]", self.autenticar, True)
        caja.addWidget(self.entrar)
        caja.addWidget(etiqueta("Las contraseñas y claves privadas no se envían al otro equipo.", "subtitulo", True))
        exterior.addWidget(panel, alignment=Qt.AlignmentFlag.AlignHCenter)
        exterior.addStretch()
        exterior.addWidget(etiqueta("PYTHON / SIN SERVIDOR CENTRAL / UNA CONVERSACIÓN A LA VEZ", "subtitulo"),
                           alignment=Qt.AlignmentFlag.AlignHCenter)
        self.usuario.returnPressed.connect(self.clave.setFocus)
        self.clave.returnPressed.connect(self._enter_clave)
        self.repetida.returnPressed.connect(self.autenticar)
        self.paginas.addWidget(pagina)

    def _modo(self, registro):
        self.registro = registro
        self.repetida.setVisible(registro)
        self.titulo_acceso.setText("> crear identidad" if registro else "> iniciar sesión")
        self.entrar.setText("[ crear cuenta local ]" if registro else "[ entrar a la red ]")
        self.error_acceso.setText("Usa nombres distintos en cada equipo. Contraseña de 12 a 72 bytes UTF-8." if registro else "")
        self.clave.clear()
        self.repetida.clear()

    def _enter_clave(self):
        if self.registro:
            self.repetida.setFocus()
        else:
            self.autenticar()

    def _bloquear_acceso(self, bloquear):
        for widget in (self.entrar, self.modo_login, self.modo_registro,
                       self.usuario, self.clave, self.repetida):
            widget.setEnabled(not bloquear)

    def autenticar(self):
        if self.tareas or self.saliendo:
            return
        nombre, clave = self.usuario.text(), self.clave.text()
        registro = self.registro
        if registro and clave != self.repetida.text():
            self.error_acceso.setText("Las contraseñas no coinciden.")
            return
        self._bloquear_acceso(True)
        self.error_acceso.setText("Generando tu identidad…" if registro else "Desbloqueando claves locales…")
        self.clave.clear()
        self.repetida.clear()
        def trabajo():
            with closing(servicio.abrir_base(self.ruta)) as base:
                contactos.preparar(base)
                if registro:
                    servicio.registrar_usuario(base, nombre, clave)
                return servicio.iniciar_sesion(base, nombre, clave)
        self._tarea(trabajo, self._abrir_red, self._error_login)

    def _error_login(self, mensaje):
        self._bloquear_acceso(False)
        self.error_acceso.setText(texto_visible(mensaje))

    def _abrir_red(self, sesion):
        self.sesion = sesion
        if self.saliendo:
            return
        self.error_acceso.setText("Abriendo conexión y buscando usuarios…")
        def abrir():
            return Nodo(sesion, self.ruta, puerto=self.argumentos.puerto,
                        interfaz=self.argumentos.interfaz,
                        descubrir=not self.argumentos.sin_descubrimiento)
        self._tarea(abrir, self._red_abierta, self._error_red)

    def _error_red(self, mensaje):
        if self.sesion:
            servicio.cerrar_sesion(self.sesion)
        self.sesion = None
        self._error_login(mensaje)

    # Conversación: lista a la izquierda; lectura, estados y composición a la derecha.
    def _crear_chat(self):
        pagina = QWidget()
        exterior = QVBoxLayout(pagina)
        exterior.setContentsMargins(0, 0, 0, 0)
        exterior.setSpacing(0)
        cabecera = QFrame()
        cabecera.setObjectName("cabecera")
        fila = QHBoxLayout(cabecera)
        fila.setContentsMargins(24, 20, 24, 20)
        fila.addWidget(etiqueta("bluecrypt_", "marca"))
        fila.addStretch()
        self.perfil = etiqueta("", "subtitulo")
        fila.addWidget(self.perfil)
        fila.addSpacing(16)
        self.salir = boton("[ cerrar sesión ]", self.cerrar_sesion)
        fila.addWidget(self.salir)
        exterior.addWidget(cabecera)
        columnas = QHBoxLayout()
        columnas.setSpacing(0)
        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(280)
        izquierda = QVBoxLayout(lateral)
        izquierda.setContentsMargins(20, 24, 20, 20)
        izquierda.setSpacing(12)
        fila_lista = QHBoxLayout()
        fila_lista.addWidget(etiqueta("USUARIOS EN RED", "seccion"))
        fila_lista.addStretch()
        self.numero = etiqueta("00", "subtitulo")
        fila_lista.addWidget(self.numero)
        izquierda.addLayout(fila_lista)
        izquierda.addWidget(etiqueta("BlueCrypt en tu Wi-Fi", "subtitulo"))
        self.lista = QListWidget()
        self.lista.setAccessibleName("Usuarios descubiertos en la red")
        self.lista.itemSelectionChanged.connect(self._controles)
        izquierda.addWidget(self.lista, 1)
        self.sin_usuarios = etiqueta("Buscando otras instancias…\nAmbos debéis iniciar sesión.", "subtitulo", True)
        izquierda.addWidget(self.sin_usuarios)
        self.conectar = boton("[ conectar ]", self.conectar_seleccion, True)
        izquierda.addWidget(self.conectar)
        izquierda.addWidget(boton("[ actualizar lista ]", self.actualizar_usuarios))
        self.manual = boton("[ conectar por IP ]", self._dialogo_ip)
        izquierda.addWidget(self.manual)
        izquierda.addSpacing(16)
        izquierda.addWidget(etiqueta("TU IDENTIDAD", "seccion"))
        self.nombre_local = etiqueta("", envolver=True)
        izquierda.addWidget(self.nombre_local)
        izquierda.addWidget(boton("[ ver mi huella ]", self._mi_huella))
        self.historial_btn = boton("[ historial local ]", self._historial)
        izquierda.addWidget(self.historial_btn)
        self.efectos = QCheckBox("Efecto consola")
        self.efectos.setChecked(True)
        self.efectos.toggled.connect(self._cambiar_efectos)
        izquierda.addWidget(self.efectos)
        columnas.addWidget(lateral)
        derecha = QVBoxLayout()
        derecha.setContentsMargins(24, 24, 24, 16)
        derecha.setSpacing(16)
        cab_chat = QHBoxLayout()
        titulos = QVBoxLayout()
        self.titulo_chat = etiqueta("> esperando conexión", "titulo")
        self.estado = etiqueta("● SIN CONVERSACIÓN", "subtitulo")
        titulos.addWidget(self.titulo_chat)
        titulos.addWidget(self.estado)
        cab_chat.addLayout(titulos)
        cab_chat.addStretch()
        self.desconectar = boton("[ desconectar ]", self._desconectar)
        cab_chat.addWidget(self.desconectar)
        derecha.addLayout(cab_chat)
        self.aviso = etiqueta("", "aviso", True)
        self.aviso.hide()
        derecha.addWidget(self.aviso)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        contenido = QWidget()
        self.flujo = QVBoxLayout(contenido)
        self.flujo.setContentsMargins(0, 8, 8, 8)
        self.flujo.setSpacing(12)
        self.vacio = QWidget()
        centro = QVBoxLayout(self.vacio)
        centro.setContentsMargins(24, 24, 24, 24)
        centro.addStretch()
        centro.addWidget(etiqueta(">_", "marca"))
        self.titulo_vacio = etiqueta("Una conexión. Dos extremos.", "titulo", True)
        self.detalle_vacio = etiqueta("Selecciona un usuario y pulsa conectar.\nComparad las huellas, aceptad y empezad a escribir.", "subtitulo", True)
        centro.addWidget(self.titulo_vacio)
        centro.addWidget(self.detalle_vacio)
        centro.addSpacing(16)
        centro.addWidget(etiqueta("01 / descubre\n02 / verifica\n03 / conversa", "subtitulo"))
        centro.addStretch()
        self.flujo.addWidget(self.vacio, 1)
        self.flujo.addStretch()
        self.scroll.setWidget(contenido)
        derecha.addWidget(self.scroll, 1)
        editor = QFrame()
        editor.setObjectName("editor")
        entrada = QHBoxLayout(editor)
        entrada.setContentsMargins(0, 16, 0, 0)
        entrada.addWidget(etiqueta(">", "marca"))
        self.borrador = QLineEdit()
        self.borrador.setMaxLength(10000)
        self.borrador.setPlaceholderText("Conecta con un usuario para escribir…")
        self.borrador.setAccessibleName("Mensaje para el contacto conectado")
        self.borrador.returnPressed.connect(self.enviar)
        self.borrador.textChanged.connect(self._controles)
        entrada.addWidget(self.borrador, 1)
        self.enviar_btn = boton("[ enviar ]", self.enviar, True)
        entrada.addWidget(self.enviar_btn)
        derecha.addWidget(editor)
        derecha.addWidget(etiqueta("El efecto es visual. Cada mensaje se verifica antes de mostrarse.", "subtitulo", True))
        self.red_estado = etiqueta("", "subtitulo", True)
        derecha.addWidget(self.red_estado)
        columnas.addLayout(derecha, 1)
        exterior.addLayout(columnas, 1)
        self.paginas.addWidget(pagina)
        self._controles()

    def _red_abierta(self, nodo):
        self.nodo = nodo
        if self.saliendo:
            return
        self._bloquear_acceso(False)
        self.paginas.setCurrentIndex(1)
        self.perfil.setText(f"LOCAL / {self.sesion['nombre']}")
        self.nombre_local.setText(self.sesion["nombre"])
        direcciones = ", ".join(nodo.descubrimiento.direcciones) if nodo.descubrimiento else "conexión manual"
        self.red_estado.setText(f"RED / {direcciones}  ·  TCP {nodo.puerto}")
        if nodo.aviso:
            self._avisar(nodo.aviso)
        self.temporizador.start()
        self.busqueda.start()
        self._lista_anterior = None
        self.actualizar_usuarios()
        self._controles()

    def _controles(self):
        activa = bool(self.nodo and self.conversacion_token and not self.cargando_conversacion)
        disponible = bool(self.nodo and not self.saliendo)
        self.conectar.setEnabled(disponible and not self.ocupado and bool(self.lista.selectedItems()))
        self.manual.setEnabled(disponible and not self.ocupado)
        self.desconectar.setEnabled(disponible and self.ocupado)
        self.borrador.setEnabled(disponible and activa and not self.enviando)
        self.enviar_btn.setEnabled(disponible and activa and not self.enviando and bool(self.borrador.text().strip()))
        self.historial_btn.setEnabled(disponible and not self.cargando_historial)

    def actualizar_usuarios(self):
        if not self.nodo or self.saliendo:
            return
        usuarios = self.nodo.usuarios()
        if usuarios == self._lista_anterior:
            return
        seleccion = self.lista.currentItem()
        huella = seleccion.data(Qt.ItemDataRole.UserRole)["huella"] if seleccion else None
        self.lista.clear()
        for usuario in usuarios:
            item = QListWidgetItem(f"● {usuario['nombre']}\n  anunciado en la red")
            item.setData(Qt.ItemDataRole.UserRole, usuario)
            item.setToolTip(f"{usuario['direcciones'][0]}:{usuario['puerto']}\nIdentidad por verificar al conectar")
            self.lista.addItem(item)
            if usuario["huella"] == huella:
                self.lista.setCurrentItem(item)
        self.numero.setText(f"{len(usuarios):02d}")
        self.sin_usuarios.setVisible(not usuarios)
        self.sin_usuarios.setText("Ningún usuario anunciado.\nEl otro equipo debe tener la app abierta y la sesión iniciada.")
        self._lista_anterior = usuarios
        self._controles()

    def conectar_seleccion(self):
        item = self.lista.currentItem()
        if item and not self.ocupado:
            usuario = item.data(Qt.ItemDataRole.UserRole)
            self._conectar(usuario["direcciones"][0], usuario["puerto"], usuario["huella"])

    def _conectar(self, ip, puerto, huella=None):
        try:
            self.nodo.conectar(ip, puerto, huella)
            self.ocupado = True
            self.estado.setText("● CONECTANDO / esperando identidad")
            self.aviso.hide()
        except (ErrorBlueCrypt, OSError) as exc:
            self._avisar(str(exc))
        self._controles()

    def _dialogo_ip(self):
        dialogo = QDialog(self)
        dialogo.setWindowTitle("BlueCrypt · conexión manual")
        caja = QVBoxLayout(dialogo)
        caja.setContentsMargins(24, 24, 24, 24)
        caja.setSpacing(16)
        caja.addWidget(etiqueta("> conectar por IP", "titulo"))
        caja.addWidget(etiqueta("Usa la dirección y el puerto que aparecen en el otro equipo.", "subtitulo", True))
        formulario = QFormLayout()
        ip, puerto = QLineEdit(), QLineEdit()
        ip.setPlaceholderText("192.168.1.20")
        puerto.setPlaceholderText("43123")
        formulario.addRow("IPv4", ip)
        formulario.addRow("Puerto TCP", puerto)
        caja.addLayout(formulario)
        error = etiqueta("", "error", True)
        caja.addWidget(error)
        def conectar():
            try:
                valor = int(puerto.text())
                import ipaddress
                ipaddress.IPv4Address(ip.text())
                if not 1 <= valor <= 65535:
                    raise ValueError()
            except ValueError:
                error.setText("Indica una IPv4 válida y un puerto entre 1 y 65535.")
                return
            self._conectar(ip.text(), valor)
            dialogo.accept()
        caja.addWidget(boton("[ solicitar conexión ]", conectar, True))
        dialogo.exec()

    def _mi_huella(self):
        if not self.nodo:
            return
        dialogo = QDialog(self)
        dialogo.setWindowTitle("BlueCrypt · mi identidad")
        caja = QVBoxLayout(dialogo)
        caja.setContentsMargins(24, 24, 24, 24)
        caja.setSpacing(16)
        caja.addWidget(etiqueta("> tu huella de identidad", "titulo"))
        codigo = etiqueta(huella_en_lineas(self.nodo.identidad))
        codigo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        caja.addWidget(codigo)
        caja.addWidget(etiqueta("Compárala con la que ve tu contacto. No contiene claves privadas.", "subtitulo", True))
        caja.addWidget(boton("[ copiar huella ]", lambda: QApplication.clipboard().setText(contactos.huella(self.nodo.identidad))))
        caja.addWidget(boton("[ cerrar ]", dialogo.accept, True))
        dialogo.exec()

    def _solicitud(self, evento):
        self.ocupado = True
        self.estado.setText("● VERIFICACIÓN / aceptación pendiente")
        dialogo = Verificacion(evento, self.nodo.identidad, self)
        self.dialogo = dialogo
        dialogo.finished.connect(lambda resultado: self._responder(dialogo, resultado))
        dialogo.open()
        self._controles()

    def _responder(self, dialogo, resultado):
        if self.dialogo is not dialogo:
            dialogo.deleteLater()
            return
        self.dialogo = None
        if self.nodo and not self.saliendo:
            try:
                self.nodo.responder(dialogo.token, resultado == QDialog.DialogCode.Accepted)
                self.estado.setText("● ESPERANDO / aceptación del otro usuario")
            except ErrorBlueCrypt as exc:
                self._avisar(str(exc))
        dialogo.deleteLater()

    def _cerrar_dialogo(self):
        if self.dialogo:
            dialogo, self.dialogo = self.dialogo, None
            dialogo.reject()

    def _eventos(self):
        if not self.nodo or self.saliendo:
            return
        for _ in range(64):
            try:
                evento = self.nodo.eventos.get_nowait()
            except queue.Empty:
                break
            tipo = evento["tipo"]
            if tipo == "solicitud":
                self._solicitud(evento)
            elif tipo == "conectado":
                self._vaciar_chat()
                self.conversacion_token = evento["token"]
                self.titulo_chat.setText(f"> conversación / {evento['nombre']}")
                self.estado.setText("● CONECTADO / cargando historial verificado…")
                self.borrador.setPlaceholderText("Escribe un mensaje y pulsa Enter…")
                self.aviso.hide()
                self._cargar_conversacion(evento["nombre"])
            elif tipo in ("mensaje", "enviado"):
                if tipo == "mensaje" and evento.get("verificado") is not True:
                    self._avisar("MENSAJE RECHAZADO · falta la verificación de seguridad", True)
                    continue
                self._evento_chat(evento)
            elif tipo == "entregado":
                self._evento_chat(evento)
            elif tipo == "fin":
                if self.conversacion_token and evento["token"] != self.conversacion_token:
                    continue
                self._cerrar_dialogo()
                self._vaciar_chat()
                self.ocupado = False
                self.estado.setText("● DESCONECTADO / puedes elegir otro usuario")
                prefijo = "CONEXIÓN RECHAZADA · " if evento.get("rechazo") else "Conexión cerrada: "
                self._avisar(prefijo + evento["motivo"], evento.get("rechazo", False))
            self._controles()

    def _evento_chat(self, evento):
        if not self.conversacion_token or evento.get("token") != self.conversacion_token:
            return
        if self.cargando_conversacion:
            self.eventos_pendientes.append(evento)
            return
        if evento["tipo"] == "entregado":
            if evento["id"] in self.mensajes:
                self.mensajes[evento["id"]].entregado()
        else:
            self._agregar_mensaje(evento, evento["tipo"] == "enviado")

    def _cargar_conversacion(self, nombre):
        self.cargando_conversacion = True
        version, token = self.version_chat, self.conversacion_token
        sesion = dict(self.sesion)
        self.titulo_vacio.setText("Conversación privada abierta.")
        self.detalle_vacio.setText("Verificando el historial guardado con este contacto…")
        def cargar():
            with closing(servicio.abrir_base(self.ruta)) as base:
                return contactos.historial(base, sesion, nombre_contacto=nombre)
        def vigente():
            return not self.saliendo and self.version_chat == version and self.conversacion_token == token
        def mostrar(mensajes):
            if not vigente():
                return
            for mensaje in mensajes[-150:]:
                self._agregar_mensaje({**mensaje, "nombre": mensaje["emisor"]},
                                     mensaje["emisor"] == sesion["nombre"], desde_historial=True)
            self.cargando_conversacion = False
            pendientes, self.eventos_pendientes = self.eventos_pendientes, []
            for evento in pendientes:
                self._evento_chat(evento)
            self.estado.setText("● CONECTADO / identidad verificada")
            self.detalle_vacio.setText("No hay mensajes anteriores con este contacto.\nYa podéis empezar a escribir.")
            self._controles()
            self._bajar()
        def error(mensaje):
            if vigente():
                self._desconectar()
                self._avisar("HISTORIAL RECHAZADO · " + mensaje, True)
        self._tarea(cargar, mostrar, error)

    def _agregar_mensaje(self, evento, enviado, desde_historial=False):
        if evento["id"] in self.mensajes:
            return
        self.vacio.hide()
        hora = (datetime.fromisoformat(evento["fecha"]).astimezone().strftime("%H:%M")
                if desde_historial else QTime.currentTime().toString("HH:mm"))
        widget = Mensaje(evento.get("nombre", "Tú"), texto_visible(evento["texto"]),
                         evento.get("cifrado", ""), enviado,
                         self.efectos.isChecked() and not desde_historial,
                         hora=hora, historial=desde_historial)
        widget.setMaximumWidth(680)
        widget.setMinimumWidth(320)
        self.flujo.insertWidget(self.flujo.count() - 1, widget)
        self.mensajes[evento["id"]] = widget
        if len(self.mensajes) > 150:
            primero = next(iter(self.mensajes))
            antiguo = self.mensajes.pop(primero)
            self.flujo.removeWidget(antiguo)
            antiguo.deleteLater()
        QTimer.singleShot(0, self._bajar)

    def _bajar(self):
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())

    def enviar(self):
        if not self.enviar_btn.isEnabled() or not self.nodo:
            return
        texto = self.borrador.text()
        version, token, nodo = self.version_chat, self.conversacion_token, self.nodo
        self.enviando = True
        self._controles()
        def enviado(_):
            if self.version_chat != version:
                return
            self.borrador.clear()
            self.enviando = False
            self._controles()
            self.borrador.setFocus()
        def error(mensaje):
            if self.version_chat != version:
                return
            self.enviando = False
            self._avisar(mensaje)
            self._controles()
        self._tarea(lambda: nodo.enviar(texto, token_esperado=token), enviado, error)

    def _cambiar_efectos(self, activado):
        if not activado:
            for mensaje in self.mensajes.values():
                mensaje.finalizar()

    def _desconectar(self):
        if self.nodo:
            self.nodo.desconectar()
            self._cerrar_dialogo()
            self._vaciar_chat()
            self.estado.setText("● CERRANDO CONVERSACIÓN")
            self._controles()

    def _historial(self):
        if self.saliendo or not self.sesion or self.cargando_historial:
            return
        self.cargando_historial = True
        self.historial_btn.setEnabled(False)
        def cargar():
            with closing(servicio.abrir_base(self.ruta)) as base:
                return contactos.historial(base, self.sesion)
        def mostrar(mensajes):
            self.cargando_historial = False
            if self.saliendo:
                return
            dialogo = QDialog(self)
            dialogo.setWindowTitle("BlueCrypt · historial verificado")
            dialogo.resize(700, 560)
            caja = QVBoxLayout(dialogo)
            caja.setContentsMargins(24, 24, 24, 24)
            caja.addWidget(etiqueta("> historial local", "titulo"))
            caja.addWidget(etiqueta("Últimos 100 mensajes verificados. Los envíos guardados no acreditan recepción.", "subtitulo", True))
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            contenido = QWidget()
            flujo = QVBoxLayout(contenido)
            for mensaje in mensajes[-100:]:
                flujo.addWidget(etiqueta(
                    f"{mensaje['fecha']}\n{mensaje['emisor']} → {mensaje['receptor']}\n{texto_visible(mensaje['texto'])}",
                    envolver=True))
            if not mensajes:
                flujo.addWidget(etiqueta("Todavía no hay mensajes de red guardados.", "subtitulo"))
            flujo.addStretch()
            scroll.setWidget(contenido)
            caja.addWidget(scroll)
            caja.addWidget(boton("[ cerrar ]", dialogo.accept))
            self.historial_btn.setEnabled(True)
            dialogo.exec()
            dialogo.deleteLater()
        def error(mensaje):
            self.cargando_historial = False
            self._controles()
            self._avisar(mensaje)
        self._tarea(cargar, mostrar, error)

    def _avisar(self, mensaje, rechazo=False):
        self.aviso.setText(texto_visible(mensaje))
        self.aviso.setProperty("rechazo", rechazo)
        self.aviso.style().unpolish(self.aviso)
        self.aviso.style().polish(self.aviso)
        self.aviso.show()

    def _tarea(self, funcion, exito=None, error=None):
        tarea = Tarea(funcion, self)
        self.tareas[tarea] = (exito, error or self._avisar)
        tarea.resultado.connect(self._resultado)
        tarea.fallo.connect(self._fallo)
        tarea.finished.connect(self._terminada)
        tarea.start()

    @Slot(object)
    def _resultado(self, paquete):
        tarea, valor = paquete
        exito, _ = self.tareas[tarea]
        if exito:
            exito(valor)

    @Slot(object)
    def _fallo(self, paquete):
        tarea, mensaje = paquete
        _, error = self.tareas[tarea]
        error(mensaje)

    @Slot()
    def _terminada(self):
        tarea = self.sender()
        self.tareas.pop(tarea, None)
        tarea.deleteLater()
        if self.saliendo:
            self._continuar_salida()

    def cerrar_sesion(self):
        self.saliendo = True
        self.temporizador.stop()
        self.busqueda.stop()
        self._cerrar_dialogo()
        self.salir.setEnabled(False)
        self.estado.setText("● CERRANDO SESIÓN…")
        self._bloquear_acceso(True)
        self._controles()
        self._continuar_salida()

    def _continuar_salida(self):
        if self.tareas or self.apagando:
            return
        if self.nodo:
            self.apagando = True
            self._tarea(self.nodo.cerrar, self._limpiar_sesion, self._error_cierre)
        else:
            self._limpiar_sesion()

    def _error_cierre(self, mensaje):
        self._avisar(mensaje)
        self._limpiar_sesion()

    def _limpiar_sesion(self, _=None):
        self.nodo = None
        if self.sesion:
            servicio.cerrar_sesion(self.sesion)
        self.sesion = None
        self.ocupado = False
        self.enviando = False
        self.cargando_historial = False
        self._vaciar_chat()
        self.lista.clear()
        self._lista_anterior = None
        self.aviso.hide()
        self.titulo_chat.setText("> esperando conexión")
        self.estado.setText("● SIN CONVERSACIÓN")
        self.paginas.setCurrentIndex(0)
        self.error_acceso.setText("")
        self.salir.setEnabled(True)
        self._bloquear_acceso(False)
        if self.cerrar_ventana:
            QTimer.singleShot(0, self.close)
        else:
            self.saliendo = False
            self.apagando = False

    def _limpiar_mensajes(self):
        for mensaje in self.mensajes.values():
            mensaje.temporizador.stop()
            mensaje.hide()
            self.flujo.removeWidget(mensaje)
            mensaje.deleteLater()
        self.mensajes.clear()
        self.vacio.show()

    def _vaciar_chat(self):
        self.version_chat += 1
        self.conversacion_token = None
        self.cargando_conversacion = False
        self.eventos_pendientes.clear()
        self.enviando = False
        self._limpiar_mensajes()
        self.borrador.clear()
        self.borrador.setPlaceholderText("Conecta con un usuario para escribir…")
        self.titulo_chat.setText("> esperando conexión")
        self.titulo_vacio.setText("Una conexión. Dos extremos.")
        self.detalle_vacio.setText("Selecciona un usuario y pulsa conectar.\nComparad las huellas, aceptad y empezad a escribir.")

    def closeEvent(self, evento):
        if self.nodo or self.tareas or self.sesion:
            evento.ignore()
            self.cerrar_ventana = True
            self.cerrar_sesion()
        else:
            evento.accept()
