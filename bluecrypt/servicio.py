"""Usuarios, sesiones y mensajes persistentes de BlueCrypt.

La base de datos es local y se considera de confianza para asociar nombres con
claves públicas. Las claves privadas solo se desbloquean en memoria al iniciar
sesión; la contraseña no se guarda en la sesión.
"""

import json
import os
import re
import sqlite3
from pathlib import Path

from bluecrypt import criptografia
from bluecrypt.errores import ErrorBlueCrypt


_PATRON_NOMBRE = re.compile(r"[a-z0-9_]{3,30}")
_PATRON_ID = re.compile(r"[0-9a-f]{32}")
_CAMPOS_INDICE = ("id", "emisor", "receptor", "fecha")
_BANDEJAS = ("recibidos", "historial")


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
        conexion.execute(
            """
            CREATE TABLE IF NOT EXISTS mensajes (
                id TEXT PRIMARY KEY,
                emisor TEXT NOT NULL REFERENCES usuarios(nombre),
                receptor TEXT NOT NULL REFERENCES usuarios(nombre),
                fecha TEXT NOT NULL,
                sobre TEXT NOT NULL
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


def _validar_sesion(sesion: dict) -> str:
    if not isinstance(sesion, dict):
        raise ErrorBlueCrypt("La sesión no es válida. Inicia sesión de nuevo.")
    nombre = sesion.get("nombre")
    if not isinstance(nombre, str) or _PATRON_NOMBRE.fullmatch(nombre) is None:
        raise ErrorBlueCrypt("La sesión no es válida. Inicia sesión de nuevo.")
    if (
        sesion.get("privada_cifrado") is None
        or sesion.get("privada_firma") is None
    ):
        raise ErrorBlueCrypt("La sesión no es válida. Inicia sesión de nuevo.")
    return nombre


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

    try:
        correcta = criptografia.verifica_contrasena(contrasena, fila["hash_contrasena"])
    except (ErrorBlueCrypt, TypeError, ValueError):
        correcta = False
    if correcta is not True:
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


def listar_usuarios(conexion: sqlite3.Connection) -> list[str]:
    filas = conexion.execute("SELECT nombre FROM usuarios ORDER BY nombre ASC")
    return [fila["nombre"] for fila in filas]


def _publica_firma(conexion, nombre, cache=None):
    if cache is not None and nombre in cache:
        return cache[nombre]
    fila = conexion.execute(
        "SELECT publica_firma FROM usuarios WHERE nombre = ?", (nombre,)
    ).fetchone()
    if fila is None:
        raise ErrorBlueCrypt("No se puede verificar el mensaje: el remitente no existe.")
    clave = fila["publica_firma"]
    if cache is not None:
        cache[nombre] = clave
    return clave


def _cargar_sobre(serializado) -> dict:
    if not isinstance(serializado, str):
        raise ErrorBlueCrypt("El mensaje guardado no es verificable.")
    try:
        sobre = json.loads(serializado)
    except (TypeError, ValueError, RecursionError):
        raise ErrorBlueCrypt("El mensaje guardado no es verificable.") from None
    if not isinstance(sobre, dict):
        raise ErrorBlueCrypt("El mensaje guardado no es verificable.")
    return sobre


def _comprobar_indices(fila, sobre) -> None:
    for campo in _CAMPOS_INDICE:
        if sobre.get(campo) != fila[campo]:
            raise ErrorBlueCrypt("Los datos del mensaje no coinciden con el sobre.")


def _serializar_sobre(sobre) -> str:
    try:
        return json.dumps(
            sobre, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
    except (TypeError, ValueError):
        raise ErrorBlueCrypt("El mensaje no se puede guardar.") from None


def enviar_mensaje(
    conexion: sqlite3.Connection, sesion: dict, receptor: str, texto: str
) -> str:
    """Cifra, firma y guarda un mensaje; devuelve su identificador."""
    emisor = _validar_sesion(sesion)

    try:
        receptor = _normalizar_nombre(receptor)
    except ErrorBlueCrypt:
        raise ErrorBlueCrypt("El destinatario no es válido.") from None

    fila_emisor = conexion.execute(
        "SELECT publica_cifrado, publica_firma FROM usuarios WHERE nombre = ?",
        (emisor,),
    ).fetchone()
    if fila_emisor is None:
        raise ErrorBlueCrypt("La sesión no es válida. Inicia sesión de nuevo.")

    fila_receptor = conexion.execute(
        "SELECT publica_cifrado FROM usuarios WHERE nombre = ?", (receptor,)
    ).fetchone()
    if fila_receptor is None:
        raise ErrorBlueCrypt("El destinatario no existe.")

    sobre = criptografia.crear_sobre(
        emisor,
        receptor,
        texto,
        sesion["privada_firma"],
        fila_emisor["publica_cifrado"],
        fila_receptor["publica_cifrado"],
    )
    guardar_sobre(conexion, sobre)
    return sobre["id"]


def guardar_sobre(conexion: sqlite3.Connection, sobre: dict) -> None:
    """Verifica un sobre con la clave pública de la base antes de guardarlo."""
    if not isinstance(sobre, dict):
        raise ErrorBlueCrypt("El sobre no es válido.")
    emisor = sobre.get("emisor")
    if not isinstance(emisor, str):
        raise ErrorBlueCrypt("El sobre no es válido.")

    # La clave de verificación se toma de la base de datos de confianza, nunca
    # de datos aportados por el propio sobre.
    publica_firma = _publica_firma(conexion, emisor)
    criptografia.verificar_sobre(sobre, publica_firma)

    receptor = sobre["receptor"]
    existentes = {
        fila["nombre"]
        for fila in conexion.execute(
            "SELECT nombre FROM usuarios WHERE nombre IN (?, ?)", (emisor, receptor)
        )
    }
    if existentes != {emisor, receptor}:
        raise ErrorBlueCrypt("El remitente o el destinatario no existen.")

    duplicado = conexion.execute(
        "SELECT 1 FROM mensajes WHERE id = ?", (sobre["id"],)
    ).fetchone()
    if duplicado is not None:
        raise ErrorBlueCrypt("Ese mensaje ya está guardado.")

    try:
        with conexion:
            conexion.execute(
                """
                INSERT INTO mensajes (id, emisor, receptor, fecha, sobre)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    sobre["id"],
                    emisor,
                    receptor,
                    sobre["fecha"],
                    _serializar_sobre(sobre),
                ),
            )
    except sqlite3.IntegrityError:
        # Puede ocurrir si otra conexión guardó el mismo identificador entre
        # la comprobación anterior y la inserción.
        raise ErrorBlueCrypt("Ese mensaje ya está guardado.") from None


def listar_mensajes(
    conexion: sqlite3.Connection, sesion: dict, bandeja: str = "recibidos"
) -> list[dict]:
    """Devuelve solo metadatos ya verificados, sin descifrar el contenido."""
    nombre = _validar_sesion(sesion)
    if bandeja not in _BANDEJAS:
        raise ErrorBlueCrypt("Bandeja desconocida.")

    if bandeja == "recibidos":
        filas = conexion.execute(
            """
            SELECT id, emisor, receptor, fecha, sobre
            FROM mensajes WHERE receptor = ?
            ORDER BY fecha ASC, id ASC
            """,
            (nombre,),
        ).fetchall()
    else:
        filas = conexion.execute(
            """
            SELECT id, emisor, receptor, fecha, sobre
            FROM mensajes WHERE emisor = ? OR receptor = ?
            ORDER BY fecha ASC, id ASC
            """,
            (nombre, nombre),
        ).fetchall()

    claves_publicas = {}
    resumenes = []
    for fila in filas:
        sobre = _cargar_sobre(fila["sobre"])
        _comprobar_indices(fila, sobre)
        publica_firma = _publica_firma(conexion, sobre["emisor"], claves_publicas)
        criptografia.verificar_sobre(sobre, publica_firma)
        resumenes.append(
            {
                "id": sobre["id"],
                "emisor": sobre["emisor"],
                "receptor": sobre["receptor"],
                "fecha": sobre["fecha"],
            }
        )
    return resumenes


def leer_mensaje(conexion: sqlite3.Connection, sesion: dict, id_mensaje: str) -> dict:
    """Verifica la firma y descifra un mensaje si la sesión participa en él."""
    nombre = _validar_sesion(sesion)
    if not isinstance(id_mensaje, str) or _PATRON_ID.fullmatch(id_mensaje) is None:
        raise ErrorBlueCrypt("El mensaje no existe o no tienes acceso.")

    fila = conexion.execute(
        "SELECT id, emisor, receptor, fecha, sobre FROM mensajes WHERE id = ?",
        (id_mensaje,),
    ).fetchone()
    if fila is None or nombre not in (fila["emisor"], fila["receptor"]):
        raise ErrorBlueCrypt("El mensaje no existe o no tienes acceso.")

    sobre = _cargar_sobre(fila["sobre"])
    _comprobar_indices(fila, sobre)
    if nombre not in (sobre["emisor"], sobre["receptor"]):
        raise ErrorBlueCrypt("El mensaje no existe o no tienes acceso.")

    publica_firma = _publica_firma(conexion, sobre["emisor"])
    # La verificación se hace antes de intentar descifrar.
    criptografia.verificar_sobre(sobre, publica_firma)
    try:
        texto = criptografia.abrir_sobre(
            sobre, nombre, sesion["privada_cifrado"], publica_firma
        )
    except (ErrorBlueCrypt, TypeError, ValueError):
        raise ErrorBlueCrypt("No se pudo abrir el mensaje.") from None

    return {
        "id": sobre["id"],
        "emisor": sobre["emisor"],
        "receptor": sobre["receptor"],
        "fecha": sobre["fecha"],
        "texto": texto,
    }


def cerrar_sesion(sesion: dict) -> None:
    """Elimina las referencias que la sesión mantenía a las claves privadas."""
    if isinstance(sesion, dict):
        sesion.clear()
