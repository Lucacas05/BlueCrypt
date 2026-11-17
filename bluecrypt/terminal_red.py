"""Chat Wi-Fi en terminal: teclado en el hilo principal y eventos en paralelo."""

import queue
import sqlite3
import threading

from . import contactos
from .errores import ErrorBlueCrypt
from .nodo import Nodo


AYUDA = """Comandos:
  /usuarios                 Actualizar la lista de usuarios anunciados
  /conectar NUMERO          Solicitar conversación a un usuario de esa lista
  /ip DIRECCION PUERTO      Conectar manualmente si Bonjour está bloqueado
  /aceptar VERIFICADA       Aceptar un contacto nuevo tras comparar su huella
  /aceptar                  Aceptar un contacto ya verificado
  /rechazar                 Rechazar la solicitud pendiente
  /huella                   Mostrar tu huella de identidad
  /historial                Leer el historial de red verificado de tu cuenta
  /desconectar              Terminar la conversación y volver a estar disponible
  /ayuda                    Mostrar los comandos
  /salir                    Cerrar sesión y dejar de anunciarte
Escribe un texto sin / para enviarlo al contacto conectado.
"""


class InterfazRed:
    def __init__(self, nodo, conexion, sesion, mostrar=print):
        self.nodo = nodo
        self.conexion = conexion
        self.sesion = sesion
        self.mostrar = mostrar
        self.lista = []
        self.solicitud = None

    def eventos(self):
        hubo = False
        while True:
            try:
                evento = self.nodo.eventos.get_nowait()
            except queue.Empty:
                return hubo
            hubo = True
            tipo = evento["tipo"]
            if tipo == "solicitud":
                self.solicitud = evento
                identidad = evento["identidad"]
                self.mostrar(f"\nSolicitud de conversación con {identidad['nombre']}.")
                self.mostrar("Tu huella: " + contactos.huella(self.nodo.identidad))
                self.mostrar("Huella del contacto: " + contactos.huella(identidad))
                if evento["conocida"]:
                    self.mostrar("Coincide con el contacto guardado. Usa /aceptar o /rechazar.")
                else:
                    self.mostrar("Contacto nuevo. Compara tu huella con la del contacto en su equipo,")
                    self.mostrar("y la huella del contacto con la suya. Usad un canal fiable o hacedlo en persona.")
                    self.mostrar("Solo si coincide, escribe /aceptar VERIFICADA; si no, /rechazar.")
                self.mostrar("Ambos usuarios deben aceptar. La solicitud caduca en dos minutos.")
            elif tipo == "conectado":
                self.solicitud = None
                self.mostrar(f"\nConectado con {evento['nombre']}. Ya puedes escribir.")
            elif tipo == "mensaje":
                self.mostrar(f"\n{evento['nombre']}: {evento['texto']}")
                self.mostrar("[Firma e integridad verificadas]")
            elif tipo == "entregado":
                self.mostrar(f"\n[Recepción confirmada por el otro equipo: {evento['id'][:8]}]")
            elif tipo == "fin":
                if self.solicitud and self.solicitud["token"] == evento["token"]:
                    self.solicitud = None
                self.mostrar("\nConversación terminada: " + evento["motivo"])

    def comando(self, linea):
        if not linea.strip():
            return True
        if not linea.startswith("/"):
            identificador = self.nodo.enviar(linea)
            self.mostrar(f"Tú: {linea}\n[Enviado {identificador[:8]}; esperando confirmación]")
            return True
        partes = linea.split()
        comando, args = partes[0], partes[1:]
        if comando == "/salir" and not args:
            return False
        if comando == "/ayuda" and not args:
            self.mostrar(AYUDA)
        elif comando == "/usuarios" and not args:
            self.lista = self.nodo.usuarios()
            self.mostrar("Usuarios anunciados en la red (identidad pendiente de verificar):")
            for numero, usuario in enumerate(self.lista, 1):
                self.mostrar(f"  {numero}. {usuario['nombre']} | "
                             f"{usuario['direcciones'][0]}:{usuario['puerto']} | "
                             f"huella {usuario['huella'][:19]}…")
            if not self.lista:
                self.mostrar("No hay anuncios todavía. Espera unos segundos y usa /usuarios.")
                self.mostrar("Si no aparecen, podéis utilizar /ip DIRECCION PUERTO.")
        elif comando == "/conectar" and len(args) == 1:
            try:
                numero = int(args[0])
            except ValueError as exc:
                raise ErrorBlueCrypt("Usa el número de /usuarios.") from exc
            if not 1 <= numero <= len(self.lista):
                raise ErrorBlueCrypt("Usa un número de la última lista de /usuarios.")
            usuario = self.lista[numero - 1]
            self.nodo.conectar(usuario["direcciones"][0], usuario["puerto"], usuario["huella"])
            self.mostrar("Conectando. Espera la verificación y acepta en ambos equipos.")
        elif comando == "/ip" and len(args) == 2:
            try:
                puerto = int(args[1])
            except ValueError as exc:
                raise ErrorBlueCrypt("El puerto debe ser un número.") from exc
            self.nodo.conectar(args[0], puerto)
            self.mostrar("Conectando por IP. La identidad se verificará antes de chatear.")
        elif comando == "/aceptar" and args in ([], ["VERIFICADA"]):
            if self.solicitud is None:
                raise ErrorBlueCrypt("No hay una solicitud pendiente.")
            if not self.solicitud["conocida"] and args != ["VERIFICADA"]:
                raise ErrorBlueCrypt("Compara las huellas y usa /aceptar VERIFICADA.")
            self.nodo.responder(self.solicitud["token"], True)
            self.solicitud = None
            self.mostrar("Aceptación enviada. Esperando a que el otro usuario acepte.")
        elif comando == "/rechazar" and not args:
            if self.solicitud is None:
                raise ErrorBlueCrypt("No hay una solicitud pendiente.")
            self.nodo.responder(self.solicitud["token"], False)
            self.solicitud = None
        elif comando == "/huella" and not args:
            self.mostrar("Tu huella: " + contactos.huella(self.nodo.identidad))
        elif comando == "/historial" and not args:
            mensajes = contactos.historial(self.conexion, self.sesion)
            for mensaje in mensajes:
                self.mostrar(f"{mensaje['fecha']} | {mensaje['emisor']} → "
                             f"{mensaje['receptor']}: {mensaje['texto']}")
            if not mensajes:
                self.mostrar("Todavía no hay mensajes de red guardados.")
            self.mostrar("El historial local de envíos no acredita recepción por el otro equipo.")
        elif comando == "/desconectar" and not args:
            self.nodo.desconectar()
            self.solicitud = None
        else:
            raise ErrorBlueCrypt("Comando no válido. Usa /ayuda.")
        return True


def menu_red(conexion, sesion, argumentos):
    from .terminal import mostrar_detalles, texto_visible
    contactos.preparar(conexion)
    ruta = conexion.execute("PRAGMA database_list").fetchone()[2]
    nodo = Nodo(sesion, ruta, puerto=argumentos.puerto,
                interfaz=argumentos.interfaz, descubrir=not argumentos.sin_descubrimiento)
    def mostrar(texto):
        print(texto_visible(texto), flush=True)
    interfaz = InterfazRed(nodo, conexion, sesion, mostrar)
    detener = threading.Event()
    bloqueo = threading.RLock()

    def presentar_eventos():
        while not detener.wait(0.2):
            with bloqueo:
                if interfaz.eventos():
                    print("bluecrypt> ", end="", flush=True)

    presentador = threading.Thread(target=presentar_eventos, name="bluecrypt-eventos")
    try:
        mostrar(f"\nBlueCrypt Wi-Fi | {sesion['nombre']} | puerto TCP {nodo.puerto}")
        if nodo.descubrimiento:
            mostrar("Direcciones anunciadas: " + ", ".join(nodo.descubrimiento.direcciones))
        if nodo.aviso:
            mostrar(nodo.aviso)
        mostrar("Tu huella: " + contactos.huella(nodo.identidad))
        mostrar("Solo una conversación a la vez. No hay canal general ni servidor central.")
        if argumentos.detalles:
            mostrar_detalles()
        mostrar(AYUDA)
        presentador.start()
        while True:
            # Solo este hilo lee stdin, también en Windows y al volver al login.
            try:
                linea = input("bluecrypt> ")
            except EOFError:
                return
            with bloqueo:
                # Atiende solicitudes recién llegadas antes de /aceptar.
                interfaz.eventos()
                try:
                    if not interfaz.comando(linea):
                        return
                except (ErrorBlueCrypt, OSError, sqlite3.Error) as exc:
                    mostrar("No se ha completado la operación: " + str(exc))
    finally:
        detener.set()
        if presentador.ident is not None:
            presentador.join()
        nodo.cerrar()
