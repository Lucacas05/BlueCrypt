"""Adaptador de presentación: reutiliza los comandos y el nodo existentes.

Todos sus métodos se ejecutan en un único hilo de trabajo, incluida SQLite.
"""

import queue

from . import contactos, servicio
from .errores import ErrorBlueCrypt
from .nodo import Nodo
from .terminal_red import InterfazRed


class RedVisual:
    def __init__(self, sesion, ruta, *, puerto=0, interfaz=None, descubrir=True):
        self.conexion = servicio.abrir_base(ruta)
        try:
            contactos.preparar(self.conexion)
            self.nodo = Nodo(sesion, ruta, puerto=puerto, interfaz=interfaz, descubrir=descubrir)
        except BaseException:
            self.conexion.close()
            raise
        self.salida = []
        self.interfaz = InterfazRed(self.nodo, self.conexion, sesion, self.salida.append)

    def inicio(self):
        return {
            "puerto": self.nodo.puerto,
            "direcciones": self.nodo.descubrimiento.direcciones if self.nodo.descubrimiento else [],
            "huella": contactos.huella(self.nodo.identidad),
            "aviso": self.nodo.aviso,
        }

    def eventos(self):
        eventos = []
        while True:
            try:
                evento = self.nodo.eventos.get_nowait()
            except queue.Empty:
                return eventos
            if evento["tipo"] == "solicitud":
                self.interfaz.solicitud = evento
            elif evento["tipo"] in ("conectado", "fin"):
                solicitud = self.interfaz.solicitud
                if solicitud and solicitud["token"] == evento["token"]:
                    self.interfaz.solicitud = None
            if evento["tipo"] == "conectado":
                try:
                    evento["historial"] = contactos.historial(
                        self.conexion, self.interfaz.sesion, evento["nombre"]
                    )[-150:]
                except ErrorBlueCrypt as error:
                    evento["error_historial"] = str(error)
            eventos.append(evento)

    def comando(self, linea, token=None):
        self.salida.clear()
        if linea.split()[:1] == ["/huella"]:
            raise ErrorBlueCrypt("La huella ya está visible en el panel superior.")
        if linea.strip() and not linea.startswith("/"):
            if token is None:
                raise ErrorBlueCrypt("Primero conecta y acepta una conversación.")
            self.nodo.enviar(linea, token_esperado=token)
            return []
        self.interfaz.comando(linea)
        return list(self.salida)

    def cerrar(self):
        try:
            self.nodo.cerrar()
        finally:
            self.conexion.close()
