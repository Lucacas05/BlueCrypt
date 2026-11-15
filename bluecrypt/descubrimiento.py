"""Anuncia BlueCrypt mediante mDNS/Bonjour y busca otras sesiones abiertas.

Estos anuncios son públicos y no autenticados: una fila es un candidato,
nunca una identidad verificada. No se examinan puertos ni equipos ajenos.
"""

import ipaddress
import socket
import threading
import uuid

import ifaddr
from zeroconf import IPVersion, ServiceBrowser, ServiceInfo, Zeroconf

from .contactos import huella
from .errores import ErrorBlueCrypt


TIPO = "_bluecrypt._tcp.local."


def direcciones_locales(interfaz=None):
    if interfaz:
        try:
            return [str(ipaddress.IPv4Address(interfaz))]
        except ipaddress.AddressValueError as exc:
            raise ErrorBlueCrypt("La interfaz debe ser una dirección IPv4 de este equipo.") from exc
    direcciones = sorted({
        ip.ip for adaptador in ifaddr.get_adapters() for ip in adaptador.ips
        if isinstance(ip.ip, str) and not ipaddress.ip_address(ip.ip).is_loopback
    })
    if not direcciones:
        raise ErrorBlueCrypt("No hay una interfaz IPv4 activa. Conecta el equipo a la Wi-Fi.")
    return direcciones


class Descubrimiento:
    def __init__(self, identidad, puerto, interfaz=None):
        self._huella = huella(identidad)
        self._usuarios = {}
        self._bloqueo = threading.Lock()
        self._cerrado = False
        direcciones = direcciones_locales(interfaz)
        self.direcciones = direcciones
        self.info = ServiceInfo(
            TIPO, f"{uuid.uuid4().hex}.{TIPO}",
            addresses=[socket.inet_aton(ip) for ip in direcciones], port=puerto,
            properties={"version": "1", "nombre": identidad["nombre"],
                        "huella": self._huella.replace(" ", "")},
            server=f"bluecrypt-{uuid.uuid4().hex}.local.",
        )
        self.zc = Zeroconf(interfaces=direcciones, ip_version=IPVersion.V4Only)
        try:
            self.zc.register_service(self.info)
            self.browser = ServiceBrowser(self.zc, TIPO, listener=self)
        except BaseException:
            self.zc.close()
            raise

    def add_service(self, zc, tipo, nombre):
        self.update_service(zc, tipo, nombre)

    def update_service(self, zc, tipo, nombre):
        if self._cerrado:
            return
        info = zc.get_service_info(tipo, nombre, timeout=1000)
        if info is None:
            return
        candidato = self._candidato(info)
        if candidato is None:
            return
        with self._bloqueo:
            if len(self._usuarios) < 256 or nombre in self._usuarios:
                self._usuarios[nombre] = candidato

    def _candidato(self, info):
        try:
            if info.properties.get(b"version") != b"1":
                return None
            nombre = info.properties[b"nombre"].decode("ascii")
            valor = info.properties[b"huella"].decode("ascii")
            from .criptografia import _validar_nombre
            _validar_nombre(nombre, "usuario anunciado")
            if len(valor) != 64 or any(c not in "0123456789abcdef" for c in valor):
                return None
            if valor == self._huella.replace(" ", ""):
                return None
            direcciones = [ip for ip in info.parsed_addresses(IPVersion.V4Only)
                           if not ipaddress.ip_address(ip).is_unspecified
                           and not ipaddress.ip_address(ip).is_multicast]
            if not direcciones or not 1 <= info.port <= 65535:
                return None
            return {"nombre": nombre, "huella": " ".join(valor[i:i + 4] for i in range(0, 64, 4)),
                    "direcciones": direcciones, "puerto": info.port}
        except (KeyError, ValueError, TypeError, UnicodeError, AttributeError):
            return None

    def remove_service(self, zc, tipo, nombre):
        with self._bloqueo:
            self._usuarios.pop(nombre, None)

    def usuarios(self):
        with self._bloqueo:
            return sorted((dict(usuario) for usuario in self._usuarios.values()),
                          key=lambda u: (u["nombre"], u["huella"], u["puerto"]))

    def cerrar(self):
        if self._cerrado:
            return
        self._cerrado = True
        self.browser.cancel()
        try:
            self.zc.unregister_service(self.info)
        finally:
            self.zc.close()
