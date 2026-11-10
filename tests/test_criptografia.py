"""Pruebas de las operaciones criptográficas de BlueCrypt."""

from __future__ import annotations

import base64
import copy
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from bluecrypt.criptografia import (
    abrir_sobre,
    cargar_privada,
    crear_claves,
    crear_sobre,
    hash_contrasena,
    verifica_contrasena,
    verificar_sobre,
)
from bluecrypt.errores import ErrorBlueCrypt

CONTRASENA = "contrasena-de-prueba-123"
OTRA_CONTRASENA = "otra-contrasena-de-prueba-456"
TEXTO = "Hola, Bob. Mensaje de prueba con ñ y 😀."

CAMPOS_SOBRE = [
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
]


def _b64(datos: bytes) -> str:
    return base64.b64encode(datos).decode("ascii")


def _b64_alterado(valor: str, indice: int = 0) -> str:
    datos = bytearray(base64.b64decode(valor, validate=True))
    datos[indice] ^= 1
    return _b64(bytes(datos))


def _padding_oaep() -> padding.OAEP:
    return padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=None,
    )


def _padding_pss() -> padding.PSS:
    return padding.PSS(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        salt_length=padding.PSS.DIGEST_LENGTH,
    )


class PruebasContrasena(unittest.TestCase):
    def test_hash_contrasena_usa_bcrypt_coste_12_y_verifica(self):
        guardado = hash_contrasena(CONTRASENA)

        self.assertIsInstance(guardado, bytes)
        self.assertTrue(guardado.startswith(b"$2b$12$"))
        self.assertTrue(verifica_contrasena(CONTRASENA, guardado))
        self.assertFalse(verifica_contrasena(OTRA_CONTRASENA, guardado))

    def test_hash_contrasena_incluye_sal_aleatoria(self):
        primero = hash_contrasena(CONTRASENA)
        segundo = hash_contrasena(CONTRASENA)

        self.assertNotEqual(primero, segundo)
        self.assertTrue(verifica_contrasena(CONTRASENA, primero))
        self.assertTrue(verifica_contrasena(CONTRASENA, segundo))

    def test_hash_contrasena_no_recorta_ni_normaliza(self):
        base = "a" * 71
        primera = base + "b"
        segunda = base + "c"
        self.assertEqual(len(primera.encode("utf-8")), 72)

        hash_primera = hash_contrasena(primera)
        self.assertTrue(verifica_contrasena(primera, hash_primera))
        self.assertFalse(verifica_contrasena(segunda, hash_primera))

        con_espacios = "  " + CONTRASENA + "  "
        hash_espacios = hash_contrasena(con_espacios)
        self.assertTrue(verifica_contrasena(con_espacios, hash_espacios))
        self.assertFalse(verifica_contrasena(CONTRASENA, hash_espacios))

    def test_hash_contrasena_acepta_limites_de_longitud_utf8(self):
        doce_bytes = "á" * 6
        setenta_y_dos_bytes = "ñ" * 36
        self.assertEqual(len(doce_bytes.encode("utf-8")), 12)
        self.assertEqual(len(setenta_y_dos_bytes.encode("utf-8")), 72)

        hash_doce = hash_contrasena(doce_bytes)
        hash_setenta_y_dos = hash_contrasena(setenta_y_dos_bytes)

        self.assertTrue(verifica_contrasena(doce_bytes, hash_doce))
        self.assertTrue(
            verifica_contrasena(setenta_y_dos_bytes, hash_setenta_y_dos)
        )

    def test_hash_contrasena_rechaza_longitudes_invalidas(self):
        casos = ["", "a" * 11, "a" * 73, "á" * 5, "á" * 37, None, b"a" * 20]

        for contrasena in casos:
            with self.subTest(contrasena=repr(contrasena)):
                with self.assertRaises(ErrorBlueCrypt):
                    hash_contrasena(contrasena)

    def test_verifica_contrasena_rechaza_entradas_invalidas(self):
        guardado = hash_contrasena(CONTRASENA)

        self.assertFalse(verifica_contrasena("a" * 11, guardado))
        self.assertFalse(verifica_contrasena("a" * 73, guardado))
        self.assertFalse(verifica_contrasena(CONTRASENA, b"no-es-un-hash"))
        self.assertFalse(verifica_contrasena(CONTRASENA, None))
        self.assertFalse(verifica_contrasena(None, guardado))
        self.assertFalse(verifica_contrasena(123, guardado))


class PruebasClaves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claves = crear_claves(CONTRASENA)

    def test_crear_claves_devuelve_cuatro_pem_con_esquema_esperado(self):
        self.assertEqual(
            set(self.claves),
            {
                "privada_cifrado",
                "publica_cifrado",
                "privada_firma",
                "publica_firma",
            },
        )

        for nombre in ("privada_cifrado", "privada_firma"):
            pem = self.claves[nombre]
            self.assertIsInstance(pem, bytes)
            self.assertTrue(
                pem.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----")
            )
            self.assertNotIn(CONTRASENA.encode("utf-8"), pem)
            with self.assertRaises((TypeError, ValueError)):
                serialization.load_pem_private_key(pem, password=None)

        for nombre in ("publica_cifrado", "publica_firma"):
            pem = self.claves[nombre]
            self.assertIsInstance(pem, bytes)
            self.assertTrue(pem.startswith(b"-----BEGIN PUBLIC KEY-----"))
            self.assertNotIn(b"PRIVATE", pem)

    def test_crear_claves_separa_cifrado_y_firma(self):
        privada_cifrado = cargar_privada(
            self.claves["privada_cifrado"], CONTRASENA
        )
        privada_firma = cargar_privada(self.claves["privada_firma"], CONTRASENA)

        self.assertNotEqual(
            privada_cifrado.public_key().public_numbers().n,
            privada_firma.public_key().public_numbers().n,
        )
        self.assertNotEqual(
            self.claves["publica_cifrado"], self.claves["publica_firma"]
        )
        self.assertEqual(
            privada_cifrado.public_key().public_numbers().e, 65537
        )
        self.assertEqual(privada_firma.public_key().public_numbers().e, 65537)

        clave = b"k" * 32
        publica_cifrado = serialization.load_pem_public_key(
            self.claves["publica_cifrado"]
        )
        envuelta = publica_cifrado.encrypt(clave, _padding_oaep())
        self.assertEqual(privada_cifrado.decrypt(envuelta, _padding_oaep()), clave)

        firma = privada_firma.sign(b"datos", _padding_pss(), hashes.SHA256())
        publica_firma = serialization.load_pem_public_key(
            self.claves["publica_firma"]
        )
        publica_firma.verify(firma, b"datos", _padding_pss(), hashes.SHA256())
        with self.assertRaises(InvalidSignature):
            publica_cifrado.verify(
                firma, b"datos", _padding_pss(), hashes.SHA256()
            )

    def test_cargar_privada_desbloquea_con_la_contrasena_correcta(self):
        for nombre in ("privada_cifrado", "privada_firma"):
            clave = cargar_privada(self.claves[nombre], CONTRASENA)
            self.assertIsInstance(clave, rsa.RSAPrivateKey)
            self.assertEqual(clave.key_size, 2048)

    def test_cargar_privada_rechaza_contrasena_incorrecta(self):
        for nombre in ("privada_cifrado", "privada_firma"):
            with self.subTest(clave=nombre):
                with self.assertRaises(ErrorBlueCrypt):
                    cargar_privada(self.claves[nombre], OTRA_CONTRASENA)

    def test_cargar_privada_rechaza_pem_o_tipos_invalidos(self):
        casos_pem = [
            b"no es una clave",
            self.claves["publica_cifrado"],
            "",
            None,
        ]
        for pem in casos_pem:
            with self.subTest(pem=repr(pem)):
                with self.assertRaises(ErrorBlueCrypt):
                    cargar_privada(pem, CONTRASENA)

        for contrasena in (None, b"texto", 123):
            with self.subTest(contrasena=repr(contrasena)):
                with self.assertRaises(ErrorBlueCrypt):
                    cargar_privada(
                        self.claves["privada_cifrado"], contrasena
                    )

    def test_crear_claves_rechaza_contrasena_invalida(self):
        for contrasena in ("", "a" * 11, "a" * 73, None):
            with self.subTest(contrasena=repr(contrasena)):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_claves(contrasena)


class PruebasSobre(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claves = {
            "alice": crear_claves(CONTRASENA),
            "bob": crear_claves(CONTRASENA),
            "carol": crear_claves(OTRA_CONTRASENA),
        }
        cls.privadas = {
            nombre: {
                "cifrado": cargar_privada(
                    claves["privada_cifrado"],
                    CONTRASENA if nombre != "carol" else OTRA_CONTRASENA,
                ),
                "firma": cargar_privada(
                    claves["privada_firma"],
                    CONTRASENA if nombre != "carol" else OTRA_CONTRASENA,
                ),
            }
            for nombre, claves in cls.claves.items()
        }

    def _crear_sobre(
        self,
        emisor: str = "alice",
        receptor: str = "bob",
        texto: str = TEXTO,
    ) -> dict[str, object]:
        return crear_sobre(
            emisor,
            receptor,
            texto,
            self.privadas[emisor]["firma"],
            self.claves[emisor]["publica_cifrado"],
            self.claves[receptor]["publica_cifrado"],
        )

    def _abrir(self, sobre: dict[str, object], nombre: str) -> str:
        emisor = sobre["emisor"]
        assert isinstance(emisor, str)
        return abrir_sobre(
            sobre,
            nombre,
            self.privadas[nombre]["cifrado"],
            self.claves[emisor]["publica_firma"],
        )

    def _firmar_sobre(self, sobre: dict[str, object], nombre: str) -> None:
        sin_firma = {
            campo: valor for campo, valor in sobre.items() if campo != "firma"
        }
        datos = json.dumps(
            sin_firma,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        firma = self.privadas[nombre]["firma"].sign(
            datos, _padding_pss(), hashes.SHA256()
        )
        sobre["firma"] = _b64(firma)

    def _desenvolver(self, envuelta: str, nombre: str) -> bytes:
        return self.privadas[nombre]["cifrado"].decrypt(
            base64.b64decode(envuelta, validate=True),
            _padding_oaep(),
        )

    def _publica_firma(self, nombre: str) -> bytes:
        return self.claves[nombre]["publica_firma"]

    def test_crear_sobre_produce_el_esquema_exacto(self):
        sobre = self._crear_sobre()

        self.assertEqual(list(sobre), CAMPOS_SOBRE)
        self.assertIs(type(sobre["version"]), int)
        self.assertEqual(sobre["version"], 1)
        self.assertEqual(sobre["emisor"], "alice")
        self.assertEqual(sobre["receptor"], "bob")
        self.assertRegex(sobre["id"], r"^[0-9a-f]{32}$")
        self.assertEqual(UUID(hex=sobre["id"]).version, 4)

        fecha = datetime.fromisoformat(sobre["fecha"])
        self.assertIsNotNone(fecha.tzinfo)
        self.assertEqual(fecha.utcoffset(), timedelta(0))

        decodificados = {
            campo: base64.b64decode(sobre[campo], validate=True)
            for campo in (
                "nonce",
                "cifrado",
                "clave_emisor",
                "clave_receptor",
                "firma",
            )
        }
        self.assertEqual(len(decodificados["nonce"]), 12)
        self.assertEqual(
            len(decodificados["cifrado"]), len(TEXTO.encode("utf-8")) + 16
        )
        self.assertEqual(len(decodificados["clave_emisor"]), 256)
        self.assertEqual(len(decodificados["clave_receptor"]), 256)
        self.assertEqual(len(decodificados["firma"]), 256)
        self.assertNotIn(TEXTO, json.dumps(sobre, ensure_ascii=False))

    def test_cada_sobre_usa_clave_aes_nonce_y_firma_nuevos(self):
        primero = self._crear_sobre()
        segundo = self._crear_sobre()

        for campo in (
            "id",
            "nonce",
            "cifrado",
            "clave_emisor",
            "clave_receptor",
            "firma",
        ):
            with self.subTest(campo=campo):
                self.assertNotEqual(primero[campo], segundo[campo])

        clave_primera_emisor = self._desenvolver(
            primero["clave_emisor"], "alice"
        )
        clave_primera_receptor = self._desenvolver(
            primero["clave_receptor"], "bob"
        )
        clave_segunda = self._desenvolver(segundo["clave_emisor"], "alice")

        self.assertEqual(len(clave_primera_emisor), 32)
        self.assertEqual(clave_primera_emisor, clave_primera_receptor)
        self.assertNotEqual(clave_primera_emisor, clave_segunda)

    def test_emisor_y_receptor_abren_el_mismo_texto(self):
        sobre = self._crear_sobre()

        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        self.assertEqual(self._abrir(sobre, "alice"), TEXTO)
        self.assertEqual(self._abrir(sobre, "bob"), TEXTO)

    def test_sobre_sobrevive_la_serializacion_json(self):
        sobre = self._crear_sobre()
        guardado = json.dumps(sobre, ensure_ascii=False)
        recuperado = json.loads(guardado)

        self.assertEqual(recuperado, sobre)
        self.assertIsNone(
            verificar_sobre(recuperado, self._publica_firma("alice"))
        )
        self.assertEqual(self._abrir(recuperado, "bob"), TEXTO)

    def test_crear_y_abrir_conserva_espacios_y_unicode(self):
        texto = "  saludo\ncon ñ, acentos y 😀\t"

        sobre = self._crear_sobre(texto=texto)

        self.assertEqual(self._abrir(sobre, "alice"), texto)
        self.assertEqual(self._abrir(sobre, "bob"), texto)

    def test_autoenvio_es_valido(self):
        sobre = self._crear_sobre("alice", "alice", "Nota personal.")

        self.assertNotEqual(sobre["clave_emisor"], sobre["clave_receptor"])
        self.assertEqual(self._abrir(sobre, "alice"), "Nota personal.")

    def test_orden_de_campos_no_afecta_la_verificacion(self):
        sobre = self._crear_sobre()
        reordenado = {campo: sobre[campo] for campo in reversed(CAMPOS_SOBRE)}

        self.assertIsNone(verificar_sobre(reordenado, self._publica_firma("alice")))
        self.assertEqual(self._abrir(reordenado, "bob"), TEXTO)

    def test_texto_de_un_caracter_produce_cifrado_de_17_bytes(self):
        sobre = self._crear_sobre(texto="x")

        self.assertEqual(
            len(base64.b64decode(sobre["cifrado"], validate=True)), 17
        )
        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        self.assertEqual(self._abrir(sobre, "bob"), "x")

    def test_texto_de_10000_caracteres_y_40000_bytes_se_acepta(self):
        texto = "😀" * 10000
        self.assertEqual(len(texto), 10000)
        self.assertEqual(len(texto.encode("utf-8")), 40000)

        sobre = self._crear_sobre(texto=texto)

        self.assertEqual(
            len(base64.b64decode(sobre["cifrado"], validate=True)), 40016
        )
        self.assertEqual(self._abrir(sobre, "bob"), texto)

    def test_crear_sobre_rechaza_texto_invalido(self):
        casos = ["", " ", "\n\t", "a" * 10001, "😀" * 10001, 42, None]

        for texto in casos:
            with self.subTest(texto=repr(texto)[:80]):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_sobre(
                        "alice",
                        "bob",
                        texto,
                        self.privadas["alice"]["firma"],
                        self.claves["alice"]["publica_cifrado"],
                        self.claves["bob"]["publica_cifrado"],
                    )

    def test_crear_sobre_rechaza_nombres_invalidos(self):
        invalidos = [
            "Alice",
            "ab",
            "a" * 31,
            "ana-1",
            "ana 1",
            "añejo",
            "",
            None,
            123,
        ]

        for nombre in invalidos:
            with self.subTest(rol="emisor", nombre=repr(nombre)):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_sobre(
                        nombre,
                        "bob",
                        TEXTO,
                        self.privadas["alice"]["firma"],
                        self.claves["alice"]["publica_cifrado"],
                        self.claves["bob"]["publica_cifrado"],
                    )
            with self.subTest(rol="receptor", nombre=repr(nombre)):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_sobre(
                        "alice",
                        nombre,
                        TEXTO,
                        self.privadas["alice"]["firma"],
                        self.claves["alice"]["publica_cifrado"],
                        self.claves["bob"]["publica_cifrado"],
                    )

    def test_crear_sobre_rechaza_claves_publicas_invalidas(self):
        publicas_invalidas = [
            b"no es pem",
            self.claves["alice"]["privada_cifrado"],
            b"",
            None,
        ]

        for publica in publicas_invalidas:
            with self.subTest(campo="emisor", valor=repr(publica)[:60]):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_sobre(
                        "alice",
                        "bob",
                        TEXTO,
                        self.privadas["alice"]["firma"],
                        publica,
                        self.claves["bob"]["publica_cifrado"],
                    )
            with self.subTest(campo="receptor", valor=repr(publica)[:60]):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_sobre(
                        "alice",
                        "bob",
                        TEXTO,
                        self.privadas["alice"]["firma"],
                        self.claves["alice"]["publica_cifrado"],
                        publica,
                    )

    def test_crear_sobre_rechaza_privada_de_firma_invalida(self):
        casos = [
            None,
            b"no es una clave",
            self.claves["alice"]["publica_firma"],
            object(),
        ]

        for privada in casos:
            with self.subTest(valor=repr(privada)[:60]):
                with self.assertRaises(ErrorBlueCrypt):
                    crear_sobre(
                        "alice",
                        "bob",
                        TEXTO,
                        privada,
                        self.claves["alice"]["publica_cifrado"],
                        self.claves["bob"]["publica_cifrado"],
                    )

    def test_firma_alterada_invalida_el_sobre(self):
        sobre = self._crear_sobre()
        sobre["firma"] = _b64_alterado(sobre["firma"])

        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(sobre, self._publica_firma("alice"))
        with self.assertRaises(ErrorBlueCrypt):
            self._abrir(sobre, "bob")

    def test_firma_de_otra_persona_no_se_acepta(self):
        sobre = self._crear_sobre()
        self._firmar_sobre(sobre, "bob")

        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(sobre, self._publica_firma("alice"))

    def test_firma_no_se_puede_reutilizar_en_otro_sobre(self):
        primero = self._crear_sobre()
        segundo = self._crear_sobre()
        segundo["firma"] = primero["firma"]

        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(segundo, self._publica_firma("alice"))

    def test_verificar_rechaza_cualquier_campo_manipulado(self):
        sobre = self._crear_sobre()
        mutaciones = {
            "version": 2,
            "id": "0" * 32,
            "fecha": "2020-01-01T00:00:00+00:00",
            "emisor": "carol",
            "receptor": "carol",
            "nonce": _b64(b"n" * 12),
            "cifrado": _b64(b"c" * 64),
            "clave_emisor": _b64(b"e" * 256),
            "clave_receptor": _b64(b"r" * 256),
            "firma": _b64(b"f" * 256),
        }

        for campo, valor in mutaciones.items():
            copia = copy.deepcopy(sobre)
            copia[campo] = valor
            with self.subTest(campo=campo):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(copia, self._publica_firma("alice"))

    def test_sobre_con_campos_faltantes_o_extra_se_rechaza(self):
        sobre = self._crear_sobre()

        for campo in CAMPOS_SOBRE:
            copia = dict(sobre)
            del copia[campo]
            with self.subTest(falta=campo):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(copia, self._publica_firma("alice"))

        con_extra = dict(sobre)
        con_extra["extra"] = "x"
        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(con_extra, self._publica_firma("alice"))

        for no_dict in (None, [], "sobre", 1):
            with self.subTest(valor=repr(no_dict)):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(no_dict, self._publica_firma("alice"))

    def test_version_debe_ser_el_entero_uno(self):
        sobre = self._crear_sobre()

        for version in (True, False, 1.0, "1", 0, 2, None):
            copia = dict(sobre)
            copia["version"] = version
            with self.subTest(version=repr(version)):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(copia, self._publica_firma("alice"))

    def test_identificador_invalido_se_rechaza(self):
        sobre = self._crear_sobre()
        invalidos = [
            "A" * 32,
            "a" * 31,
            "a" * 33,
            "g" * 32,
            "123e4567-e89b-42d3-a456-426614174000",
            "",
            None,
            123,
        ]

        for identificador in invalidos:
            copia = dict(sobre)
            copia["id"] = identificador
            with self.subTest(identificador=repr(identificador)):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(copia, self._publica_firma("alice"))

    def test_nombres_invalidos_en_el_sobre_se_rechazan(self):
        sobre = self._crear_sobre()
        invalidos = ["Alice", "ab", "a" * 31, "ana-1", "ana 1", "", None, 123]

        for campo in ("emisor", "receptor"):
            for nombre in invalidos:
                copia = dict(sobre)
                copia[campo] = nombre
                with self.subTest(campo=campo, nombre=repr(nombre)):
                    with self.assertRaises(ErrorBlueCrypt):
                        verificar_sobre(
                            copia, self._publica_firma("alice")
                        )

    def test_fechas_invalidas_se_rechazan(self):
        sobre = self._crear_sobre()
        invalidas = [
            "2026-01-01T00:00:00",
            "2026-01-01T00:00:00+01:00",
            "2026-13-01T00:00:00+00:00",
            "2026-01-01 00:00:00+00:00",
            "2026-01-01T00:00:00z",
            "2026-01-01T00:00:00+0000",
            "ayer",
            None,
        ]

        for fecha in invalidas:
            copia = dict(sobre)
            copia["fecha"] = fecha
            with self.subTest(fecha=repr(fecha)):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(copia, self._publica_firma("alice"))

    def test_base64_invalido_se_rechaza(self):
        sobre = self._crear_sobre()
        invalidos = ["!!!", "", "AAAA", "A" * 1000, None, 123]

        for campo in (
            "nonce",
            "cifrado",
            "clave_emisor",
            "clave_receptor",
            "firma",
        ):
            for valor in invalidos:
                copia = dict(sobre)
                copia[campo] = valor
                with self.subTest(campo=campo, valor=repr(valor)[:20]):
                    with self.assertRaises(ErrorBlueCrypt):
                        verificar_sobre(
                            copia, self._publica_firma("alice")
                        )

    def test_base64_no_canonico_se_rechaza(self):
        sobre = self._crear_sobre()
        valor = sobre["clave_emisor"]
        assert isinstance(valor, str)
        datos = base64.b64decode(valor, validate=True)
        canonico = _b64(datos)
        self.assertTrue(canonico.endswith("=="))

        indice = len(canonico) - 3
        alfabeto = (
            "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            "abcdefghijklmnopqrstuvwxyz"
            "0123456789+/"
        )
        posicion = alfabeto.index(canonico[indice])
        alternativo = alfabeto[posicion | 1]
        no_canonico = (
            canonico[:indice] + alternativo + canonico[indice + 1 :]
        )

        self.assertNotEqual(no_canonico, canonico)
        self.assertEqual(
            base64.b64decode(no_canonico, validate=True), datos
        )

        sobre["clave_emisor"] = no_canonico
        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(sobre, self._publica_firma("alice"))

    def test_longitudes_de_campos_fuera_de_rango_se_rechazan(self):
        sobre = self._crear_sobre()
        cambios = {
            "nonce": _b64(b"n" * 11),
            "cifrado": _b64(b"c" * 16),
            "clave_emisor": _b64(b"k" * 255),
            "clave_receptor": _b64(b"k" * 257),
            "firma": _b64(b"f" * 255),
        }

        for campo, valor in cambios.items():
            copia = dict(sobre)
            copia[campo] = valor
            with self.subTest(campo=campo):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(copia, self._publica_firma("alice"))

        cifrado_demasiado_grande = dict(sobre)
        cifrado_demasiado_grande["cifrado"] = _b64(b"c" * 40017)
        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(
                cifrado_demasiado_grande, self._publica_firma("alice")
            )

    def test_sobre_firmado_rechaza_texto_demasiado_largo_o_vacio_al_abrir(self):
        for texto in ("x" * 10001, " " * 20):
            with self.subTest(longitud=len(texto)):
                sobre = self._crear_sobre()
                clave = self._desenvolver(sobre["clave_emisor"], "alice")
                metadatos = {campo: sobre[campo] for campo in CAMPOS_SOBRE[:5]}
                aad = json.dumps(
                    metadatos, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                ).encode("utf-8")
                # Simula un emisor que construye un sobre fuera del menú.
                sobre["nonce"] = _b64(os.urandom(12))
                sobre["cifrado"] = _b64(AESGCM(clave).encrypt(
                    base64.b64decode(sobre["nonce"]), texto.encode("utf-8"), aad
                ))
                self._firmar_sobre(sobre, "alice")
                verificar_sobre(sobre, self._publica_firma("alice"))
                with self.assertRaises(ErrorBlueCrypt):
                    self._abrir(sobre, "bob")

    def test_tag_alterado_con_firma_valida_falla_al_abrir(self):
        sobre = self._crear_sobre()
        sobre["cifrado"] = _b64_alterado(sobre["cifrado"], -1)
        self._firmar_sobre(sobre, "alice")

        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        for nombre in ("alice", "bob"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ErrorBlueCrypt):
                    self._abrir(sobre, nombre)

    def test_nonce_alterado_con_firma_valida_falla_al_abrir(self):
        sobre = self._crear_sobre()
        sobre["nonce"] = _b64_alterado(sobre["nonce"])
        self._firmar_sobre(sobre, "alice")

        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        with self.assertRaises(ErrorBlueCrypt):
            self._abrir(sobre, "bob")

    def test_metadatos_alterados_con_firma_valida_fallan_por_aad(self):
        sobre = self._crear_sobre()
        sobre["fecha"] = "2020-01-01T00:00:00.000000+00:00"
        self._firmar_sobre(sobre, "alice")

        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        with self.assertRaises(ErrorBlueCrypt):
            self._abrir(sobre, "bob")

    def test_claves_envueltas_intercambiadas_no_permiten_abrir(self):
        sobre = self._crear_sobre()
        sobre["clave_emisor"], sobre["clave_receptor"] = (
            sobre["clave_receptor"],
            sobre["clave_emisor"],
        )
        self._firmar_sobre(sobre, "alice")

        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        for nombre in ("alice", "bob"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ErrorBlueCrypt):
                    self._abrir(sobre, nombre)

    def test_tercero_no_puede_abrir_el_sobre(self):
        sobre = self._crear_sobre()

        with self.assertRaises(ErrorBlueCrypt) as contexto:
            abrir_sobre(
                sobre,
                "carol",
                self.privadas["carol"]["cifrado"],
                self._publica_firma("alice"),
            )
        self.assertNotIn(TEXTO, str(contexto.exception))

    def test_nombre_de_participante_se_compara_exactamente(self):
        sobre = self._crear_sobre()

        for nombre in ("Alice", "bob ", " bob", "bob\n", "", None):
            with self.subTest(nombre=repr(nombre)):
                with self.assertRaises(ErrorBlueCrypt):
                    abrir_sobre(
                        sobre,
                        nombre,
                        self.privadas["bob"]["cifrado"],
                        self._publica_firma("alice"),
                    )

    def test_clave_privada_ajena_no_abre_el_sobre(self):
        sobre = self._crear_sobre()

        with self.assertRaises(ErrorBlueCrypt):
            abrir_sobre(
                sobre,
                "bob",
                self.privadas["alice"]["cifrado"],
                self._publica_firma("alice"),
            )
        with self.assertRaises(ErrorBlueCrypt):
            abrir_sobre(
                sobre,
                "alice",
                self.privadas["bob"]["cifrado"],
                self._publica_firma("alice"),
            )

    def test_abrir_rechaza_clave_privada_invalida(self):
        sobre = self._crear_sobre()
        casos = [None, b"no es clave", self.claves["bob"]["publica_cifrado"]]

        for privada in casos:
            with self.subTest(valor=repr(privada)[:60]):
                with self.assertRaises(ErrorBlueCrypt):
                    abrir_sobre(
                        sobre,
                        "bob",
                        privada,
                        self._publica_firma("alice"),
                    )

    def test_verificar_rechaza_clave_publica_de_firma_invalida(self):
        sobre = self._crear_sobre()
        casos = [
            b"no es pem",
            self._publica_firma("bob"),
            self.claves["alice"]["publica_cifrado"],
            None,
        ]

        for publica in casos:
            with self.subTest(valor=repr(publica)[:60]):
                with self.assertRaises(ErrorBlueCrypt):
                    verificar_sobre(sobre, publica)
                with self.assertRaises(ErrorBlueCrypt):
                    abrir_sobre(
                        sobre,
                        "bob",
                        self.privadas["bob"]["cifrado"],
                        publica,
                    )


if __name__ == "__main__":
    unittest.main()
