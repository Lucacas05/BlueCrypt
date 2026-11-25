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
# Este prefijo distingue las firmas de red de las firmas de los sobres.
DOMINIO = b"BlueCrypt/red/v1\x00"


# Construye el objeto JSON y rechaza los campos que aparecen más de una vez.
def _sin_duplicados(pares):
    resultado = {}
    for clave, valor in pares:
        if clave in resultado:
            raise ErrorBlueCrypt("Campo de red duplicado.")
        resultado[clave] = valor
    return resultado


# Lee del socket los bytes pedidos y controla el plazo y el cierre de la conexión.
def _leer_exactos(canal, cantidad, plazo=None):
    # TCP puede entregar un paquete en varios trozos, así que vamos juntando los bytes.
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


# Lee la longitud y el contenido de un paquete TCP y comprueba que sea un objeto JSON.
def recibir_paquete(canal, plazo=None):
    # Los primeros cuatro bytes indican cuánto ocupa el JSON. Revisamos el límite antes de leerlo.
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


# Manda el objeto JSON precedido de su longitud para que el otro equipo pueda leerlo.
def enviar_paquete(canal, paquete):
    cuerpo = json_bytes(paquete)
    if not 1 <= len(cuerpo) <= MAX_PAQUETE:
        raise ErrorBlueCrypt("El paquete de red supera el tamaño permitido.")
    canal.sendall(struct.pack("!I", len(cuerpo)) + cuerpo)


# Firma los datos del protocolo con la clave privada de la sesión.
def _firmar(sesion, datos):
    firma = sesion["privada_firma"].sign(
        DOMINIO + json_bytes(datos), cripto.padding_firma(), hashes.SHA256()
    )
    return base64.b64encode(firma).decode("ascii")


# Comprueba la firma de red con la clave pública del contacto.
def _verificar(identidad, datos, firma):
    try:
        valor = cripto.decodificar_base64(firma, "firma de red", 256, 256)
        publica = cripto.cargar_publica(identidad["publica_firma"].encode("ascii"))
        publica.verify(valor, DOMINIO + json_bytes(datos),
                       cripto.padding_firma(), hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError) as exc:
        raise ErrorBlueCrypt("La firma del protocolo de red no es válida.") from exc


# Revisa la versión del protocolo, el reto y la identidad del primer paquete.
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

    # Prepara el socket de una conversación y los contadores de sus paquetes.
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

    # Intercambia saludos y verifica la firma del otro equipo sobre esos datos.
    def identificar(self):
        # Cada equipo manda sus claves públicas y un reto nuevo para esta conexión.
        local = {"version": 1, "identidad": identidad_local(self.sesion),
                 "reto": os.urandom(32).hex()}
        enviar_paquete(self.socket, local)
        remoto = recibir_paquete(self.socket, time.monotonic() + 15)
        _validar_saludo(remoto)
        self.remota = remoto["identidad"]
        if self.remota["nombre"] == local["identidad"]["nombre"]:
            raise ErrorBlueCrypt("Elegid nombres de usuario distintos en cada equipo.")
        # Ordenamos los saludos por rol para que los dos calculen el mismo ID de sesión.
        if self.iniciador:
            inicio, respuesta = local, remoto
            rol_local, rol_remoto = "iniciador", "receptor"
        else:
            inicio, respuesta = remoto, local
            rol_local, rol_remoto = "receptor", "iniciador"
        transcripcion = {"tipo": "identificacion", "iniciador": inicio,
                         "receptor": respuesta}
        self.id_sesion = hashlib.sha256(json_bytes(transcripcion)).hexdigest()
        enviar_paquete(self.socket, {"firma": _firmar(self.sesion, {
            "transcripcion": transcripcion, "rol": rol_local,
        })})
        prueba = recibir_paquete(self.socket, time.monotonic() + 15)
        if set(prueba) != {"firma"}:
            raise ErrorBlueCrypt("La prueba de identidad no es válida.")
        # Esta firma demuestra que el otro equipo tiene la privada de la clave que anunció.
        datos_firmados = {"transcripcion": transcripcion, "rol": rol_remoto}
        _verificar(self.remota, datos_firmados, prueba["firma"])
        return dict(self.remota)

    # Intercambia las decisiones firmadas y abre el chat cuando ambos aceptan.
    def confirmar(self, aceptar):
        if self.remota is None:
            raise ErrorBlueCrypt("Primero hay que identificar al contacto.")
        # Firmamos la decisión con el ID de sesión para que solo valga en esta conexión.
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

    # Firma y envía un mensaje o recibo con el siguiente número de secuencia.
    def enviar(self, tipo, contenido):
        if not self._aceptado or tipo not in ("mensaje", "recibo"):
            raise ErrorBlueCrypt("La conversación no está aceptada.")
        # El bloqueo mantiene en orden los envíos y su contador.
        with self._bloqueo:
            datos = {"tipo": tipo, "sesion": self.id_sesion,
                     "secuencia": self._envios, "contenido": contenido}
            enviar_paquete(self.socket, {"datos": datos, "firma": _firmar(self.sesion, datos)})
            self._envios += 1

    # Lee un mensaje o recibo y comprueba su firma, su sesión y su orden.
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
        # Tiene que ser el siguiente paquete esperado de esta sesión.
        if (datos["sesion"] != self.id_sesion or type(datos["secuencia"]) is not int
                or datos["secuencia"] != self._recibidos
                or datos["tipo"] not in ("mensaje", "recibo")):
            raise ErrorBlueCrypt("Mensaje repetido, fuera de orden o de otra sesión.")
        self._recibidos += 1
        return datos["tipo"], datos["contenido"]

    # Cierra el socket de la conversación para terminar la comunicación.
    def cerrar(self):
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.socket.close()
