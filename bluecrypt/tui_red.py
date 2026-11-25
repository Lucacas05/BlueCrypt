"""Comandos y eventos del chat visual. SQLite se usa en un solo hilo de trabajo."""

import queue

from . import contactos, servicio
from .errores import ErrorBlueCrypt
from .nodo import Nodo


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
        return {
            "puerto": self.nodo.puerto,
            "interfaz": self.nodo.servidor.getsockname()[0],
            "huella": contactos.huella(self.nodo.identidad),
        }

    def eventos(self):
        eventos = []
        while True:
            try:
                evento = self.nodo.eventos.get_nowait()
            except queue.Empty:
                return eventos
            if evento["tipo"] == "solicitud":
                self.solicitud = evento
            elif evento["tipo"] in ("conectado", "fin"):
                if self.solicitud and self.solicitud["token"] == evento["token"]:
                    self.solicitud = None
            if evento["tipo"] == "conectado":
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
            return ["Conectando por IP. Compara las huellas antes de aceptar."]
        if comando == "/aceptar" and args in ([], ["VERIFICADA"]):
            if self.solicitud is None:
                raise ErrorBlueCrypt("No hay una solicitud pendiente.")
            if not self.solicitud["conocida"] and args != ["VERIFICADA"]:
                raise ErrorBlueCrypt("Compara las huellas y usa /aceptar VERIFICADA.")
            self.nodo.responder(self.solicitud["token"], True)
            self.solicitud = None
            return ["Aceptación enviada. Esperando a que el otro usuario acepte."]
        if comando == "/rechazar" and not args:
            if self.solicitud is None:
                raise ErrorBlueCrypt("No hay una solicitud pendiente.")
            self.nodo.responder(self.solicitud["token"], False)
            self.solicitud = None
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
        if comando == "/huella" and not args:
            raise ErrorBlueCrypt("La huella ya está visible en el panel superior.")
        raise ErrorBlueCrypt("Comando no válido. Usa /ayuda.")

    def cerrar(self):
        try:
            self.nodo.cerrar()
        finally:
            self.conexion.close()
