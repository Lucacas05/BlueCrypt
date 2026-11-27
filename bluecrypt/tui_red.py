"""Comandos y eventos del chat visual. SQLite se usa en un solo hilo de trabajo."""

from ipaddress import IPv4Address
import queue
import socket

from . import contactos, servicio
from .errores import ErrorBlueCrypt
from .nodo import Nodo


def _ipv4_local(interfaz):
    if interfaz != "0.0.0.0":
        return interfaz

    try:
        # UDP selecciona la ruta y la IP de origen sin enviar ningún paquete.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as ruta:
            ruta.connect(("192.0.2.1", 9))
            return ruta.getsockname()[0]
    except OSError:
        try:
            direcciones = socket.gethostbyname_ex(socket.gethostname())[2]
        except OSError:
            return None
        for direccion in direcciones:
            ip = IPv4Address(direccion)
            if not ip.is_loopback and not ip.is_unspecified:
                return direccion
        return None


class RedVisual:
    def __init__(self, sesion, ruta, *, puerto=0, interfaz=None):
        self.sesion = sesion
        self.solicitud = None
        self.conexion = servicio.abrir_base(ruta)
        try:
            contactos.preparar(self.conexion)
            self.nodo = Nodo(sesion, ruta, puerto=puerto, interfaz=interfaz)
        except BaseException:
            self.conexion.close()
            raise

    def inicio(self):
        interfaz = self.nodo.servidor.getsockname()[0]
        return {
            "puerto": self.nodo.puerto,
            "ipv4": _ipv4_local(interfaz),
            "huella": contactos.huella(self.nodo.identidad),
        }

    def eventos(self):
        eventos = []
        while True:
            try:
                evento = self.nodo.eventos.get_nowait()
            except queue.Empty:
                return eventos
            tipo = evento["tipo"]
            if tipo == "solicitud":
                self.solicitud = evento
            elif tipo in ("conectado", "fin"):
                if self.solicitud and self.solicitud["token"] == evento["token"]:
                    self.solicitud = None
            if tipo == "conectado":
                try:
                    evento["historial"] = contactos.historial(
                        self.conexion, self.sesion, evento["nombre"]
                    )[-150:]
                except ErrorBlueCrypt as error:
                    evento["error_historial"] = str(error)
            eventos.append(evento)

    def comando(self, linea, token=None):
        if not linea.strip():
            return []
        if not linea.startswith("/"):
            if token is None:
                raise ErrorBlueCrypt("Primero conecta y acepta una conversación.")
            self.nodo.enviar(linea, token_esperado=token)
            return []

        partes = linea.split()
        comando, args = partes[0], partes[1:]
        if comando == "/ip" and len(args) == 2:
            try:
                puerto = int(args[1])
            except ValueError as exc:
                raise ErrorBlueCrypt("El puerto debe ser un número.") from exc
            self.nodo.conectar(args[0], puerto)
            # Si había una solicitud entrante sin aceptar, el nodo la ha cancelado.
            self.solicitud = None
            return ["Conectando por IP. Compara las huellas antes de aceptar."]
        aceptar = comando == "/aceptar" and args in ([], ["VERIFICADA"])
        rechazar = comando == "/rechazar" and not args
        if aceptar or rechazar:
            if self.solicitud is None:
                raise ErrorBlueCrypt("No hay una solicitud pendiente.")
            if aceptar and not self.solicitud["conocida"] and args != ["VERIFICADA"]:
                raise ErrorBlueCrypt("Compara las huellas y usa /aceptar VERIFICADA.")
            self.nodo.responder(self.solicitud["token"], aceptar)
            self.solicitud = None
            if aceptar:
                return ["Aceptación enviada. Esperando a que el otro usuario acepte."]
            return ["Solicitud rechazada."]
        if comando == "/historial" and not args:
            mensajes = contactos.historial(self.conexion, self.sesion)
            salida = [
                f"{mensaje['fecha']} | {mensaje['emisor']} → "
                f"{mensaje['receptor']}: {mensaje['texto']}"
                for mensaje in mensajes
            ]
            if not mensajes:
                salida.append("Todavía no hay mensajes guardados.")
            salida.append("El historial local de envíos no acredita recepción por el otro equipo.")
            return salida
        if comando == "/desconectar" and not args:
            self.nodo.desconectar()
            self.solicitud = None
            return ["Conversación desconectada."]
        raise ErrorBlueCrypt("Comando no válido. Usa /ayuda.")

    def cerrar(self):
        try:
            self.nodo.cerrar()
        finally:
            self.conexion.close()
