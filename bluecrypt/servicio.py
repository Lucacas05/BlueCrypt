"""Registro, autenticación y almacenamiento de usuarios de BlueCrypt.

La base de datos es local y se considera de confianza para asociar nombres con
claves públicas. Las claves privadas solo se desbloquean en memoria al iniciar
sesión; la contraseña no se guarda en la sesión.
"""

import os
import re
import sqlite3
from pathlib import Path

from bluecrypt import criptografia
from bluecrypt.errores import ErrorBlueCrypt


_PATRON_NOMBRE = re.compile(r"[a-z0-9_]{3,30}")


def _preparar_almacen(ruta):
    """Crea la carpeta privada y rechaza enlaces simbólicos para la base."""
    if ruta.is_symlink():
        raise ErrorBlueCrypt("La base de datos no puede ser un enlace simbólico.")

    carpeta = ruta.parent
    if carpeta.is_symlink():
        raise ErrorBlueCrypt("La carpeta de datos no puede ser un enlace simbólico.")
    # mkdir no cambia los permisos si la carpeta ya existe. Puede ser compartida.
    carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)

    if ruta.is_symlink():
        raise ErrorBlueCrypt("La base de datos no puede ser un enlace simbólico.")
    if ruta.exists() and not ruta.is_file():
        raise ErrorBlueCrypt("La ruta de la base de datos no es un archivo.")

    if os.name == "posix" and not ruta.exists():
        # Se crea con permisos privados antes de que SQLite escriba en ella.
        descriptor = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
    if os.name == "posix":
        # Protege también una base existente antes de que SQLite la utilice.
        os.chmod(ruta, 0o600)


def _crear_tablas(conexion):
    with conexion:
        conexion.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                nombre TEXT PRIMARY KEY,
                hash_contrasena BLOB NOT NULL,
                privada_cifrado BLOB NOT NULL,
                publica_cifrado BLOB NOT NULL,
                privada_firma BLOB NOT NULL,
                publica_firma BLOB NOT NULL
            )
            """
        )


def abrir_base(ruta: Path | str) -> sqlite3.Connection:
    """Abre o crea la base local, con permisos privados en POSIX."""
    ruta = Path(ruta)
    _preparar_almacen(ruta)

    conexion = sqlite3.connect(str(ruta))
    try:
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys = ON")
        _crear_tablas(conexion)
        return conexion
    except BaseException:
        conexion.close()
        raise


def _normalizar_nombre(nombre: str) -> str:
    if not isinstance(nombre, str):
        raise ErrorBlueCrypt("El nombre de usuario debe ser texto.")
    normalizado = nombre.strip().lower()
    if _PATRON_NOMBRE.fullmatch(normalizado) is None:
        raise ErrorBlueCrypt(
            "El nombre debe tener entre 3 y 30 caracteres: "
            "letras minúsculas, números o _."
        )
    return normalizado


def registrar_usuario(conexion: sqlite3.Connection, nombre: str, contrasena: str) -> None:
    """Registra un usuario nuevo y guarda sus claves privadas protegidas."""
    nombre = _normalizar_nombre(nombre)

    existente = conexion.execute(
        "SELECT 1 FROM usuarios WHERE nombre = ?", (nombre,)
    ).fetchone()
    if existente is not None:
        raise ErrorBlueCrypt("Ese nombre de usuario ya está registrado.")

    # La validación de los 12..72 bytes UTF-8 de la contraseña pertenece a
    # criptografia; aquí no se recorta ni se normaliza la contraseña.
    hash_guardado = criptografia.hash_contrasena(contrasena)
    claves = criptografia.crear_claves(contrasena)

    try:
        with conexion:
            conexion.execute(
                """
                INSERT INTO usuarios (
                    nombre, hash_contrasena, privada_cifrado,
                    publica_cifrado, privada_firma, publica_firma
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    nombre,
                    hash_guardado,
                    claves["privada_cifrado"],
                    claves["publica_cifrado"],
                    claves["privada_firma"],
                    claves["publica_firma"],
                ),
            )
    except sqlite3.IntegrityError:
        raise ErrorBlueCrypt("Ese nombre de usuario ya está registrado.") from None


def iniciar_sesion(conexion: sqlite3.Connection, nombre: str, contrasena: str) -> dict:
    """Comprueba las credenciales y desbloquea las claves privadas en memoria."""
    error_generico = ErrorBlueCrypt("Usuario o contraseña incorrectos.")
    try:
        nombre = _normalizar_nombre(nombre)
    except ErrorBlueCrypt:
        raise error_generico from None

    if not isinstance(contrasena, str):
        raise error_generico

    fila = conexion.execute(
        """
        SELECT nombre, hash_contrasena, privada_cifrado, privada_firma
        FROM usuarios WHERE nombre = ?
        """,
        (nombre,),
    ).fetchone()
    if fila is None:
        raise error_generico

    if not criptografia.verifica_contrasena(contrasena, fila["hash_contrasena"]):
        raise error_generico

    try:
        privada_cifrado = criptografia.cargar_privada(
            fila["privada_cifrado"], contrasena
        )
        privada_firma = criptografia.cargar_privada(fila["privada_firma"], contrasena)
    except (ErrorBlueCrypt, TypeError, ValueError):
        raise error_generico from None

    return {
        "nombre": nombre,
        "privada_cifrado": privada_cifrado,
        "privada_firma": privada_firma,
    }


def cerrar_sesion(sesion: dict) -> None:
    """Elimina las referencias que la sesión mantenía a las claves privadas."""
    if isinstance(sesion, dict):
        sesion.clear()
