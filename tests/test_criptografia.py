"""Pruebas de las operaciones criptográficas de BlueCrypt."""

from __future__ import annotations

import base64
import unittest

from bluecrypt.criptografia import (
    abrir_sobre,
    cargar_privada,
    crear_claves,
    crear_sobre,
    verificar_sobre,
    json_bytes,
    padding_firma,
)
from cryptography.hazmat.primitives import hashes

from bluecrypt.errores import ErrorBlueCrypt

CONTRASENA = "contrasena-de-prueba-123"
OTRA_CONTRASENA = "otra-contrasena-de-prueba-456"
TEXTO = "Hola, Bob. Mensaje de prueba con ñ y 😀."


def _b64(datos: bytes) -> str:
    return base64.b64encode(datos).decode("ascii")


def _b64_alterado(valor: str, indice: int = 0) -> str:
    datos = bytearray(base64.b64decode(valor, validate=True))
    datos[indice] ^= 1
    return _b64(bytes(datos))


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

    def _publica_firma(self, nombre: str) -> bytes:
        return self.claves[nombre]["publica_firma"]

    def test_emisor_y_receptor_abren_el_mismo_texto(self):
        sobre = self._crear_sobre()

        self.assertIsNone(verificar_sobre(sobre, self._publica_firma("alice")))
        self.assertEqual(self._abrir(sobre, "alice"), TEXTO)
        self.assertEqual(self._abrir(sobre, "bob"), TEXTO)

    def test_firma_alterada_invalida_el_sobre(self):
        sobre = self._crear_sobre()
        sobre["firma"] = _b64_alterado(sobre["firma"])

        with self.assertRaises(ErrorBlueCrypt):
            verificar_sobre(sobre, self._publica_firma("alice"))
        with self.assertRaises(ErrorBlueCrypt):
            self._abrir(sobre, "bob")

    def test_cifrado_o_tag_modificados_se_rechazan_aunque_la_firma_sea_valida(self):
        # Se vuelve a firmar para comprobar AES-GCM, no solo la firma exterior.
        for indice in (0, -1):
            with self.subTest(parte="cifrado" if indice == 0 else "tag"):
                sobre = self._crear_sobre()
                sobre["cifrado"] = _b64_alterado(sobre["cifrado"], indice)
                del sobre["firma"]
                firma = self.privadas["alice"]["firma"].sign(
                    json_bytes(sobre), padding_firma(), hashes.SHA256()
                )
                sobre["firma"] = _b64(firma)
                verificar_sobre(sobre, self._publica_firma("alice"))

                with self.assertRaisesRegex(ErrorBlueCrypt, "No se pudo descifrar"):
                    self._abrir(sobre, "bob")

    def test_clave_privada_equivocada_no_descifra(self):
        sobre = self._crear_sobre()
        with self.assertRaisesRegex(ErrorBlueCrypt, "No se pudo abrir la clave"):
            abrir_sobre(
                sobre, "bob", self.privadas["carol"]["cifrado"],
                self._publica_firma("alice"),
            )

    def test_contrasena_equivocada_no_desbloquea_la_privada(self):
        with self.assertRaises(ErrorBlueCrypt):
            cargar_privada(self.claves["alice"]["privada_cifrado"], OTRA_CONTRASENA)

    def test_cada_mensaje_usa_nonce_e_identificador_nuevos(self):
        primero, segundo = self._crear_sobre(), self._crear_sobre()
        for campo in ("id", "nonce", "cifrado"):
            self.assertNotEqual(primero[campo], segundo[campo])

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


if __name__ == "__main__":
    unittest.main()
