"""TCP autenticado para una conversación entre dos instalaciones de BlueCrypt.

La red solo transporta identidades públicas y sobres cifrados. Las firmas de
protocolo vinculan retos, roles, sesión y secuencias para impedir su reutilización.
La prueba de posesión de clave NO sustituye la comparación humana de huellas.
"""

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes

from . import criptografia as cripto
from .contactos import identidad_local, validar_identidad
from .criptografia import json_bytes
from .errores import ErrorBlueCrypt


MAX_PAQUETE = 128 * 1024
DOMINIO = b"BlueCrypt/red/v1\x00"


def _sin_duplicados(pares):
    resultado = {}
    for clave, valor in pares:
        if clave in resultado:
            raise ErrorBlueCrypt("Campo de red duplicado.")
        resultado[clave] = valor
    return resultado


def _leer_exactos(canal, cantidad, plazo=None):
    datos = bytearray()
    while len(datos) < cantidad:
        if plazo is not None and time.monotonic() > plazo:
            raise ErrorBlueCrypt("Se agotó el tiempo para recibir el paquete.")
        try:
            bloque = canal.recv(cantidad - len(datos))
        except socket.timeout:
            continue
        if not bloque:
            raise EOFError("El otro usuario ha cerrado la conexión.")
        if plazo is None:
            plazo = time.monotonic() + 15
        datos.extend(bloque)
    return bytes(datos)


def recibir_paquete(canal, plazo=None):
    longitud = struct.unpack("!I", _leer_exactos(canal, 4, plazo))[0]
    if not 1 <= longitud <= MAX_PAQUETE:
        raise ErrorBlueCrypt("El paquete de red supera el tamaño permitido.")
    cuerpo = _leer_exactos(canal, longitud, time.monotonic() + 15)
    try:
        paquete = json.loads(cuerpo.decode("utf-8"), object_pairs_hook=_sin_duplicados)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ErrorBlueCrypt("El paquete de red no contiene JSON válido.") from exc
    if not isinstance(paquete, dict):
        raise ErrorBlueCrypt("El paquete de red debe ser un objeto.")
    return paquete


def enviar_paquete(canal, paquete):
    cuerpo = json_bytes(paquete)
    if not 1 <= len(cuerpo) <= MAX_PAQUETE:
        raise ErrorBlueCrypt("El paquete de red supera el tamaño permitido.")
    canal.sendall(struct.pack("!I", len(cuerpo)) + cuerpo)


def _firmar(sesion, datos):
    firma = sesion["privada_firma"].sign(
        DOMINIO + json_bytes(datos), cripto.padding_firma(), hashes.SHA256()
    )
    return base64.b64encode(firma).decode("ascii")


def _verificar(identidad, datos, firma):
    try:
        valor = cripto.decodificar_base64(firma, "firma de red", 256, 256)
        publica = cripto.cargar_publica(identidad["publica_firma"].encode("ascii"))
        publica.verify(valor, DOMINIO + json_bytes(datos),
                       cripto.padding_firma(), hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError) as exc:
        raise ErrorBlueCrypt("La firma del protocolo de red no es válida.") from exc


def _validar_saludo(datos):
    if not isinstance(datos, dict) or set(datos) != {"version", "identidad", "reto"}:
        raise ErrorBlueCrypt("El saludo de red no es válido.")
    if type(datos["version"]) is not int or datos["version"] != 1:
        raise ErrorBlueCrypt("La versión de red no es compatible.")
    reto = datos["reto"]
    if not isinstance(reto, str) or len(reto) != 64 or any(c not in "0123456789abcdef" for c in reto):
        raise ErrorBlueCrypt("El reto de conexión no es válido.")
    validar_identidad(datos["identidad"])


class Canal:
    """Una conexión. Un lector y envíos protegidos por un bloqueo."""

    def __init__(self, canal, sesion, iniciador):
        self.socket = canal
        self.sesion = sesion
        self.remota = None
        self.id_sesion = None
        self._envios = 0
        self._recibidos = 0
        self._bloqueo = threading.Lock()
        self._aceptado = False
        self.iniciador = iniciador
        self.socket.settimeout(0.5)

    def identificar(self):
        local = {"version": 1, "identidad": identidad_local(self.sesion),
                 "reto": os.urandom(32).hex()}
        enviar_paquete(self.socket, local)
        remoto = recibir_paquete(self.socket, time.monotonic() + 15)
        _validar_saludo(remoto)
        self.remota = remoto["identidad"]
        if self.remota["nombre"] == local["identidad"]["nombre"]:
            raise ErrorBlueCrypt("Elegid nombres de usuario distintos en cada equipo.")
        inicio, respuesta = (local, remoto) if self.iniciador else (remoto, local)
        transcripcion = {"tipo": "identificacion", "iniciador": inicio,
                         "receptor": respuesta}
        self.id_sesion = hashlib.sha256(json_bytes(transcripcion)).hexdigest()
        rol = "iniciador" if self.iniciador else "receptor"
        enviar_paquete(self.socket, {"firma": _firmar(self.sesion, {
            "transcripcion": transcripcion, "rol": rol,
        })})
        prueba = recibir_paquete(self.socket, time.monotonic() + 15)
        if set(prueba) != {"firma"}:
            raise ErrorBlueCrypt("La prueba de identidad no es válida.")
        _verificar(self.remota, {"transcripcion": transcripcion,
                                "rol": "receptor" if self.iniciador else "iniciador"},
                   prueba["firma"])
        return dict(self.remota)

    def confirmar(self, aceptar):
        if self.remota is None:
            raise ErrorBlueCrypt("Primero hay que identificar al contacto.")
        datos = {"tipo": "aceptacion", "sesion": self.id_sesion,
                 "nombre": self.sesion["nombre"], "aceptar": bool(aceptar)}
        enviar_paquete(self.socket, {"datos": datos, "firma": _firmar(self.sesion, datos)})
        if not aceptar:
            raise ErrorBlueCrypt("Has rechazado la conversación.")
        paquete = recibir_paquete(self.socket, time.monotonic() + 120)
        if set(paquete) != {"datos", "firma"}:
            raise ErrorBlueCrypt("La aceptación no es válida.")
        esperado = {"tipo": "aceptacion", "sesion": self.id_sesion,
                    "nombre": self.remota["nombre"], "aceptar": True}
        _verificar(self.remota, paquete["datos"], paquete["firma"])
        if paquete["datos"] != esperado:
            raise ErrorBlueCrypt("El otro usuario ha rechazado la conversación.")
        self._aceptado = True

    def enviar(self, tipo, contenido):
        if not self._aceptado or tipo not in ("mensaje", "recibo"):
            raise ErrorBlueCrypt("La conversación no está aceptada.")
        with self._bloqueo:
            datos = {"tipo": tipo, "sesion": self.id_sesion,
                     "secuencia": self._envios, "contenido": contenido}
            enviar_paquete(self.socket, {"datos": datos, "firma": _firmar(self.sesion, datos)})
            self._envios += 1

    def recibir(self):
        if not self._aceptado:
            raise ErrorBlueCrypt("La conversación no está aceptada.")
        paquete = recibir_paquete(self.socket)
        if set(paquete) != {"datos", "firma"}:
            raise ErrorBlueCrypt("El mensaje de red no es válido.")
        datos = paquete["datos"]
        if not isinstance(datos, dict) or set(datos) != {"tipo", "sesion", "secuencia", "contenido"}:
            raise ErrorBlueCrypt("El mensaje de red no es válido.")
        _verificar(self.remota, datos, paquete["firma"])
        if (datos["sesion"] != self.id_sesion or type(datos["secuencia"]) is not int
                or datos["secuencia"] != self._recibidos
                or datos["tipo"] not in ("mensaje", "recibo")):
            raise ErrorBlueCrypt("Mensaje repetido, fuera de orden o de otra sesión.")
        self._recibidos += 1
        return datos["tipo"], datos["contenido"]

    def cerrar(self):
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.socket.close()
