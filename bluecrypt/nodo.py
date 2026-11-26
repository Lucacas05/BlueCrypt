"""Coordina una conversación por IP y su historial cifrado."""

from contextlib import closing
from dataclasses import dataclass, field
import ipaddress
import queue
import socket
import sqlite3
import threading
import uuid

from . import contactos, servicio
from .errores import ErrorBlueCrypt
from .red import Canal


@dataclass
class _Conversacion:
    socket: socket.socket
    ip: str | None = None
    entrante: bool = False
    token: str = field(default_factory=lambda: uuid.uuid4().hex)
    decision: threading.Event = field(default_factory=threading.Event)
    aceptar: bool = False
    lista: bool = False
    canal: Canal | None = None
    pendientes: set = field(default_factory=set)
    cancelada: bool = False


class Nodo:
    # Crea el nodo local y abre el puerto donde escuchamos conexiones.
    def __init__(self, sesion, ruta, puerto=0, interfaz=None):
        self.sesion = dict(sesion)
        self.ruta = ruta
        self.identidad = contactos.identidad_local(self.sesion)
        self.eventos = queue.Queue(maxsize=256)
        self._bloqueo = threading.RLock()
        self._actual = None
        # IP que hemos rechazado en esta sesión; no pueden volver a ocupar el hueco.
        self._bloqueadas = set()
        self._cerrado = threading.Event()
        self._hilos = []
        self.servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            # Si el puerto es 0, el sistema elige uno libre y lo consultamos al arrancar.
            self.servidor.bind((interfaz or "0.0.0.0", puerto))
            self.servidor.listen(4)
            self.servidor.settimeout(0.5)
            self.puerto = self.servidor.getsockname()[1]
            self._lanzar(self._escuchar)
        except BaseException:
            self.servidor.close()
            raise

    # Inicia un hilo de trabajo y guarda su referencia mientras sigue activo.
    def _lanzar(self, funcion, *args):
        hilo = threading.Thread(target=funcion, args=args, daemon=True)
        with self._bloqueo:
            self._hilos = [anterior for anterior in self._hilos if anterior.is_alive()]
            self._hilos.append(hilo)
            hilo.start()

    # Pone un aviso en la cola para que la aplicación pueda recogerlo.
    def _evento(self, tipo, **datos):
        try:
            self.eventos.put_nowait({"tipo": tipo, **datos})
        except queue.Full as exc:
            raise ErrorBlueCrypt("Demasiados eventos pendientes; conversación cerrada.") from exc

    # Reserva el socket para una conversación, incluida la espera hasta que se acepte.
    def _reservar(self, canal, ip=None, entrante=False):
        with self._bloqueo:
            ocupado = self._actual is not None or self._cerrado.is_set()
            if ocupado or ip in self._bloqueadas:
                canal.close()
                return None
            actual = _Conversacion(canal, ip, entrante)
            self._actual = actual
            return actual

    # Espera conexiones entrantes y lanza un hilo para atender cada conexión admitida.
    def _escuchar(self):
        while not self._cerrado.is_set():
            try:
                canal, origen = self.servidor.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            actual = self._reservar(canal, origen[0], entrante=True)
            if actual is not None:
                self._lanzar(self._conversar, actual)

    # Valida la IP y el puerto y arranca la conexión al otro equipo.
    def conectar(self, direccion, puerto):
        try:
            direccion = str(ipaddress.IPv4Address(direccion))
            if type(puerto) is not int or not 1 <= puerto <= 65535:
                raise ValueError()
        except ValueError as exc:
            raise ErrorBlueCrypt("Indica una IPv4 y un puerto entre 1 y 65535.") from exc
        canal = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        canal.settimeout(3)
        with self._bloqueo:
            # Una solicitud entrante sin aceptar no puede impedirnos llamar a quien queremos.
            pendiente = self._actual
            if pendiente is not None and pendiente.entrante and not pendiente.lista:
                self._cancelar(pendiente)
                self._actual = None
        actual = self._reservar(canal)
        if actual is None:
            raise ErrorBlueCrypt("Ya hay una solicitud o conversación. Desconecta primero.")
        self._lanzar(self._conversar, actual, (direccion, puerto))

    # Registra si aceptamos o rechazamos la solicitud pendiente.
    def responder(self, token, aceptar):
        with self._bloqueo:
            actual = self._actual
            # El token nos asegura que la respuesta va a la solicitud correcta.
            if actual is None or actual.token != token or actual.lista or actual.decision.is_set():
                raise ErrorBlueCrypt("La solicitud ya no está disponible.")
            actual.aceptar = bool(aceptar)
            if not aceptar and actual.entrante:
                self._bloqueadas.add(actual.ip)
            actual.decision.set()

    # Coordina la identificación, la aceptación y la recepción de mensajes y recibos.
    def _conversar(self, actual, destino=None):
        iniciador = destino is not None
        try:
            if iniciador:
                actual.socket.connect(destino)
            canal = Canal(actual.socket, self.sesion, iniciador)
            actual.canal = canal
            identidad = canal.identificar()
            nombre = identidad["nombre"]
            propietario = self.sesion["nombre"]
            # Este hilo abre su propia conexión a SQLite para guardar los mensajes que recibe.
            with closing(servicio.abrir_base(self.ruta)) as base:
                contactos.preparar(base)
                conocida = contactos.comprobar_contacto(base, propietario, identidad)
                self._evento("solicitud", token=actual.token, identidad=identidad,
                             conocida=conocida, entrante=not iniciador)
                if not actual.decision.wait(120):
                    raise ErrorBlueCrypt("La solicitud caducó sin aceptación.")
                canal.confirmar(actual.aceptar)
                # Guardamos el contacto cuando los dos han aceptado.
                contactos.confiar(base, propietario, identidad)
                with self._bloqueo:
                    actual.lista = True
                self._evento("conectado", token=actual.token, nombre=nombre)
                while not self._cerrado.is_set():
                    tipo, contenido = canal.recibir()
                    if tipo == "mensaje":
                        # Comprobamos y guardamos el sobre antes de mostrarlo y mandar el recibo.
                        texto = contactos.guardar_mensaje(base, self.sesion, identidad, contenido, True)
                        self._evento("mensaje", token=actual.token, nombre=nombre, texto=texto,
                                     id=contenido["id"], cifrado=contenido["cifrado"], verificado=True)
                        canal.enviar("recibo", contenido["id"])
                    else:
                        # Un recibo tiene que corresponder a un envío que todavía esté pendiente.
                        with self._bloqueo:
                            if not isinstance(contenido, str) or contenido not in actual.pendientes:
                                raise ErrorBlueCrypt("Confirmación de recepción inesperada.")
                            actual.pendientes.remove(contenido)
                        self._evento("entregado", token=actual.token, id=contenido)
        except (OSError, EOFError, ErrorBlueCrypt, sqlite3.Error) as exc:
            if not self._cerrado.is_set() and not actual.cancelada:
                try:
                    self._evento("fin", token=actual.token, motivo=str(exc),
                                 rechazo=isinstance(exc, ErrorBlueCrypt))
                except ErrorBlueCrypt:
                    pass
        finally:
            # Liberamos la conexión para poder iniciar otra, incluso si hubo un error.
            if actual.canal:
                actual.canal.cerrar()
            else:
                actual.socket.close()
            with self._bloqueo:
                if self._actual is actual:
                    self._actual = None

    # Prepara el sobre, lo guarda en el historial y lo manda al contacto.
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

    # Corta una conversación o solicitud; si es silenciosa, la interfaz no recibe el fin.
    @staticmethod
    def _cancelar(actual, silenciosa=True):
        actual.cancelada = silenciosa
        actual.lista = False
        actual.aceptar = False
        actual.decision.set()
        if actual.canal:
            actual.canal.cerrar()
        else:
            actual.socket.close()

    # Cancela la solicitud o cierra la conversación que está abierta.
    def desconectar(self):
        with self._bloqueo:
            if self._actual:
                self._cancelar(self._actual, silenciosa=False)

    # Detiene la escucha, espera a los hilos y limpia la copia local de la sesión.
    def cerrar(self):
        self._cerrado.set()
        self.servidor.close()
        self.desconectar()
        for hilo in list(self._hilos):
            hilo.join(timeout=4)
        self.sesion.clear()
