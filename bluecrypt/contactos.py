"""Identidades públicas, contactos verificados e historial de la red.

Cada base pertenece al equipo local. Un contacto nunca contiene claves privadas.
El historial guarda únicamente sobres cifrados de contactos verificados.
"""

import hashlib
import json
import sqlite3

from . import criptografia as cripto
from .criptografia import json_bytes
from .errores import ErrorBlueCrypt


# Comprueba el nombre y las dos claves públicas que nos manda el otro equipo.
def validar_identidad(identidad):
    if not isinstance(identidad, dict) or set(identidad) != {
        "nombre", "publica_cifrado", "publica_firma"
    }:
        raise ErrorBlueCrypt("La identidad pública no es válida.")
    cripto.validar_nombre(identidad["nombre"], "contacto")
    for campo in ("publica_cifrado", "publica_firma"):
        pem = identidad[campo]
        if not isinstance(pem, str) or len(pem) > 1024:
            raise ErrorBlueCrypt("La clave pública del contacto no es válida.")
        try:
            clave = cripto.cargar_publica(pem.encode("ascii"))
        except UnicodeEncodeError as exc:
            raise ErrorBlueCrypt("La clave pública no es ASCII.") from exc
        # Usamos siempre el mismo formato PEM para calcular y comparar las huellas.
        canonica = cripto.serializar_publica(clave).decode("ascii")
        if canonica != pem:
            raise ErrorBlueCrypt("La clave pública no usa el formato esperado.")
    return dict(identidad)


# Prepara el nombre y las dos claves públicas que enviamos al conectar.
def identidad_local(sesion):
    identidad = {"nombre": sesion["nombre"]}
    for uso in ("cifrado", "firma"):
        publica = sesion[f"privada_{uso}"].public_key()
        identidad[f"publica_{uso}"] = cripto.serializar_publica(publica).decode("ascii")
    return validar_identidad(identidad)


# Calcula una huella a partir del nombre y las dos claves públicas para compararla.
def huella(identidad):
    """Vincula nombre y ambas claves; comparar por un canal independiente."""
    valor = hashlib.sha256(json_bytes(validar_identidad(identidad))).hexdigest()
    return " ".join(valor[i:i + 4] for i in range(0, len(valor), 4))


# Crea las tablas de contactos verificados y mensajes si hacen falta.
def preparar(conexion):
    with conexion:
        conexion.execute("""CREATE TABLE IF NOT EXISTS contactos_red (
            propietario TEXT NOT NULL REFERENCES usuarios(nombre),
            nombre TEXT NOT NULL, identidad TEXT NOT NULL,
            PRIMARY KEY (propietario, nombre))"""
        )
        # El identificador del sobre es único dentro del historial de cada cuenta.
        conexion.execute("""CREATE TABLE IF NOT EXISTS mensajes_red (
            propietario TEXT NOT NULL REFERENCES usuarios(nombre),
            id TEXT NOT NULL, contacto TEXT NOT NULL, sobre TEXT NOT NULL,
            PRIMARY KEY (propietario, id))"""
        )


# Indica si ya conocemos al contacto y bloquea la conexión si cambian sus claves.
def comprobar_contacto(conexion, propietario, identidad):
    identidad = validar_identidad(identidad)
    if propietario == identidad["nombre"]:
        raise ErrorBlueCrypt("Los dos usuarios deben tener nombres diferentes.")
    fila = conexion.execute(
        "SELECT identidad FROM contactos_red WHERE propietario = ? AND nombre = ?",
        (propietario, identidad["nombre"]),
    ).fetchone()
    if fila is None:
        return False
    # Si ya conocemos el nombre, sus claves tienen que coincidir con las guardadas.
    if json.loads(fila[0]) != identidad:
        raise ErrorBlueCrypt(
            "La clave de este contacto ha cambiado. Conexión bloqueada. "
            "Verificad la identidad fuera de la aplicación."
        )
    return True


# Guarda por primera vez las claves públicas del contacto que hemos aceptado.
def confiar(conexion, propietario, identidad):
    """Solo llamar después de comparar la huella y aceptar explícitamente."""
    if comprobar_contacto(conexion, propietario, identidad):
        return
    with conexion:
        conexion.execute("INSERT INTO contactos_red VALUES (?, ?, ?)",
                         (propietario, identidad["nombre"], json_bytes(identidad).decode()))


# Prepara el sobre con las claves del contacto y firma el mensaje con nuestra cuenta.
def crear_mensaje(sesion, contacto, texto):
    propia = identidad_local(sesion)
    contacto = validar_identidad(contacto)
    return cripto.crear_sobre(
        propia["nombre"], contacto["nombre"], texto, sesion["privada_firma"],
        propia["publica_cifrado"].encode(), contacto["publica_cifrado"].encode(),
    )


# Comprueba a quién pertenece el mensaje y pide a criptografía que lo abra.
def abrir_mensaje(sesion, contacto, sobre, recibido):
    propia = identidad_local(sesion)
    # Según el sentido del mensaje, esperamos la firma de nuestra cuenta o la del contacto.
    emisor, receptor = (contacto, propia) if recibido else (propia, contacto)
    if not isinstance(sobre, dict) or (
        sobre.get("emisor"), sobre.get("receptor")
    ) != (emisor["nombre"], receptor["nombre"]):
        raise ErrorBlueCrypt("El mensaje no pertenece a esta conversación.")
    return cripto.abrir_sobre(sobre, propia["nombre"], sesion["privada_cifrado"],
                              emisor["publica_firma"].encode())


# Verifica el mensaje antes de guardar su sobre en el historial.
def guardar_mensaje(conexion, sesion, contacto, sobre, recibido):
    if not comprobar_contacto(conexion, sesion["nombre"], contacto):
        raise ErrorBlueCrypt("El contacto todavía no está verificado.")
    # Primero verificamos y abrimos el mensaje. En la base solo guardamos el sobre.
    texto = abrir_mensaje(sesion, contacto, sobre, recibido)
    try:
        with conexion:
            conexion.execute("INSERT INTO mensajes_red VALUES (?, ?, ?, ?)", (
                sesion["nombre"], sobre["id"], contacto["nombre"],
                json_bytes(sobre).decode(),
            ))
    except sqlite3.IntegrityError as exc:
        raise ErrorBlueCrypt("Ese mensaje ya está guardado; repetición rechazada.") from exc
    return texto


# Recupera y verifica los mensajes guardados de la cuenta o de un contacto concreto.
def historial(conexion, sesion, nombre_contacto=None):
    """Verifica el historial local, opcionalmente de un único contacto."""
    # LEFT JOIN permite detectar mensajes cuya identidad guardada falta.
    consulta = """
        SELECT mensajes.contacto, mensajes.sobre, contactos.identidad
        FROM mensajes_red AS mensajes
        LEFT JOIN contactos_red AS contactos
            ON contactos.propietario = mensajes.propietario
            AND contactos.nombre = mensajes.contacto
        WHERE mensajes.propietario = ?
    """
    parametros = [sesion["nombre"]]
    if nombre_contacto is not None:
        cripto.validar_nombre(nombre_contacto, "contacto")
        consulta += " AND mensajes.contacto = ?"
        parametros.append(nombre_contacto)
    filas = conexion.execute(consulta + " ORDER BY mensajes.rowid", parametros).fetchall()
    resultado = []
    for nombre, sobre_json, identidad_json in filas:
        if identidad_json is None:
            raise ErrorBlueCrypt("Falta la identidad verificada del historial.")
        try:
            contacto = validar_identidad(json.loads(identidad_json))
            sobre = json.loads(sobre_json)
            # Un JSON válido puede ser una lista o un número. Aquí esperamos un sobre.
            if not isinstance(sobre, dict):
                raise ErrorBlueCrypt("El historial contiene un mensaje no verificable.")
            # Volvemos a comprobar la firma y el cifrado cada vez que leemos el historial.
            texto = abrir_mensaje(sesion, contacto, sobre,
                                  sobre.get("emisor") == nombre)
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            raise ErrorBlueCrypt("El historial contiene un mensaje no verificable.") from exc
        resultado.append({"id": sobre["id"], "emisor": sobre["emisor"],
                          "receptor": sobre["receptor"], "fecha": sobre["fecha"],
                          "texto": texto, "cifrado": sobre["cifrado"]})
    return resultado
