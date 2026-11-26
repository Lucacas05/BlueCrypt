"""Operaciones criptográficas de BlueCrypt.

Cada mensaje usa una clave AES-256 nueva. La firma RSA-PSS cubre el sobre
completo y el cifrado AES-GCM autentica los metadatos mediante AAD. Los dos
pares RSA de cada usuario están separados por uso: uno cifra y otro firma.
"""

from __future__ import annotations

import base64
import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import bcrypt
from cryptography.exceptions import (
    InvalidSignature,
    InvalidTag,
    UnsupportedAlgorithm,
)
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .errores import ErrorBlueCrypt

_COSTE_BCRYPT = 12
# Hash bcrypt de un valor aleatorio descartado. Se compara cuando el usuario no
# existe para que el login tarde lo mismo y no revele qué cuentas hay.
HASH_SENUELO = b"$2b$12$CCRDBfvnk/5DZT0ZDubWc.FHAJg/Uo5jvMwaJar9893fj.zfa5a6m"
# Parámetros de scrypt para la clave que envuelve cada privada (unos 128 MiB).
_SCRYPT_N = 2**17
_SCRYPT_R = 8
_SCRYPT_P = 1
_TAMANO_SAL = 16
_CABECERA_PRIVADA = b"BlueCrypt/privada/v1\x00"
_MIN_BYTES_CONTRASENA = 12
_MAX_BYTES_CONTRASENA = 72
_TAMANO_RSA = 2048
_EXPONENTE_RSA = 65537
_TAMANO_CLAVE_AES = 32
_TAMANO_NONCE = 12
_TAMANO_ETIQUETA_GCM = 16
_TAMANO_BLOQUE_RSA = _TAMANO_RSA // 8
_MAX_CARACTERES_TEXTO = 10000
_MAX_BYTES_TEXTO = 4 * _MAX_CARACTERES_TEXTO  # Cada carácter UTF-8 ocupa hasta 4 bytes.
_MIN_BYTES_CIFRADO = 1 + _TAMANO_ETIQUETA_GCM
_MAX_BYTES_CIFRADO = _MAX_BYTES_TEXTO + _TAMANO_ETIQUETA_GCM

_PATRON_NOMBRE = re.compile(r"^[a-z0-9_]{3,30}$")
_PATRON_ID = re.compile(r"^[0-9a-f]{32}$")
_PATRON_FECHA = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$"
)

_CAMPOS_METADATOS = ("version", "id", "fecha", "emisor", "receptor")
_LONGITUDES_BINARIAS = {
    "nonce": (_TAMANO_NONCE, _TAMANO_NONCE),
    "cifrado": (_MIN_BYTES_CIFRADO, _MAX_BYTES_CIFRADO),
    "clave_emisor": (_TAMANO_BLOQUE_RSA, _TAMANO_BLOQUE_RSA),
    "clave_receptor": (_TAMANO_BLOQUE_RSA, _TAMANO_BLOQUE_RSA),
    "firma": (_TAMANO_BLOQUE_RSA, _TAMANO_BLOQUE_RSA),
}
_CAMPOS_SOBRE = set(_CAMPOS_METADATOS) | _LONGITUDES_BINARIAS.keys()


# Pasa la contraseña a bytes UTF-8 tal como la escribió el usuario.
def _bytes_contrasena(contrasena: str) -> bytes:
    if not isinstance(contrasena, str):
        raise ErrorBlueCrypt("La contraseña debe ser texto.")
    try:
        return contrasena.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ErrorBlueCrypt("La contraseña no es válida.") from exc


def _validar_contrasena(contrasena: str) -> bytes:
    """Devuelve los bytes UTF-8 sin recortar ni normalizar el texto."""
    datos = _bytes_contrasena(contrasena)
    if not _MIN_BYTES_CONTRASENA <= len(datos) <= _MAX_BYTES_CONTRASENA:
        raise ErrorBlueCrypt(
            "La contraseña debe ocupar entre 12 y 72 bytes UTF-8."
        )
    return datos


def hash_contrasena(contrasena: str) -> bytes:
    """Calcula un hash bcrypt con coste 12 sin truncar la contraseña."""
    datos = _validar_contrasena(contrasena)
    # Creamos una sal nueva cada vez. El hash que guardamos ya incluye esa sal.
    return bcrypt.hashpw(datos, bcrypt.gensalt(rounds=_COSTE_BCRYPT))


def verifica_contrasena(contrasena: str, hash_guardado: bytes) -> bool:
    """Comprueba una contraseña sin propagar errores de datos corruptos."""
    if not isinstance(hash_guardado, bytes):
        return False
    try:
        datos = _validar_contrasena(contrasena)
        return bcrypt.checkpw(datos, hash_guardado)
    except (TypeError, ValueError):
        return False


def _derivar_clave_privada(contrasena: bytes, sal: bytes) -> bytes:
    # scrypt exige mucha memoria por intento y frena los ataques con GPU.
    return Scrypt(salt=sal, length=_TAMANO_CLAVE_AES, n=_SCRYPT_N,
                  r=_SCRYPT_R, p=_SCRYPT_P).derive(contrasena)


def proteger_privada(clave: rsa.RSAPrivateKey, contrasena: str) -> bytes:
    """Cifra la privada PKCS#8 con AES-256-GCM y una clave derivada con scrypt."""
    datos_contrasena = _validar_contrasena(contrasena)
    sal = os.urandom(_TAMANO_SAL)
    nonce = os.urandom(_TAMANO_NONCE)
    der = clave.private_bytes(
        serialization.Encoding.DER,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    # La cabecera y la sal van como AAD: si alguien las cambia, GCM lo detecta.
    cabecera = _CABECERA_PRIVADA + sal
    cifrado = AESGCM(_derivar_clave_privada(datos_contrasena, sal)).encrypt(
        nonce, der, cabecera
    )
    return cabecera + nonce + cifrado


def es_privada_antigua(datos: bytes) -> bool:
    """Indica si la privada sigue en el PEM cifrado de versiones anteriores."""
    return isinstance(datos, (bytes, bytearray)) and bytes(datos).startswith(b"-----BEGIN")


# Pasa la clave pública a PEM para poder guardarla e intercambiarla.
def serializar_publica(clave: rsa.RSAPublicKey) -> bytes:
    return clave.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def crear_claves(contrasena: str) -> dict[str, bytes]:
    """Crea dos pares RSA-2048 separados para cifrado y para firma."""
    _validar_contrasena(contrasena)
    # Un par protege las claves AES. El otro lo usamos para firmar.
    claves = {}
    for uso in ("cifrado", "firma"):
        privada = rsa.generate_private_key(
            public_exponent=_EXPONENTE_RSA,
            key_size=_TAMANO_RSA,
        )
        claves[f"privada_{uso}"] = proteger_privada(privada, contrasena)
        claves[f"publica_{uso}"] = serializar_publica(privada.public_key())
    return claves


def cargar_privada(datos: bytes, contrasena: str) -> rsa.RSAPrivateKey:
    """Desbloquea una clave privada RSA-2048 protegida con contraseña."""
    if not isinstance(datos, (bytes, bytearray)):
        raise ErrorBlueCrypt("La clave privada no es válida.")
    datos = bytes(datos)
    try:
        datos_contrasena = _bytes_contrasena(contrasena)
        if es_privada_antigua(datos):
            # Cuentas creadas antes de usar scrypt; el login las vuelve a cifrar.
            clave = serialization.load_pem_private_key(datos, password=datos_contrasena)
        else:
            inicio_nonce = len(_CABECERA_PRIVADA) + _TAMANO_SAL
            if not datos.startswith(_CABECERA_PRIVADA) or len(datos) <= inicio_nonce + _TAMANO_NONCE:
                raise ValueError("Formato de privada desconocido.")
            cabecera = datos[:inicio_nonce]
            nonce = datos[inicio_nonce:inicio_nonce + _TAMANO_NONCE]
            clave_aes = _derivar_clave_privada(datos_contrasena, cabecera[len(_CABECERA_PRIVADA):])
            der = AESGCM(clave_aes).decrypt(nonce, datos[inicio_nonce + _TAMANO_NONCE:], cabecera)
            clave = serialization.load_der_private_key(der, password=None)
    except (TypeError, ValueError, InvalidTag, UnsupportedAlgorithm) as exc:
        raise ErrorBlueCrypt("No se pudo desbloquear la clave privada.") from exc
    if not isinstance(clave, rsa.RSAPrivateKey) or clave.key_size != _TAMANO_RSA:
        raise ErrorBlueCrypt("La clave privada no es RSA de 2048 bits.")
    return clave


# Lee una clave pública en PEM y comprueba que sea RSA-2048.
def cargar_publica(pem: bytes) -> rsa.RSAPublicKey:
    if not isinstance(pem, (bytes, bytearray)):
        raise ErrorBlueCrypt("La clave pública no es válida.")
    try:
        clave = serialization.load_pem_public_key(bytes(pem))
    except (TypeError, ValueError, UnsupportedAlgorithm) as exc:
        raise ErrorBlueCrypt("La clave pública no es válida.") from exc
    if not isinstance(clave, rsa.RSAPublicKey) or clave.key_size != _TAMANO_RSA:
        raise ErrorBlueCrypt("La clave pública no es RSA de 2048 bits.")
    return clave


# Comprueba que la privada que vamos a usar sea del tipo y tamaño esperados.
def _validar_privada_rsa(clave: object, uso: str) -> rsa.RSAPrivateKey:
    if not isinstance(clave, rsa.RSAPrivateKey) or clave.key_size != _TAMANO_RSA:
        raise ErrorBlueCrypt(f"La clave privada de {uso} no es válida.")
    return clave


# Prepara OAEP con SHA-256 para cifrar y recuperar la clave AES.
def _padding_oaep() -> padding.OAEP:
    return padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )


def padding_firma() -> padding.PSS:
    """Parámetros RSA-PSS compartidos por las firmas de mensajes y de red."""
    return padding.PSS(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        salt_length=padding.PSS.DIGEST_LENGTH,
    )


def json_bytes(datos: dict[str, Any]) -> bytes:
    """Ordena el JSON para firmar y verificar exactamente los mismos bytes."""
    return json.dumps(
        datos,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


# Saca del sobre los campos que GCM va a comprobar como datos asociados.
def _metadatos(sobre: dict[str, Any]) -> dict[str, Any]:
    return {campo: sobre[campo] for campo in _CAMPOS_METADATOS}


# Comprueba que un nombre recibido tenga el formato que admite BlueCrypt.
def validar_nombre(nombre: object, rol: str) -> str:
    if not isinstance(nombre, str) or not _PATRON_NOMBRE.fullmatch(nombre):
        raise ErrorBlueCrypt(f"El nombre de {rol} no es válido.")
    return nombre


# Comprueba que el mensaje sea texto válido y que quepa antes de cifrarlo.
def _validar_texto(texto: object) -> bytes:
    if not isinstance(texto, str):
        raise ErrorBlueCrypt("El mensaje debe ser texto.")
    if not texto.strip():
        raise ErrorBlueCrypt("El mensaje no puede estar vacío.")
    if len(texto) > _MAX_CARACTERES_TEXTO:
        raise ErrorBlueCrypt("El mensaje supera los 10000 caracteres.")
    try:
        return texto.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ErrorBlueCrypt("El mensaje no es texto UTF-8 válido.") from exc


# Comprueba que la fecha recibida exista y esté escrita en UTC.
def _validar_fecha(fecha: object) -> None:
    if not isinstance(fecha, str) or not _PATRON_FECHA.fullmatch(fecha):
        raise ErrorBlueCrypt("La fecha del sobre no es ISO UTC.")
    try:
        datetime.fromisoformat(fecha)
    except ValueError as exc:
        raise ErrorBlueCrypt("La fecha del sobre no es ISO UTC.") from exc


# Pasa los datos binarios a texto base64 para incluirlos en el JSON.
def _codificar_base64(datos: bytes) -> str:
    return base64.b64encode(datos).decode("ascii")


def decodificar_base64(
    valor: object,
    campo: str,
    minimo: int,
    maximo: int,
) -> bytes:
    """Decodifica base64 estándar, canónico y con tamaño dentro del límite."""
    if not isinstance(valor, str):
        raise ErrorBlueCrypt(f"El campo {campo} del sobre no es válido.")
    limite_codificado = 4 * ((maximo + 2) // 3)
    if len(valor) > limite_codificado:
        raise ErrorBlueCrypt(f"El campo {campo} del sobre es demasiado grande.")
    try:
        datos = base64.b64decode(valor, validate=True)
    except ValueError as exc:
        raise ErrorBlueCrypt(
            f"El campo {campo} del sobre no es base64 válido."
        ) from exc
    # Pedimos una sola forma de escribir cada valor en base64.
    if _codificar_base64(datos) != valor:
        raise ErrorBlueCrypt(
            f"El campo {campo} del sobre no usa base64 canónico."
        )
    if not minimo <= len(datos) <= maximo:
        raise ErrorBlueCrypt(f"El tamaño del campo {campo} no es válido.")
    return datos


def _validar_esquema_sobre(sobre: object) -> dict[str, bytes]:
    """Valida tipos, nombres, fecha y longitudes antes de tocar la firma."""
    if not isinstance(sobre, dict):
        raise ErrorBlueCrypt("El sobre debe ser un diccionario.")
    if sobre.keys() != _CAMPOS_SOBRE:
        raise ErrorBlueCrypt("El sobre no tiene exactamente los campos esperados.")

    version = sobre["version"]
    if type(version) is not int or version != 1:
        raise ErrorBlueCrypt("La versión del sobre no es válida.")

    validar_nombre(sobre["emisor"], "emisor")
    validar_nombre(sobre["receptor"], "receptor")

    identificador = sobre["id"]
    if not isinstance(identificador, str) or not _PATRON_ID.fullmatch(
        identificador
    ):
        raise ErrorBlueCrypt("El identificador del sobre no es válido.")

    _validar_fecha(sobre["fecha"])

    return {
        campo: decodificar_base64(sobre[campo], campo, minimo, maximo)
        for campo, (minimo, maximo) in _LONGITUDES_BINARIAS.items()
    }


def crear_sobre(
    emisor: str,
    receptor: str,
    texto: str,
    privada_firma: rsa.RSAPrivateKey,
    publica_emisor: bytes,
    publica_receptor: bytes,
) -> dict[str, object]:
    """Construye, cifra y firma un sobre para emisor y receptor."""
    emisor = validar_nombre(emisor, "emisor")
    receptor = validar_nombre(receptor, "receptor")
    datos_texto = _validar_texto(texto)
    privada_firma = _validar_privada_rsa(privada_firma, "firma")
    clave_publica_emisor = cargar_publica(publica_emisor)
    clave_publica_receptor = cargar_publica(publica_receptor)

    metadatos: dict[str, Any] = {
        "version": 1,
        "id": uuid.uuid4().hex,
        "fecha": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        "emisor": emisor,
        "receptor": receptor,
    }
    # Los metadatos viajan en claro y GCM comprueba si alguien los cambia.
    aad = json_bytes(metadatos)

    # Cada mensaje lleva su propia clave AES y un nonce aleatorio.
    clave_aes = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(_TAMANO_NONCE)
    cifrado = AESGCM(clave_aes).encrypt(nonce, datos_texto, aad)

    # Ciframos la clave AES para los dos, así ambos pueden leer su historial.
    oaep = _padding_oaep()
    clave_emisor = clave_publica_emisor.encrypt(clave_aes, oaep)
    clave_receptor = clave_publica_receptor.encrypt(clave_aes, oaep)
    sobre: dict[str, Any] = {
        **metadatos,
        "nonce": _codificar_base64(nonce),
        "cifrado": _codificar_base64(cifrado),
        "clave_emisor": _codificar_base64(clave_emisor),
        "clave_receptor": _codificar_base64(clave_receptor),
    }
    try:
        firma = privada_firma.sign(
            json_bytes(sobre),
            padding_firma(),
            hashes.SHA256(),
        )
    except (TypeError, ValueError) as exc:
        raise ErrorBlueCrypt("No se pudo firmar el sobre.") from exc
    sobre["firma"] = _codificar_base64(firma)
    return sobre


def _verificar_sobre(
    sobre: object,
    publica_firma: bytes,
) -> dict[str, bytes]:
    """Valida el esquema y la firma; devuelve los bytes ya decodificados."""
    decodificados = _validar_esquema_sobre(sobre)
    clave_publica = cargar_publica(publica_firma)
    # La firma se añadió al final. Verificamos los mismos campos que firmó el emisor.
    datos_firmados = json_bytes(
        {campo: valor for campo, valor in sobre.items() if campo != "firma"}
    )
    try:
        clave_publica.verify(
            decodificados["firma"],
            datos_firmados,
            padding_firma(),
            hashes.SHA256(),
        )
    except InvalidSignature as exc:
        raise ErrorBlueCrypt("La firma del sobre no es válida.") from exc
    return decodificados


def verificar_sobre(sobre: dict[str, object], publica_firma: bytes) -> None:
    """Comprueba el esquema completo y la firma del emisor."""
    _verificar_sobre(sobre, publica_firma)


def abrir_sobre(
    sobre: dict[str, object],
    nombre: str,
    privada_cifrado: rsa.RSAPrivateKey,
    publica_firma: bytes,
) -> str:
    """Verifica la firma y descifra el sobre para un participante."""
    # Comprobamos la firma antes de intentar recuperar la clave AES.
    decodificados = _verificar_sobre(sobre, publica_firma)
    if not isinstance(nombre, str) or nombre not in (
        sobre["emisor"],
        sobre["receptor"],
    ):
        raise ErrorBlueCrypt("El usuario no participa en este mensaje.")

    privada_cifrado = _validar_privada_rsa(privada_cifrado, "cifrado")
    campo_clave = "clave_emisor" if nombre == sobre["emisor"] else "clave_receptor"
    clave_envuelta = decodificados[campo_clave]

    try:
        clave_aes = privada_cifrado.decrypt(clave_envuelta, _padding_oaep())
    except (TypeError, ValueError) as exc:
        raise ErrorBlueCrypt("No se pudo abrir la clave del mensaje.") from exc
    if len(clave_aes) != _TAMANO_CLAVE_AES:
        raise ErrorBlueCrypt("No se pudo abrir la clave del mensaje.")

    # GCM solo devuelve el texto si la etiqueta pasa la comprobación.
    aad = json_bytes(_metadatos(sobre))
    try:
        datos = AESGCM(clave_aes).decrypt(
            decodificados["nonce"],
            decodificados["cifrado"],
            aad,
        )
    except (InvalidTag, TypeError, ValueError) as exc:
        raise ErrorBlueCrypt("No se pudo descifrar el mensaje.") from exc
    if not 1 <= len(datos) <= _MAX_BYTES_TEXTO:
        raise ErrorBlueCrypt("El mensaje descifrado no tiene un tamaño válido.")
    try:
        texto = datos.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ErrorBlueCrypt("El mensaje descifrado no es UTF-8 válido.") from exc
    # Un sobre firmado también debe respetar los límites de la aplicación.
    _validar_texto(texto)
    return texto
