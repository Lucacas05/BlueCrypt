"""Menús de BlueCrypt. Las operaciones de seguridad están en otros módulos."""

import argparse
import getpass
from pathlib import Path
import sqlite3
import unicodedata

from bluecrypt.errores import ErrorBlueCrypt
from bluecrypt import servicio


def texto_visible(texto):
    """Evita que un mensaje ejecute secuencias de control de la terminal."""
    resultado = []
    for caracter in str(texto):
        if unicodedata.category(caracter).startswith("C") and caracter not in "\n\t":
            resultado.append(f"\\u{ord(caracter):04x}")
        else:
            resultado.append(caracter)
    return "".join(resultado)


def mostrar_detalles():
    print("Cifrado: AES-256-GCM, nonce de 96 bits y etiqueta de 128 bits.")
    print("Clave del mensaje: protegida con RSA-OAEP de 2048 bits y SHA-256.")
    print("Firma: RSA-PSS de 2048 bits y SHA-256, con un par de claves distinto.")


def registrar(conexion):
    nombre = input("Nuevo usuario (3-30 letras minúsculas, números o _): ")
    print("Contraseña: entre 12 y 72 bytes UTF-8. Usa una frase larga.")
    contrasena = getpass.getpass("Contraseña: ")
    repetida = getpass.getpass("Repite la contraseña: ")
    if contrasena != repetida:
        raise ErrorBlueCrypt("Las contraseñas no coinciden.")
    servicio.registrar_usuario(conexion, nombre, contrasena)
    print("Usuario registrado. Ya puedes iniciar sesión.")


def mostrar_bandeja(conexion, sesion, bandeja, detalles):
    mensajes = servicio.listar_mensajes(conexion, sesion, bandeja)
    if not mensajes:
        print("Todavía no hay mensajes.")
        return

    for numero, mensaje in enumerate(mensajes, start=1):
        print(
            f"{numero}. {texto_visible(mensaje['fecha'])} | "
            f"{texto_visible(mensaje['emisor'])} -> {texto_visible(mensaje['receptor'])}"
        )

    opcion = input("Número del mensaje para abrirlo, o Enter para volver: ").strip()
    if not opcion:
        return
    if not opcion.isascii() or not opcion.isdigit() or len(opcion) > 9:
        raise ErrorBlueCrypt("Introduce un número de la lista.")
    numero = int(opcion)
    if numero < 1 or numero > len(mensajes):
        raise ErrorBlueCrypt("Ese número no está en la lista.")

    mensaje = servicio.leer_mensaje(conexion, sesion, mensajes[numero - 1]["id"])
    print("\nFirma e integridad verificadas.")
    if detalles:
        mostrar_detalles()
    print(f"De: {texto_visible(mensaje['emisor'])}")
    print(f"Para: {texto_visible(mensaje['receptor'])}")
    print("--- Mensaje ---")
    print(texto_visible(mensaje["texto"]))
    print("--- Fin del mensaje ---")


def menu_sesion(conexion, sesion, detalles):
    while True:
        print(f"\nBlueCrypt | Usuario: {sesion['nombre']}")
        print("1. Ver usuarios\n2. Enviar mensaje\n3. Recibidos\n4. Historial\n5. Cerrar sesión")
        opcion = input("Opción: ").strip()
        try:
            if opcion == "1":
                usuarios = servicio.listar_usuarios(conexion)
                print("Usuarios: " + ", ".join(texto_visible(nombre) for nombre in usuarios))
            elif opcion == "2":
                receptor = input("Destinatario: ")
                texto = input("Mensaje de texto: ")
                identificador = servicio.enviar_mensaje(conexion, sesion, receptor, texto)
                print(f"Mensaje cifrado, firmado y guardado. ID: {identificador}")
                if detalles:
                    mostrar_detalles()
            elif opcion == "3":
                mostrar_bandeja(conexion, sesion, "recibidos", detalles)
            elif opcion == "4":
                mostrar_bandeja(conexion, sesion, "historial", detalles)
            elif opcion == "5":
                return
            else:
                print("Elige una opción del 1 al 5.")
        except ErrorBlueCrypt as error:
            print(f"No se ha completado la operación: {texto_visible(error)}")
        except sqlite3.Error:
            print("No se ha podido acceder a la base de datos. Comprueba el archivo y sus permisos.")


def main():
    parser = argparse.ArgumentParser(description="BlueCrypt: chat cifrado entre equipos por Wi-Fi.")
    parser.add_argument(
        "--datos", type=Path,
        default=Path(__file__).resolve().parent.parent / "datos",
        help="Carpeta privada para los datos. Por defecto: datos/ del proyecto.",
    )
    parser.add_argument(
        "--detalles", action="store_true",
        help="Muestra los algoritmos y tamaños utilizados, sin revelar secretos.",
    )
    parser.add_argument("--local", action="store_true",
                        help="Abre el menú antiguo de mensajes en un solo ordenador.")
    parser.add_argument("--gui", action="store_true",
                        help="Abre la interfaz gráfica de consola verde (requiere requirements-gui.txt).")
    parser.add_argument("--puerto", type=int, default=0,
                        help="Puerto TCP de escucha; 0 elige uno libre (por defecto).")
    parser.add_argument("--interfaz", help="IPv4 local de la Wi-Fi, para elegir una interfaz concreta.")
    parser.add_argument("--sin-descubrimiento", action="store_true",
                        help="Solo conexión manual por IP; no anuncia ni busca usuarios.")
    argumentos = parser.parse_args()
    if not 0 <= argumentos.puerto <= 65535:
        parser.error("El puerto debe estar entre 0 y 65535.")
    if argumentos.gui:
        if argumentos.local:
            parser.error("--gui utiliza el chat de red y no se combina con --local.")
        try:
            from .grafica import iniciar
            raise SystemExit(iniciar(argumentos))
        except ModuleNotFoundError as exc:
            if exc.name and exc.name.startswith("PySide6"):
                parser.error("Instala la interfaz con: python -m pip install -r requirements-gui.txt")
            raise
    conexion = None
    sesion = None
    try:
        conexion = servicio.abrir_base(argumentos.datos / "bluecrypt.db")
        print("BlueCrypt | " + ("Mensajería local" if argumentos.local else "Chat Wi-Fi cifrado"))
        while True:
            print("\n1. Registrarse\n2. Iniciar sesión\n3. Salir")
            opcion = input("Opción: ").strip()
            try:
                if opcion == "1":
                    registrar(conexion)
                elif opcion == "2":
                    nombre = input("Usuario: ")
                    contrasena = getpass.getpass("Contraseña: ")
                    try:
                        sesion = servicio.iniciar_sesion(conexion, nombre, contrasena)
                    finally:
                        # Quita esta referencia; Python no garantiza borrar bytes de memoria.
                        contrasena = None
                    try:
                        if argumentos.local:
                            menu_sesion(conexion, sesion, argumentos.detalles)
                        else:
                            from .terminal_red import menu_red
                            menu_red(conexion, sesion, argumentos)
                    finally:
                        servicio.cerrar_sesion(sesion)
                        sesion = None
                    print("Sesión cerrada.")
                elif opcion == "3":
                    break
                else:
                    print("Elige una opción del 1 al 3.")
            except ErrorBlueCrypt as error:
                print(f"No se ha completado la operación: {texto_visible(error)}")
            except sqlite3.Error:
                print("No se ha podido acceder a la base de datos. Comprueba el archivo y sus permisos.")
    except (EOFError, KeyboardInterrupt):
        print("\nSalida solicitada.")
    except (ErrorBlueCrypt, OSError, sqlite3.Error):
        print("No se puede abrir el almacén de BlueCrypt. Comprueba la ruta y sus permisos.")
        raise SystemExit(1)
    finally:
        if sesion is not None:
            servicio.cerrar_sesion(sesion)
        if conexion is not None:
            conexion.close()
    print("Hasta pronto.")
