"""Registro, autenticación y almacenamiento de usuarios de BlueCrypt.

La base de datos es local y se considera de confianza para asociar nombres con
claves públicas. Las claves privadas solo se desbloquean en memoria al iniciar
sesión; la contraseña no se guarda en la sesión.
"""

import os
import sqlite3
from pathlib import Path

from bluecrypt import criptografia
from bluecrypt.errores import ErrorBlueCrypt


# Prepara la carpeta y el archivo de la base con permisos privados en macOS y Linux.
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


# Crea la tabla donde guardamos una cuenta y sus claves por cada nombre de usuario.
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


# Abre SQLite y deja preparada la tabla de usuarios.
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


# Deja el nombre en el formato que usamos para buscar y guardar usuarios.
def _normalizar_nombre(nombre: str) -> str:
    if not isinstance(nombre, str):
        raise ErrorBlueCrypt("El nombre de usuario debe ser texto.")
    # Tratamos igual las mayúsculas y quitamos espacios al principio y al final.
    try:
        return criptografia.validar_nombre(nombre.strip().lower(), "usuario")
    except ErrorBlueCrypt:
        raise ErrorBlueCrypt(
            "El nombre debe tener entre 3 y 30 caracteres: "
            "letras minúsculas, números o _."
        ) from None


def registrar_usuario(conexion: sqlite3.Connection, nombre: str, contrasena: str) -> None:
    """Registra un usuario nuevo y guarda sus claves privadas protegidas."""
    nombre = _normalizar_nombre(nombre)

    existente = conexion.execute(
        "SELECT 1 FROM usuarios WHERE nombre = ?", (nombre,)
    ).fetchone()
    if existente is not None:
        raise ErrorBlueCrypt("Ese nombre de usuario ya está registrado.")

    # Guardamos el hash para el acceso y las claves privadas cifradas con la contraseña.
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
    # Damos el mismo aviso si el usuario no existe o la contraseña falla.
    error_generico = ErrorBlueCrypt("Usuario o contraseña incorrectos.")
    try:
        nombre = _normalizar_nombre(nombre)
    except ErrorBlueCrypt:
        # Gastamos el mismo bcrypt que con un usuario real para no dar pistas por tiempo.
        criptografia.verifica_contrasena(contrasena, criptografia.HASH_SENUELO)
        raise error_generico from None

    fila = conexion.execute(
        """
        SELECT nombre, hash_contrasena, privada_cifrado, privada_firma
        FROM usuarios WHERE nombre = ?
        """,
        (nombre,),
    ).fetchone()
    # Si el usuario no existe comparamos con un hash señuelo: tarda lo mismo.
    hash_guardado = fila["hash_contrasena"] if fila is not None else criptografia.HASH_SENUELO
    if not criptografia.verifica_contrasena(contrasena, hash_guardado) or fila is None:
        raise error_generico

    # Solo abrimos las privadas después de comprobar la contraseña con bcrypt.
    try:
        privada_cifrado = criptografia.cargar_privada(
            fila["privada_cifrado"], contrasena
        )
        privada_firma = criptografia.cargar_privada(fila["privada_firma"], contrasena)
    except ErrorBlueCrypt:
        raise error_generico from None

    # Las cuentas antiguas guardaban PEM con PBKDF2; las pasamos a scrypt + AES-GCM.
    if criptografia.es_privada_antigua(fila["privada_cifrado"]) or criptografia.es_privada_antigua(fila["privada_firma"]):
        with conexion:
            conexion.execute(
                "UPDATE usuarios SET privada_cifrado = ?, privada_firma = ? WHERE nombre = ?",
                (
                    criptografia.proteger_privada(privada_cifrado, contrasena),
                    criptografia.proteger_privada(privada_firma, contrasena),
                    nombre,
                ),
            )

    return {
        "nombre": nombre,
        "privada_cifrado": privada_cifrado,
        "privada_firma": privada_firma,
    }


# Quita de la sesión las referencias al usuario y a sus claves.
def cerrar_sesion(sesion: dict) -> None:
    """Elimina las referencias que la sesión mantenía a las claves privadas."""
    if isinstance(sesion, dict):
        sesion.clear()
