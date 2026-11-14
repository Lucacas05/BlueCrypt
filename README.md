# BlueCrypt

Chat privado cifrado entre dos Mac en la misma red local, escrito en Python y
con interfaz de terminal. Cada equipo conserva su cuenta, sus claves privadas y
su historial. Bonjour descubre otras instancias abiertas; ambos usuarios deben
aceptar la conversación antes de enviar mensajes. Solo hay una conversación
pendiente o activa por instancia. No hay canal general ni servidor central.

El modo original, con todos los usuarios en un solo ordenador, sigue disponible
con `--local`. Las bases existentes se conservan: no se borran ni se migran los
mensajes antiguos al historial de red.

## Instalar en cada Mac

Necesitáis Python 3.12 o posterior y una copia de la misma versión del proyecto.
Desde la carpeta BlueCrypt, cada uno ejecuta:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m bluecrypt
```

Si `python3` es anterior a 3.12, utilizad una instalación compatible, por ejemplo
`python3.12`, para crear el entorno. No modifiquéis el Python del sistema.
Las dependencias están fijadas en `requirements.txt`; no hace falta instalar uv.

La aplicación crea `datos/bluecrypt.db` con SQLite. Las carpetas nuevas tienen
permisos `700` y el archivo `600` en macOS/Linux. Los datos y el entorno virtual
están excluidos de Git. **No compartáis la base ni copiéis claves privadas entre
los dos Mac.** Cada participante debe crear su propia cuenta, con un nombre
**diferente** al del otro. Se admiten nombres ASCII de 3 a 30 letras, números y
`_`, y contraseñas de entre 12 y 72 bytes UTF-8.

Para volver a abrir la app:

```bash
source .venv/bin/activate
python -m bluecrypt
```

## Primera conversación entre los dos Mac

1. Conectad ambos Mac a la misma red Wi-Fi. La red debe permitir comunicación
   entre clientes; algunas redes de universidad o invitados la bloquean.
2. En cada Mac, abrid BlueCrypt, elegid **Registrarse** y cread vuestra cuenta.
   La contraseña no se muestra mientras se escribe. Después, iniciad sesión.
3. La app empieza a anunciarse y a escuchar conexiones **al iniciar sesión**.
   Al cerrar sesión o salir deja de anunciarse. Mostrará su puerto TCP, las IP
   anunciadas y la huella de vuestra identidad pública.
4. Esperad unos segundos y escribid `/usuarios`. La lista contiene otras
   sesiones de BlueCrypt anunciadas en la red, no todos los equipos ni personas
   físicamente cercanas. La presencia anunciada todavía no prueba su identidad.
5. Solo uno inicia la conexión, por ejemplo `/conectar 1`. El otro recibe la
   solicitud automáticamente. Si ambos intentan conectar a la vez, cancelad
   con `/desconectar`, esperad a que termine y que solo uno vuelva a iniciar.
6. En el primer contacto, comparad la **huella completa** mostrada para el
   contacto con la que aparece al ejecutar `/huella` en su Mac. Hacedlo en
   persona o por otro canal fiable. Cada uno comprueba la huella del otro.
7. Solo si coinciden, **ambos** escriben `/aceptar VERIFICADA`. La solicitud
   caduca a los dos minutos. Con contactos ya guardados basta `/aceptar`,
   pero siempre se requiere aceptación por ambos participantes.
8. Cuando aparezca **Ya puedes escribir**, introducid texto y pulsad Enter.
   El receptor solo lo ve después de verificar firma e integridad. El emisor
   recibe una confirmación firmada cuando el otro Mac lo verifica y lo guarda.
9. Usad `/desconectar` para terminar y poder elegir otro usuario. `/historial`
   permite consultar los mensajes de red de vuestra cuenta. `/salir` cierra la
   sesión; después podéis salir del programa desde el menú inicial.

Una clave cambiada para un nombre ya verificado bloquea la conexión: no se
reemplaza automáticamente. En esta versión no hay interfaz para restablecer la
confianza; conservad el perfil y verificad fuera de la app cualquier cambio.
Para demostraciones con identidades nuevas, utilizad nombres y carpetas de
prueba diferentes, sin borrar vuestros datos habituales.

## Comandos del chat

| Comando | Función |
| --- | --- |
| `/usuarios` | Actualiza la lista de anuncios descubiertos. |
| `/conectar 1` | Solicita conversación al número de la última lista. |
| `/ip 192.168.1.20 43123` | Conecta directamente a la IP y puerto del otro Mac. |
| `/aceptar VERIFICADA` | Acepta un contacto nuevo después de comparar huellas. |
| `/aceptar` | Acepta un contacto ya verificado. |
| `/rechazar` | Rechaza la solicitud pendiente. |
| `/huella` | Muestra la huella de tu nombre y tus dos claves públicas. |
| `/historial` | Verifica y descifra el historial local de red. |
| `/desconectar` | Termina la solicitud o conversación actual. |
| `/ayuda` | Muestra los comandos. |
| `/salir` | Cierra sesión y deja de anunciar la app. |

El texto sin `/` se envía al contacto conectado. Para la primera versión, los
mensajes que comienzan por `/` se reservan a comandos. El historial de envíos
contiene una copia local: **no acredita que el destinatario la recibiera**. La
confirmación de recepción se muestra durante la conversación, no se conserva
como estado persistente. No hay cola ni entrega cuando el otro usuario está
desconectado. Los mensajes admiten hasta 10.000 caracteres y 40.000 bytes UTF-8.

## Si no aparece el otro Mac

- Confirmad que los dos habéis iniciado sesión y tenéis la app abierta.
- Esperad unos segundos y repetid `/usuarios`. Un equipo que se apaga de golpe
  puede seguir apareciendo hasta que caduque su anuncio; la lista no garantiza
  que siga disponible ni que no tenga otra conversación.
- Revisad los permisos de red local y de conexiones entrantes de macOS para
  la aplicación que ejecuta Python. Autorizad BlueCrypt/Python cuando macOS lo
  solicite; no es necesario desactivar el cortafuegos completo.
- Si hay VPN, Ethernet u otras interfaces, elegid la IPv4 de vuestra Wi-Fi:

```bash
python -m bluecrypt --interfaz 192.168.1.20 --puerto 43123
```

La IP es un ejemplo: sustituidla por la de vuestro Mac, visible en los ajustes
de red. El otro participante utiliza **su propia IP**, no la misma.
El puerto predeterminado es `0`: el sistema escoge uno libre y la app lo anuncia.
Podéis fijarlo para facilitar una conexión manual.

Si Bonjour está bloqueado pero TCP funciona, utilizad `/ip IP_DEL_OTRO PUERTO`.
También se puede iniciar solo en modo manual:

```bash
python -m bluecrypt --sin-descubrimiento --puerto 43123
```

Si tampoco funciona la IP directa, probad otra red que permita comunicación
entre equipos. No abráis puertos del router hacia Internet. Esta versión usa
IPv4 y está pensada para redes locales; Bonjour usa UDP 5353 y el chat el puerto
TCP que muestra la aplicación. Por defecto escucha en las interfaces IPv4; con
`--interfaz` podéis limitarla a la dirección elegida. No hay soporte Bluetooth.

## Probar dos instancias en un solo Mac

Abrid dos terminales en el proyecto con el entorno activado. Cada instancia debe
usar una carpeta y una cuenta distintas. Para probar también Bonjour en loopback:

```bash
# Terminal A: registrar ana
python -m bluecrypt --datos datos/prueba-ana --interfaz 127.0.0.1 --puerto 43123
```

```bash
# Terminal B: registrar luis
python -m bluecrypt --datos datos/prueba-luis --interfaz 127.0.0.1 --puerto 43124
```

Después del login, usad `/usuarios` y `/conectar`, o desde A:
`/ip 127.0.0.1 43124`. Comparad huellas y aceptad en ambas terminales.
**127.0.0.1 solo sirve para probar en el mismo Mac**, no entre los dos equipos.

## Qué protege el cifrado

- bcrypt con coste 12 y sal aleatoria verifica la contraseña local.
- Cada usuario tiene dos pares RSA-2048 independientes: cifrado y firma.
  Las privadas se guardan en PKCS8 cifrado con la contraseña y se desbloquean
  únicamente en su Mac durante la sesión.
- Cada mensaje recibe una clave AES-256 nueva y nonce aleatorio de 96 bits.
  AES-GCM cifra el contenido y autentica los metadatos mediante AAD; su etiqueta
  es de 128 bits. RSA-OAEP con SHA-256 envuelve la clave AES para ambos usuarios.
- RSA-PSS con SHA-256 firma el sobre completo. Una firma o etiqueta inválida
  provoca rechazo; el mensaje no se muestra ni se guarda como recibido válido.
- Antes del chat, ambos firman una transcripción con identidades, roles y retos
  aleatorios nuevos. La aceptación también se firma. Los paquetes posteriores
  incluyen identificador de sesión y secuencia firmados: se rechazan paquetes
  repetidos, fuera de orden o procedentes de otra conexión.
- El historial conserva los sobres cifrados y rechaza identificadores duplicados.
  Leer varias veces un mensaje del historial está permitido.

El texto se cifra y descifra en los extremos: no hay un servidor que reciba
contraseñas o claves privadas. La comparación independiente de huellas y la
confianza guardada son necesarias para vincular las claves a una persona.
La prueba criptográfica de posesión de clave no identifica a una persona por
sí sola. Un anuncio de Bonjour puede falsificarse.

Los nombres, IP, claves públicas, participantes, fechas, tamaños y horarios de
conexión no se ocultan. Este protocolo no ofrece secreto hacia adelante: si se
obtiene una clave privada de descifrado, los mensajes antiguos capturados para
ese participante pueden descifrarse. No protege frente a malware, un
administrador del Mac, código modificado, borrado de datos o restauración de una
copia antigua de toda la base. Python no garantiza borrar físicamente las claves
de memoria al cerrar sesión. La confianza en claves públicas depende también
de la integridad de la base local. Es una práctica académica, no un protocolo
independientemente auditado para comunicaciones sensibles.

## Organización y pruebas

- `criptografia.py`: algoritmos y sobres cifrados originales.
- `servicio.py`: registro, login y modo local original.
- `contactos.py`: identidades verificadas e historial cifrado de cada cuenta.
- `descubrimiento.py`: anuncios Bonjour/mDNS y lista de candidatos.
- `red.py`: paquetes TCP, prueba de claves, aceptación y secuencias firmadas.
- `nodo.py`: una conversación activa, recepción, guardado y confirmaciones.
- `terminal_red.py`: comandos y presentación del chat de red.
- `terminal.py`: login, opciones de arranque y menú local antiguo.

```bash
python -m unittest discover -s tests -v
```

Las pruebas utilizan bases temporales, sin leer vuestros datos habituales.
Incluyen contraseñas incorrectas, mensajes/firmas manipulados, cambio de claves,
anuncios inválidos, rechazo de solicitudes, repetición de mensajes, paquetes
fragmentados, reconexión y bloqueo de una segunda conversación. También ejecutan
**dos programas reales** para recorrer login, aceptación, chat bidireccional y
salida. Las pruebas automáticas no necesitan que otro Mac esté encendido ni
dependen de que el router permita multicast.

La versión Wi-Fi se verificó en macOS con Python 3.12.14: **101 pruebas pasan**.
Además se comprobó Bonjour real en loopback, conexión desde los anuncios,
aceptación mutua, recepción de un mensaje cifrado, confirmación firmada y retirada
del anuncio al cerrar. La prueba en **dos Mac físicos y vuestra Wi-Fi** queda por
hacer con el recorrido anterior; una prueba local no valida los permisos y la
configuración del segundo equipo o del router.

Documentación de las dependencias:
[cryptography](https://cryptography.io/en/latest/),
[bcrypt](https://github.com/pyca/bcrypt),
[python-zeroconf](https://python-zeroconf.readthedocs.io/en/latest/api.html).
`ifaddr` enumera las interfaces IPv4 locales para el anuncio de Bonjour.

## Modo original y entrega de la práctica

```bash
python -m bluecrypt --local --detalles
```

Este modo permite registrar varios usuarios en un ordenador y leer los mensajes
locales de la versión anterior. **No anuncia usuarios ni transmite por red.** Su
historial y el historial Wi-Fi son independientes. `--detalles` también puede
utilizarse en el modo Wi-Fi para mostrar algoritmos y tamaños, sin secretos.

La memoria queda pendiente: explicad autenticación, protección de claves,
cifrado híbrido, integridad, firmas, confianza en los contactos y pruebas
negativas. Incluid capturas del descubrimiento y de la conversación entre los
dos equipos, sin contraseñas ni claves privadas. Compartid código e instrucciones,
nunca `datos/` ni vuestro entorno virtual.

## Ver los cambios por fases

```bash
git log --oneline --reverse
git show <identificador-del-commit>
```

Los commits de esta ampliación explican los cambios en español. El recorrido
está resumido en [CAMBIOS_WIFI.md](CAMBIOS_WIFI.md).
