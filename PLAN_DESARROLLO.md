# Plan de desarrollo de BlueCrypt

## Versión original

Aplicación académica en Python para terminal en Linux y macOS, con usuarios y
mensajes del mismo ordenador. Incluye bcrypt, cifrado híbrido AES-GCM/RSA-OAEP,
firmas RSA-PSS, SQLite y 81 pruebas originales. Se conserva con `--local`.

## Ampliación por Wi-Fi

Objetivo: descubrir otras instancias de BlueCrypt en la red local y mantener una
conversación privada cifrada a la vez entre dos Mac, con aceptación mutua. Sin
canal general, servidor central ni Bluetooth. Todo el código de aplicación y
criptografía sigue escrito en Python.

Fases implementadas en commits separados:

1. Identidades, contactos verificados e historial de red independiente por Mac.
2. Transporte TCP autenticado, aceptación y rechazo de repeticiones por sesión.
3. Descubrimiento automático mediante Bonjour/mDNS.
4. Coordinación de una conversación, persistencia y confirmación de recepción.
5. Comandos de terminal y prueba con dos procesos reales.
6. Pruebas adicionales y guía de instalación, uso y límites.
7. Eventos con ciphertext real para el efecto visual, sin cambiar la verificación.
8. Interfaz Python/Qt con estética de consola verde, botones y mensajes animados.
9. Instalación gráfica opcional, lanzador de Finder y pruebas de dos ventanas.
10. Limpieza al desconectar y recuperación automática del historial del contacto.
11. Aplicación macOS independiente con Python incluido y ZIP para compartir.

Véase [CAMBIOS_WIFI.md](CAMBIOS_WIFI.md) para una explicación en lenguaje natural
y [README.md](README.md) para instalar y conversar.

## Validación y trabajo pendiente

La suite completa pasa: 112 pruebas en macOS con Python 3.12.14, ocho de ellas
gráficas (opcionales si no se instala Qt). Se han probado
TCP bidireccional, rechazo de solicitudes y cambios de clave, reconexión,
paquetes manipulados y dos programas completos con bases separadas. Además
se comprueba que el chat se vacía al desconectar, recupera solo el historial del
contacto al volver a conectar y no duplica mensajes recibidos durante la carga.
Se verificó Bonjour real en loopback, conexión desde la lista y retirada del
anuncio al cerrar y el recorrido gráfico con dos ventanas. Estos resultados no
sustituyen la prueba entre dos Mac físicos.

La receta de empaquetado genera `dist/BlueCrypt.app` y su ZIP para Apple Silicon
y macOS 14.4 o posterior. Los binarios se revisan para comprobar la versión
mínima real; no se incluyen cuentas. La app guarda sus datos fuera del paquete,
en `~/Library/Application Support/BlueCrypt`. Tiene firma local, sin notarización.

Pendiente del grupo:

- Probar ambos Mac en la misma Wi-Fi y revisar permisos de macOS/router.
- Capturar el recorrido y los fallos de verificación para la defensa.
- Redactar la memoria con decisiones, parámetros, dependencias y limitaciones.
- No adjuntar bases, contraseñas ni claves privadas en la entrega.
