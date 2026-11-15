"""Coordina una única conversación, el descubrimiento y el historial local."""

from contextlib import closing
from dataclasses import dataclass, field
import ipaddress
import queue
import socket
import sqlite3
import threading
import uuid

from . import contactos, servicio
from .descubrimiento import Descubrimiento
from .errores import ErrorBlueCrypt
from .red import Canal


@dataclass
class _Conversacion:
    socket: socket.socket
    token: str = field(default_factory=lambda: uuid.uuid4().hex)
    decision: threading.Event = field(default_factory=threading.Event)
    aceptar: bool = False
    lista: bool = False
    canal: Canal | None = None
    pendientes: set = field(default_factory=set)


class Nodo:
    def __init__(self, sesion, ruta, puerto=0, interfaz=None, descubrir=True):
        self.sesion = dict(sesion)
        self.ruta = ruta
        self.identidad = contactos.identidad_local(self.sesion)
        self.eventos = queue.Queue(maxsize=256)
        self._bloqueo = threading.RLock()
        self._actual = None
        self._cerrado = threading.Event()
        self._hilos = []
        self.descubrimiento = None
        self.aviso = None
        self.servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.servidor.bind((interfaz or "0.0.0.0", puerto))
            self.servidor.listen(4)
            self.servidor.settimeout(0.5)
            self.puerto = self.servidor.getsockname()[1]
            if descubrir:
                try:
                    self.descubrimiento = Descubrimiento(self.identidad, self.puerto, interfaz)
                except (OSError, ErrorBlueCrypt) as exc:
                    self.aviso = f"No se pudo iniciar Bonjour: {exc}. Puedes conectar por IP."
            self._lanzar(self._escuchar)
        except BaseException:
            self.servidor.close()
            raise

    def _lanzar(self, funcion, *args):
        hilo = threading.Thread(target=funcion, args=args, daemon=True)
        with self._bloqueo:
            self._hilos = [anterior for anterior in self._hilos if anterior.is_alive()]
            self._hilos.append(hilo)
            hilo.start()

    def _evento(self, tipo, **datos):
        try:
            self.eventos.put_nowait({"tipo": tipo, **datos})
        except queue.Full as exc:
            raise ErrorBlueCrypt("Demasiados eventos pendientes; conversación cerrada.") from exc

    def _reservar(self, canal):
        with self._bloqueo:
            if self._actual is not None or self._cerrado.is_set():
                canal.close()
                return None
            actual = _Conversacion(canal)
            self._actual = actual
            return actual

    def _escuchar(self):
        while not self._cerrado.is_set():
            try:
                canal, _ = self.servidor.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            actual = self._reservar(canal)
            if actual:
                self._lanzar(self._conversar, actual, False, None, None)

    def conectar(self, direccion, puerto, huella_esperada=None):
        try:
            direccion = str(ipaddress.IPv4Address(direccion))
            if type(puerto) is not int or not 1 <= puerto <= 65535:
                raise ValueError()
        except ValueError as exc:
            raise ErrorBlueCrypt("Indica una IPv4 y un puerto entre 1 y 65535.") from exc
        canal = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        canal.settimeout(3)
        actual = self._reservar(canal)
        if actual is None:
            raise ErrorBlueCrypt("Ya hay una solicitud o conversación. Desconecta primero.")
        self._lanzar(self._conversar, actual, True, (direccion, puerto), huella_esperada)

    def responder(self, token, aceptar):
        with self._bloqueo:
            actual = self._actual
            if actual is None or actual.token != token or actual.lista or actual.decision.is_set():
                raise ErrorBlueCrypt("La solicitud ya no está disponible.")
            actual.aceptar = bool(aceptar)
            actual.decision.set()

    def _conversar(self, actual, iniciador, destino, huella_esperada):
        try:
            if iniciador:
                actual.socket.connect(destino)
            actual.canal = Canal(actual.socket, self.sesion, iniciador)
            identidad = actual.canal.identificar()
            if huella_esperada is not None and contactos.huella(identidad) != huella_esperada:
                raise ErrorBlueCrypt("La identidad no coincide con el anuncio seleccionado.")
            with closing(servicio.abrir_base(self.ruta)) as base:
                contactos.preparar(base)
                conocida = contactos.comprobar_contacto(base, self.sesion["nombre"], identidad)
                self._evento("solicitud", token=actual.token, identidad=identidad,
                             conocida=conocida, entrante=not iniciador)
                if not actual.decision.wait(120):
                    raise ErrorBlueCrypt("La solicitud caducó sin aceptación.")
                actual.canal.confirmar(actual.aceptar)
                contactos.confiar(base, self.sesion["nombre"], identidad)
                with self._bloqueo:
                    actual.lista = True
                self._evento("conectado", token=actual.token, nombre=identidad["nombre"])
                while not self._cerrado.is_set():
                    tipo, contenido = actual.canal.recibir()
                    if tipo == "mensaje":
                        texto = contactos.guardar_mensaje(base, self.sesion, identidad, contenido, True)
                        self._evento("mensaje", token=actual.token, nombre=identidad["nombre"], texto=texto,
                                     id=contenido["id"], cifrado=contenido["cifrado"], verificado=True)
                        actual.canal.enviar("recibo", contenido["id"])
                    else:
                        with self._bloqueo:
                            if not isinstance(contenido, str) or contenido not in actual.pendientes:
                                raise ErrorBlueCrypt("Confirmación de recepción inesperada.")
                            actual.pendientes.remove(contenido)
                        self._evento("entregado", token=actual.token, id=contenido)
        except (OSError, EOFError, ErrorBlueCrypt, sqlite3.Error) as exc:
            if not self._cerrado.is_set():
                try:
                    self._evento("fin", token=actual.token, motivo=str(exc),
                                 rechazo=isinstance(exc, ErrorBlueCrypt))
                except ErrorBlueCrypt:
                    pass
        finally:
            if actual.canal:
                actual.canal.cerrar()
            else:
                actual.socket.close()
            with self._bloqueo:
                if self._actual is actual:
                    self._actual = None

    def enviar(self, texto, token_esperado=None):
        with self._bloqueo:
            actual = self._actual
            if actual is None or not actual.lista:
                raise ErrorBlueCrypt("Primero conecta y acepta una conversación.")
            if token_esperado is not None and actual.token != token_esperado:
                raise ErrorBlueCrypt("La conversación de este mensaje ya ha terminado.")
            if len(actual.pendientes) >= 128:
                raise ErrorBlueCrypt("Espera las confirmaciones antes de enviar más mensajes.")
            sobre = contactos.crear_mensaje(self.sesion, actual.canal.remota, texto)
            # La copia local no acredita entrega; solo el recibo firmado del otro equipo.
            with closing(servicio.abrir_base(self.ruta)) as base:
                contactos.guardar_mensaje(base, self.sesion, actual.canal.remota, sobre, False)
            actual.pendientes.add(sobre["id"])
            try:
                actual.canal.enviar("mensaje", sobre)
            except OSError as exc:
                actual.canal.cerrar()
                raise ErrorBlueCrypt("Falló el envío. La copia local no acredita entrega.") from exc
            self._evento("enviado", token=actual.token, id=sobre["id"], texto=texto, cifrado=sobre["cifrado"])
            return sobre["id"]

    def usuarios(self):
        return self.descubrimiento.usuarios() if self.descubrimiento else []

    def desconectar(self):
        with self._bloqueo:
            actual = self._actual
            if actual:
                actual.lista = False
                actual.aceptar = False
                actual.decision.set()
                if actual.canal:
                    actual.canal.cerrar()
                else:
                    actual.socket.close()

    def cerrar(self):
        self._cerrado.set()
        self.servidor.close()
        self.desconectar()
        if self.descubrimiento:
            self.descubrimiento.cerrar()
        for hilo in list(self._hilos):
            hilo.join(timeout=4)
        self.sesion.clear()
