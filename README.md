# BlueCrypt

Chat privado cifrado entre dos equipos Mac o Windows en la misma red local, escrito en Python y
con interfaz gráfica de consola verde y un modo de terminal. Cada equipo
conserva su cuenta, sus claves privadas y
su historial. Bonjour descubre otras instancias abiertas; ambos usuarios deben
aceptar la conversación antes de enviar mensajes. Solo hay una conversación
pendiente o activa por instancia. No hay canal general ni servidor central.

El modo original, con todos los usuarios en un solo ordenador, sigue disponible
con `--local`. Las bases existentes se conservan: no se borran ni se migran los
mensajes antiguos al historial de red.

## Descargar la aplicación de Windows o Mac desde GitHub

En el repositorio, abre **Actions → Compilar BlueCrypt para Mac y Windows** y
selecciona una ejecución terminada correctamente. En **Artifacts** encontrarás:

- **BlueCrypt-Windows-x64**: descarga el ZIP, extrae todos los archivos y abre
  `BlueCrypt.exe`. Mantén la carpeta `_internal` junto al ejecutable. No necesita
  Python, instalación ni permisos de administrador. Es un paquete portátil para
  Windows x64 (Intel/AMD); no se compila una versión nativa de Windows ARM.
- **BlueCrypt-Mac-Apple-Silicon**: descarga el artefacto, extrae el ZIP de la app
  que contiene y abre `BlueCrypt.app`. Conserva el soporte de Apple Silicon con
  macOS 14.4 o posterior.

Las descargas de Actions requieren acceso al repositorio privado y se conservan
30 días. Se generan al subir cambios de código a `master` y también pueden
solicitarse desde **Run workflow**. Los dos paquetes incluyen Python y sus
dependencias; ninguno incluye cuentas o claves de los usuarios.

El workflow ejecuta las pruebas en Windows y Mac, compila en cada sistema y
comprueba el ejecutable resultante antes de ofrecer la descarga. Esa comprobación
abre la interfaz y realiza un chat TCP cifrado bidireccional, con aceptación de
huellas y confirmación de recepción, en perfiles temporales y sin un Python
externo en el PATH. Solo usa loopback, sin anunciarse en la red del runner.
La prueba física entre un Mac y un PC en vuestra Wi-Fi sigue siendo necesaria.

### Usarlo en Windows

1. Extrae el ZIP completo antes de abrir `BlueCrypt.exe`.
2. Crea tu cuenta y permite BlueCrypt en **redes privadas** si Windows pregunta
   por el cortafuegos. No es necesario desactivarlo ni abrir puertos del router.
3. Conecta ambos equipos a la misma red, selecciona al otro usuario y pulsa
   **conectar**. Comparad las huellas y aceptad en ambos equipos como en Mac.
4. Si el descubrimiento está bloqueado, utiliza **conectar por IP** con la
   dirección y el puerto que muestra el otro equipo.

Mac–Windows y Windows–Windows usan el mismo formato de mensajes, cifrado y
firmas que Mac–Mac. No hay cambios en el protocolo ni en la verificación de
identidades. El ejecutable académico de Windows no tiene certificado de firma
de código. La versión de Mac sigue utilizando su firma local sin notarización.

En Windows las cuentas y mensajes se guardan en
`%LOCALAPPDATA%\BlueCrypt\bluecrypt.db`; si esa variable no está disponible, se
usa `AppData\Local\BlueCrypt` dentro del perfil del usuario. En Mac se conserva
`~/Library/Application Support/BlueCrypt/bluecrypt.db`. No copies estas bases
entre usuarios ni las incluyas al compartir la aplicación.

Para desarrollar o compilar desde Windows, usa Python 3.12 x64 y ejecuta:

```powershell
py -3.12 -m venv .venv-build
.venv-build\Scripts\python -m pip install -r requirements-build.txt
.venv-build\Scripts\python scripts\crear_exe.py
.venv-build\Scripts\python scripts\verificar_paquete.py dist\BlueCrypt\BlueCrypt.exe
```

El resultado está en `dist\BlueCrypt\BlueCrypt.exe` y en
`dist\BlueCrypt-Windows-x64.zip`. Para ejecutar la interfaz desde el código,
utiliza `python -m bluecrypt --gui`. El chat interactivo de terminal utiliza
`select` POSIX y se mantiene para Mac/Linux; Windows utiliza la interfaz Qt.

## Abrir BlueCrypt.app sin terminal

El paquete de escritorio para **Apple Silicon y macOS 14.4 o posterior** se
genera en `dist/BlueCrypt.app`. Incluye Python, Qt y las dependencias: no necesita
el repositorio ni un entorno virtual en el Mac donde se utiliza.

1. Abre `BlueCrypt.app` con doble clic. Puedes arrastrarla a **Aplicaciones**.
2. Crea una cuenta local o inicia sesión y permite el acceso a la red local
   cuando macOS lo solicite, para descubrir y conectar con el otro usuario.
3. Para tu amigo, comparte `dist/BlueCrypt-Apple-Silicon.zip`. Debe descomprimirlo
   y abrir la aplicación; no necesita ejecutar comandos ni instalar Python.

La app usa una firma local de compilación, **sin certificado Developer ID ni
notarización de Apple**. Si macOS bloquea la primera apertura por desarrollador
no identificado, puedes autorizar esta copia desde **Ajustes del Sistema →
Privacidad y seguridad → Abrir igualmente**, siguiendo las
[instrucciones de Apple](https://support.apple.com/es-es/102445). No es necesario
desactivar Gatekeeper ni el cortafuegos.

Las cuentas y el historial de esta versión se guardan en:

```text
~/Library/Application Support/BlueCrypt/bluecrypt.db
```

No van dentro de la `.app` ni del ZIP: compartir o actualizar la aplicación no
comparte tus claves ni borra las cuentas. Cada Mac conserva sus propios datos.
Este perfil es independiente de `datos/` y de las carpetas de prueba usadas
desde la terminal; no se importan automáticamente esas cuentas.

## Volver a generar la aplicación

Estas instrucciones son solo para construir el paquete; quien reciba la `.app`
no tiene que realizarlas. Se utiliza un Python independiente para evitar que
el Python de Homebrew obligue a utilizar la versión de macOS del equipo que
compila. Con uv instalado y desde la raíz del proyecto:

```bash
uv python install 3.12.14 --no-bin
uv venv --managed-python --python 3.12.14 .venv-build
uv pip install --python .venv-build/bin/python -r requirements-build.txt
QT_QPA_PLATFORM=offscreen .venv-build/bin/python scripts/crear_app.py
```

La receta `BlueCrypt.spec` incluye solo código, recursos y dependencias. El
script crea el icono, compila para arm64, revisa el mínimo real de macOS de cada
binario, verifica la firma local y genera el ZIP. Las carpetas `build/`, `dist/`
y `.venv-build/` están excluidas de Git: los binarios se comparten mediante el
ZIP, no añadiendo la aplicación completa al historial del repositorio.

El paquete fija Qt/PySide 6.8.3 porque sus bibliotecas de enlace mantienen la
compatibilidad requerida con macOS 14.4. El modo gráfico de desarrollo conserva
sus propias dependencias en `requirements-gui.txt`. Ambos ejecutan el mismo
código de aplicación, red y criptografía.

Puede comprobarse el paquete sin usar datos reales:

```bash
QT_QPA_PLATFORM=offscreen dist/BlueCrypt.app/Contents/MacOS/BlueCrypt \
  --verificar-instalacion /tmp/bluecrypt-verificacion.json
```

Esta comprobación abre la pantalla de acceso y verifica registro, claves,
cifrado, firma y chat TCP bidireccional con datos temporales que elimina al
terminar. No se anuncia en la Wi-Fi ni modifica las cuentas habituales. El paquete también se
ha probado desde fuera del repositorio y sin Python en el PATH.

## Instalar en cada Mac

Necesitáis Python 3.12 o posterior y una copia de la misma versión del proyecto.
Desde la carpeta BlueCrypt, cada uno ejecuta:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-gui.txt
python -m bluecrypt --gui
```

Si `python3` es anterior a 3.12, utilizad una instalación compatible, por ejemplo
`python3.12`, para crear el entorno. No modifiquéis el Python del sistema.
Las dependencias están fijadas en `requirements-gui.txt` (incluye las de red y
criptografía). No hace falta instalar uv. Si solo queréis terminal, instalad
`requirements.txt` y ejecutad `python -m bluecrypt` sin `--gui`.

La aplicación crea `datos/bluecrypt.db` con SQLite. Las carpetas nuevas tienen
permisos `700` y el archivo `600` en macOS/Linux. Los datos y el entorno virtual
están excluidos de Git. **No compartáis la base ni copiéis claves privadas entre
los dos Mac.** Cada participante debe crear su propia cuenta, con un nombre
**diferente** al del otro. Se admiten nombres ASCII de 3 a 30 letras, números y
`_`, y contraseñas de entre 12 y 72 bytes UTF-8.

Para volver a abrir la app:

```bash
source .venv/bin/activate
python -m bluecrypt --gui
```

Después de instalar en `.venv`, también podéis hacer doble clic en
`Abrir_BlueCrypt.command` desde Finder. El lanzador utiliza el entorno del
proyecto; no instala dependencias ni cambia la configuración de red.

## Primera conversación con la interfaz gráfica

1. Conectad los dos equipos a la misma Wi-Fi y abrid la app correspondiente,
   o ejecutad `python -m bluecrypt --gui` si utilizáis el código fuente.
2. Pulsad **crear cuenta** si aún no tenéis una, usando nombres distintos en
   los dos equipos. Después del registro la app inicia sesión y anuncia su
   presencia. Si ya tenéis cuenta, iniciad sesión normalmente.
3. La columna **Usuarios en red** se actualiza automáticamente. Seleccionad al
   otro usuario y pulsad **conectar** en uno de los Mac.
4. En ambos aparece la solicitud con la huella completa del contacto y la propia.
   Comparadlas en persona o por otro canal fiable. En el primer contacto hay
   que marcar **He comparado las huellas y coinciden** para habilitar **aceptar
   conexión**. Ambos usuarios deben aceptar. No se confía automáticamente en
   una clave nueva ni se sustituye una clave guardada que haya cambiado.
5. Al mostrar **Conectado / identidad verificada**, escribid y pulsad Enter o
   **enviar**. Solo hay una conversación a la vez. Los estados distinguen
   **recepción pendiente** y **recepción confirmada** por el otro equipo.
6. Usad **desconectar** para cambiar de contacto, **ver mi huella** para comprobar
   vuestra identidad e **historial local** para leer mensajes verificados.
   **Cerrar sesión** retira el anuncio y limpia el texto de la ventana.

Al desconectar, tanto desde un botón como si el otro usuario cierra la conexión,
se vacían inmediatamente los mensajes y el borrador de la vista. El historial
continúa guardado cifrado en cada Mac. Al volver a conectar y aceptar al mismo
contacto, se verifican y cargan automáticamente sus últimos 150 mensajes, con
su hora original y sin repetir la animación. No se mezclan conversaciones con
otros contactos. Los mensajes que llegan durante la carga se incorporan sin
duplicados; desconectar cancela su presentación aunque la lectura siga en curso.
Los envíos históricos no muestran una confirmación de entrega que no se conserva.

El diseño utiliza fondo negro verdoso, texto verde y tipografía monoespaciada.
Al enviar, el texto se transforma visualmente en un fragmento cifrado real.
Al recibir, ese fragmento se revela como texto durante unos 0,8 segundos. **El
cifrado, descifrado y la verificación ya han terminado cuando se reproduce la
animación**: no representa un descifrado letra por letra ni añade seguridad.
Si la firma o integridad fallan, no se crea una burbuja ni se revela texto.
El interruptor **Efecto consola** desactiva la animación y permite leer de inmediato.
**Ver fragmento cifrado** muestra hasta 256 caracteres Base64 del ciphertext;
nunca muestra claves, contraseñas ni otros secretos.

La interfaz ejecuta las operaciones lentas fuera del hilo gráfico. La red y la
criptografía son las mismas que en la terminal; la comparación de huellas sigue
siendo obligatoria en el primer contacto. Esta versión es una aplicación de
escritorio en Python/Qt, no una web ni una app móvil.

Si no aparece el otro usuario, pulsad **actualizar lista** o **conectar por IP**.
La dirección y el puerto de cada equipo aparecen al pie del chat. Las opciones
de red también funcionan con la interfaz, por ejemplo:

```bash
python -m bluecrypt --gui --interfaz 192.168.1.20 --puerto 43123
```

## Primera conversación por terminal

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
- `grafica/`: acceso, descubrimiento, verificación y chat visual en Qt.
- `requirements-gui.txt`: dependencias opcionales para la aplicación de ventanas.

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

La suite incluye **115 pruebas**, con pruebas gráficas y de red en Mac y Windows.
Ocho pruebas gráficas se ejecutan con Qt fuera de pantalla, incluyendo dos
ventanas reales con aceptación mutua, chat bidireccional, ciphertext real,
animaciones desactivables y rechazo de una firma manipulada sin revelar texto.
También se comprueban la limpieza al desconectar, la recuperación del historial
correcto y la recepción de mensajes durante una carga lenta, sin duplicados.
Con solo `requirements.txt`, esas ocho se omiten y las 107 pruebas restantes
siguen disponibles. Para ejecutar únicamente las gráficas:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest tests.test_grafica -v
```

En Windows se omiten las pruebas exclusivas de permisos/enlaces POSIX y del chat
de consola POSIX. Las pruebas de dos ventanas Qt, red, historial y criptografía
sí se ejecutan. GitHub comprueba ambos sistemas de forma independiente; no se
simula una red Wi-Fi física compartida entre los runners.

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
[Qt for Python](https://doc.qt.io/qtforpython-6/) proporciona la interfaz mediante
PySide6-Essentials; solo se importa al abrir el modo gráfico.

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
