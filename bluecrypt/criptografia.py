"""Operaciones criptográficas de BlueCrypt.

Cada mensaje usa una clave AES-256 nueva. La firma RSA-PSS cubre el sobre
completo y el cifrado AES-GCM autentica los metadatos mediante AAD. Los dos
pares RSA de cada usuario están separados por uso: uno cifra y otro firma.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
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

from .errores import ErrorBlueCrypt

_COSTE_BCRYPT = 12
_MIN_BYTES_CONTRASENA = 12
_MAX_BYTES_CONTRASENA = 72
_TAMANO_RSA = 2048
_EXPONENTE_RSA = 65537
_TAMANO_CLAVE_AES = 32
_TAMANO_NONCE = 12
_TAMANO_CLAVE_ENVUELTA = 256
_TAMANO_FIRMA = 256
_MAX_CARACTERES_TEXTO = 10000
_MAX_BYTES_TEXTO = 40000
_MIN_BYTES_CIFRADO = 1 + 16
_MAX_BYTES_CIFRADO = _MAX_BYTES_TEXTO + 16

_PATRON_NOMBRE = re.compile(r"^[a-z0-9_]{3,30}$")
_PATRON_ID = re.compile(r"^[0-9a-f]{32}$")
_PATRON_FECHA = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$"
)

_CAMPOS_METADATOS = ("version", "id", "fecha", "emisor", "receptor")
_CAMPOS_SOBRE = frozenset(
    {
        "version",
        "id",
        "fecha",
        "emisor",
        "receptor",
        "nonce",
        "cifrado",
        "clave_emisor",
        "clave_receptor",
        "firma",
    }
)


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
    return bcrypt.hashpw(datos, bcrypt.gensalt(rounds=_COSTE_BCRYPT))


def verifica_contrasena(contrasena: str, hash_guardado: bytes) -> bool:
    """Comprueba una contraseña sin propagar errores de datos corruptos."""
    try:
        datos = _bytes_contrasena(contrasena)
    except ErrorBlueCrypt:
        return False
    if not _MIN_BYTES_CONTRASENA <= len(datos) <= _MAX_BYTES_CONTRASENA:
        return False
    if not isinstance(hash_guardado, bytes):
        return False
    try:
        return bcrypt.checkpw(datos, hash_guardado)
    except (TypeError, ValueError):
        return False


def _proteger_privada(clave: rsa.RSAPrivateKey, contrasena: bytes) -> bytes:
    return clave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(contrasena),
    )


def _serializar_publica(clave: rsa.RSAPublicKey) -> bytes:
    return clave.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def crear_claves(contrasena: str) -> dict[str, bytes]:
    """Crea dos pares RSA-2048 separados para cifrado y para firma."""
    datos_contrasena = _validar_contrasena(contrasena)
    privada_cifrado = rsa.generate_private_key(
        public_exponent=_EXPONENTE_RSA,
        key_size=_TAMANO_RSA,
    )
    privada_firma = rsa.generate_private_key(
        public_exponent=_EXPONENTE_RSA,
        key_size=_TAMANO_RSA,
    )
    return {
        "privada_cifrado": _proteger_privada(privada_cifrado, datos_contrasena),
        "publica_cifrado": _serializar_publica(privada_cifrado.public_key()),
        "privada_firma": _proteger_privada(privada_firma, datos_contrasena),
        "publica_firma": _serializar_publica(privada_firma.public_key()),
    }


def cargar_privada(pem: bytes, contrasena: str) -> rsa.RSAPrivateKey:
    """Desbloquea una clave privada RSA-2048 protegida con contraseña."""
    if not isinstance(pem, (bytes, bytearray)):
        raise ErrorBlueCrypt("La clave privada no es válida.")
    try:
        datos_contrasena = _bytes_contrasena(contrasena)
        clave = serialization.load_pem_private_key(
            bytes(pem),
            password=datos_contrasena,
        )
    except (ErrorBlueCrypt, TypeError, ValueError, UnsupportedAlgorithm) as exc:
        raise ErrorBlueCrypt("No se pudo desbloquear la clave privada.") from exc
    if not isinstance(clave, rsa.RSAPrivateKey) or clave.key_size != _TAMANO_RSA:
        raise ErrorBlueCrypt("La clave privada no es RSA de 2048 bits.")
    return clave


def _cargar_publica(pem: bytes) -> rsa.RSAPublicKey:
    if not isinstance(pem, (bytes, bytearray)):
        raise ErrorBlueCrypt("La clave pública no es válida.")
    try:
        clave = serialization.load_pem_public_key(bytes(pem))
    except (TypeError, ValueError, UnsupportedAlgorithm) as exc:
        raise ErrorBlueCrypt("La clave pública no es válida.") from exc
    if not isinstance(clave, rsa.RSAPublicKey) or clave.key_size != _TAMANO_RSA:
        raise ErrorBlueCrypt("La clave pública no es RSA de 2048 bits.")
    return clave


def _validar_privada_rsa(clave: object, uso: str) -> rsa.RSAPrivateKey:
    if not isinstance(clave, rsa.RSAPrivateKey) or clave.key_size != _TAMANO_RSA:
        raise ErrorBlueCrypt(f"La clave privada de {uso} no es válida.")
    return clave


def _padding_oaep() -> padding.OAEP:
    return padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )


def _padding_firma() -> padding.PSS:
    return padding.PSS(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        salt_length=padding.PSS.DIGEST_LENGTH,
    )


def _json_canonico(datos: dict[str, Any]) -> bytes:
    return json.dumps(
        datos,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _metadatos(sobre: dict[str, Any]) -> dict[str, Any]:
    return {campo: sobre[campo] for campo in _CAMPOS_METADATOS}


def _validar_nombre(nombre: object, rol: str) -> str:
    if not isinstance(nombre, str) or not _PATRON_NOMBRE.fullmatch(nombre):
        raise ErrorBlueCrypt(f"El nombre de {rol} no es válido.")
    return nombre


def _validar_texto(texto: object) -> bytes:
    if not isinstance(texto, str):
        raise ErrorBlueCrypt("El mensaje debe ser texto.")
    if not texto.strip():
        raise ErrorBlueCrypt("El mensaje no puede estar vacío.")
    if len(texto) > _MAX_CARACTERES_TEXTO:
        raise ErrorBlueCrypt("El mensaje supera los 10000 caracteres.")
    try:
        datos = texto.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ErrorBlueCrypt("El mensaje no es texto UTF-8 válido.") from exc
    if len(datos) > _MAX_BYTES_TEXTO:
        raise ErrorBlueCrypt("El mensaje supera los 40000 bytes UTF-8.")
    return datos


def _fecha_actual() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _validar_fecha(fecha: object) -> None:
    if not isinstance(fecha, str) or not _PATRON_FECHA.fullmatch(fecha):
        raise ErrorBlueCrypt("La fecha del sobre no es ISO UTC.")
    try:
        momento = datetime.fromisoformat(
            fecha[:-1] + "+00:00" if fecha.endswith("Z") else fecha
        )
    except ValueError as exc:
        raise ErrorBlueCrypt("La fecha del sobre no es ISO UTC.") from exc
    if momento.tzinfo is None or momento.utcoffset() != timedelta(0):
        raise ErrorBlueCrypt("La fecha del sobre no es UTC.")


def _codificar_base64(datos: bytes) -> str:
    return base64.b64encode(datos).decode("ascii")


def _decodificar_base64(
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
        valor.encode("ascii")
        datos = base64.b64decode(valor, validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ErrorBlueCrypt(
            f"El campo {campo} del sobre no es base64 válido."
        ) from exc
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
    if set(sobre.keys()) != _CAMPOS_SOBRE:
        raise ErrorBlueCrypt("El sobre no tiene exactamente los campos esperados.")

    version = sobre["version"]
    if type(version) is not int or version != 1:
        raise ErrorBlueCrypt("La versión del sobre no es válida.")

    _validar_nombre(sobre["emisor"], "emisor")
    _validar_nombre(sobre["receptor"], "receptor")

    identificador = sobre["id"]
    if not isinstance(identificador, str) or not _PATRON_ID.fullmatch(
        identificador
    ):
        raise ErrorBlueCrypt("El identificador del sobre no es válido.")

    _validar_fecha(sobre["fecha"])

    return {
        "nonce": _decodificar_base64(
            sobre["nonce"], "nonce", _TAMANO_NONCE, _TAMANO_NONCE
        ),
        "cifrado": _decodificar_base64(
            sobre["cifrado"],
            "cifrado",
            _MIN_BYTES_CIFRADO,
            _MAX_BYTES_CIFRADO,
        ),
        "clave_emisor": _decodificar_base64(
            sobre["clave_emisor"],
            "clave_emisor",
            _TAMANO_CLAVE_ENVUELTA,
            _TAMANO_CLAVE_ENVUELTA,
        ),
        "clave_receptor": _decodificar_base64(
            sobre["clave_receptor"],
            "clave_receptor",
            _TAMANO_CLAVE_ENVUELTA,
            _TAMANO_CLAVE_ENVUELTA,
        ),
        "firma": _decodificar_base64(
            sobre["firma"],
            "firma",
            _TAMANO_FIRMA,
            _TAMANO_FIRMA,
        ),
    }


def _envolver_clave(
    publica: rsa.RSAPublicKey,
    clave_aes: bytes,
) -> bytes:
    return publica.encrypt(clave_aes, _padding_oaep())


def crear_sobre(
    emisor: str,
    receptor: str,
    texto: str,
    privada_firma: rsa.RSAPrivateKey,
    publica_emisor: bytes,
    publica_receptor: bytes,
) -> dict[str, object]:
    """Construye, cifra y firma un sobre para emisor y receptor."""
    emisor = _validar_nombre(emisor, "emisor")
    receptor = _validar_nombre(receptor, "receptor")
    datos_texto = _validar_texto(texto)
    privada_firma = _validar_privada_rsa(privada_firma, "firma")
    clave_publica_emisor = _cargar_publica(publica_emisor)
    clave_publica_receptor = _cargar_publica(publica_receptor)

    metadatos: dict[str, Any] = {
        "version": 1,
        "id": uuid.uuid4().hex,
        "fecha": _fecha_actual(),
        "emisor": emisor,
        "receptor": receptor,
    }
    aad = _json_canonico(metadatos)

    clave_aes = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(_TAMANO_NONCE)
    cifrado = AESGCM(clave_aes).encrypt(nonce, datos_texto, aad)

    sobre: dict[str, Any] = {
        **metadatos,
        "nonce": _codificar_base64(nonce),
        "cifrado": _codificar_base64(cifrado),
        "clave_emisor": _codificar_base64(
            _envolver_clave(clave_publica_emisor, clave_aes)
        ),
        "clave_receptor": _codificar_base64(
            _envolver_clave(clave_publica_receptor, clave_aes)
        ),
    }
    try:
        firma = privada_firma.sign(
            _json_canonico(sobre),
            _padding_firma(),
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
    clave_publica = _cargar_publica(publica_firma)
    if not isinstance(sobre, dict):
        # _validar_esquema_sobre ya lo garantiza; mantiene el tipado claro.
        raise ErrorBlueCrypt("El sobre debe ser un diccionario.")
    datos_firmados = _json_canonico(
        {campo: valor for campo, valor in sobre.items() if campo != "firma"}
    )
    try:
        clave_publica.verify(
            decodificados["firma"],
            datos_firmados,
            _padding_firma(),
            hashes.SHA256(),
        )
    except InvalidSignature as exc:
        raise ErrorBlueCrypt("La firma del sobre no es válida.") from exc
    return decodificados


def verificar_sobre(sobre: dict[str, object], publica_firma: bytes) -> None:
    """Comprueba el esquema completo y la firma del emisor."""
    _verificar_sobre(sobre, publica_firma)
    return None


def abrir_sobre(
    sobre: dict[str, object],
    nombre: str,
    privada_cifrado: rsa.RSAPrivateKey,
    publica_firma: bytes,
) -> str:
    """Verifica la firma y descifra el sobre para un participante."""
    decodificados = _verificar_sobre(sobre, publica_firma)

    if not isinstance(sobre, dict):
        raise ErrorBlueCrypt("El sobre debe ser un diccionario.")
    if not isinstance(nombre, str) or nombre not in (
        sobre["emisor"],
        sobre["receptor"],
    ):
        raise ErrorBlueCrypt("El usuario no participa en este mensaje.")

    privada_cifrado = _validar_privada_rsa(privada_cifrado, "cifrado")
    if nombre == sobre["emisor"]:
        clave_envuelta = decodificados["clave_emisor"]
    else:
        clave_envuelta = decodificados["clave_receptor"]

    try:
        clave_aes = privada_cifrado.decrypt(clave_envuelta, _padding_oaep())
    except (TypeError, ValueError) as exc:
        raise ErrorBlueCrypt("No se pudo abrir la clave del mensaje.") from exc
    if len(clave_aes) != _TAMANO_CLAVE_AES:
        raise ErrorBlueCrypt("No se pudo abrir la clave del mensaje.")

    aad = _json_canonico(_metadatos(sobre))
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
