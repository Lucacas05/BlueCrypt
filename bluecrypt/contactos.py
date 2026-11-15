"""Identidades públicas, contactos verificados e historial de la red.

Cada base pertenece al equipo local. Un contacto nunca contiene claves privadas.
Las tablas originales se conservan para poder abrir datos de la versión local.
"""

import hashlib
import json
import sqlite3

from cryptography.hazmat.primitives import serialization

from . import criptografia as cripto
from .errores import ErrorBlueCrypt


def json_bytes(datos):
    return json.dumps(datos, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def validar_identidad(identidad):
    if not isinstance(identidad, dict) or set(identidad) != {
        "nombre", "publica_cifrado", "publica_firma"
    }:
        raise ErrorBlueCrypt("La identidad pública no es válida.")
    cripto._validar_nombre(identidad["nombre"], "contacto")
    for campo in ("publica_cifrado", "publica_firma"):
        pem = identidad[campo]
        if not isinstance(pem, str) or len(pem) > 1024:
            raise ErrorBlueCrypt("La clave pública del contacto no es válida.")
        try:
            clave = cripto._cargar_publica(pem.encode("ascii"))
        except UnicodeEncodeError as exc:
            raise ErrorBlueCrypt("La clave pública no es ASCII.") from exc
        canonica = clave.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        if canonica != pem:
            raise ErrorBlueCrypt("La clave pública no usa el formato esperado.")
    return dict(identidad)


def identidad_local(sesion):
    identidad = {"nombre": sesion["nombre"]}
    for uso in ("cifrado", "firma"):
        identidad[f"publica_{uso}"] = sesion[f"privada_{uso}"].public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
    return validar_identidad(identidad)


def huella(identidad):
    """Vincula nombre y ambas claves; comparar por un canal independiente."""
    valor = hashlib.sha256(json_bytes(validar_identidad(identidad))).hexdigest()
    return " ".join(valor[i:i + 4] for i in range(0, len(valor), 4))


def preparar(conexion):
    with conexion:
        conexion.execute("""CREATE TABLE IF NOT EXISTS contactos_red (
            propietario TEXT NOT NULL REFERENCES usuarios(nombre),
            nombre TEXT NOT NULL, identidad TEXT NOT NULL,
            PRIMARY KEY (propietario, nombre))"""
        )
        conexion.execute("""CREATE TABLE IF NOT EXISTS mensajes_red (
            propietario TEXT NOT NULL REFERENCES usuarios(nombre),
            id TEXT NOT NULL, contacto TEXT NOT NULL, sobre TEXT NOT NULL,
            PRIMARY KEY (propietario, id))"""
        )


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
    if json.loads(fila[0]) != identidad:
        raise ErrorBlueCrypt(
            "La clave de este contacto ha cambiado. Conexión bloqueada. "
            "Verificad la identidad fuera de la aplicación."
        )
    return True


def confiar(conexion, propietario, identidad):
    """Solo llamar después de comparar la huella y aceptar explícitamente."""
    if comprobar_contacto(conexion, propietario, identidad):
        return
    with conexion:
        conexion.execute("INSERT INTO contactos_red VALUES (?, ?, ?)",
                         (propietario, identidad["nombre"], json_bytes(identidad).decode()))


def crear_mensaje(sesion, contacto, texto):
    propia = identidad_local(sesion)
    contacto = validar_identidad(contacto)
    return cripto.crear_sobre(
        propia["nombre"], contacto["nombre"], texto, sesion["privada_firma"],
        propia["publica_cifrado"].encode(), contacto["publica_cifrado"].encode(),
    )


def abrir_mensaje(sesion, contacto, sobre, recibido):
    propia = identidad_local(sesion)
    emisor, receptor = (contacto, propia) if recibido else (propia, contacto)
    if not isinstance(sobre, dict) or (
        sobre.get("emisor"), sobre.get("receptor")
    ) != (emisor["nombre"], receptor["nombre"]):
        raise ErrorBlueCrypt("El mensaje no pertenece a esta conversación.")
    return cripto.abrir_sobre(sobre, propia["nombre"], sesion["privada_cifrado"],
                              emisor["publica_firma"].encode())


def guardar_mensaje(conexion, sesion, contacto, sobre, recibido):
    if not comprobar_contacto(conexion, sesion["nombre"], contacto):
        raise ErrorBlueCrypt("El contacto todavía no está verificado.")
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


def historial(conexion, sesion, nombre_contacto=None):
    """Verifica el historial local, opcionalmente de un único contacto."""
    condicion = "propietario = ?"
    parametros = [sesion["nombre"]]
    if nombre_contacto is not None:
        cripto._validar_nombre(nombre_contacto, "contacto")
        condicion += " AND contacto = ?"
        parametros.append(nombre_contacto)
    filas = conexion.execute(
        "SELECT contacto, sobre FROM mensajes_red WHERE " + condicion + " ORDER BY rowid",
        parametros,
    ).fetchall()
    resultado = []
    for nombre, serializado in filas:
        fila = conexion.execute(
            "SELECT identidad FROM contactos_red WHERE propietario = ? AND nombre = ?",
            (sesion["nombre"], nombre),
        ).fetchone()
        if fila is None:
            raise ErrorBlueCrypt("Falta la identidad verificada del historial.")
        try:
            contacto = validar_identidad(json.loads(fila[0]))
            sobre = json.loads(serializado)
            texto = abrir_mensaje(sesion, contacto, sobre,
                                  sobre.get("emisor") == nombre)
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            raise ErrorBlueCrypt("El historial contiene un mensaje no verificable.") from exc
        resultado.append({"id": sobre["id"], "emisor": sobre["emisor"],
                          "receptor": sobre["receptor"], "fecha": sobre["fecha"],
                          "texto": texto, "cifrado": sobre["cifrado"]})
    return resultado
