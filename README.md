# BlueCrypt

Chat cifrado por terminal entre dos equipos Linux, Windows o Mac conectados a
la misma red local. Cada equipo ejecuta el mismo código Python y conserva sus
cuentas, claves y mensajes. No hay servidor central ni canal general. Solo hay
una conversación pendiente o activa por instancia.

La aplicación usa TCP/IP para el chat y mDNS/Bonjour para descubrir otras
instancias. El sistema operativo gestiona la conexión a la WiFi. No hace falta
Internet ni configurar protocolos inalámbricos desde Python. El cifrado de los
mensajes es independiente del cifrado WPA2/WPA3 de la red. También funciona sobre
Ethernet; no implementa WiFi Direct ni obliga a usar una interfaz inalámbrica.

## Instalar y abrir

Cada participante necesita Python 3.12 o posterior y una copia de la misma
versión del proyecto. No se generan aplicaciones `.app` o `.exe`; todo se ejecuta
desde la terminal y no requiere Qt ni PyInstaller.

En Linux o macOS, desde la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m bluecrypt
```

En PowerShell de Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m bluecrypt
```

En Windows no hace falta activar el entorno ni cambiar la política de ejecución
de PowerShell. En las siguientes aperturas basta el último comando. En Linux y
Mac, activa el entorno y ejecuta `python -m bluecrypt`.

Los tres sistemas comparten el protocolo, las huellas, el cifrado y los comandos.
No hay que elegir el sistema operativo del compañero al conectar.

## Primera conversación

### Interfaz visual compacta en Mac y Linux

La interfaz visual opcional aparece en un recuadro de hasta 26 filas y 108 columnas
debajo del comando, conservando la salida anterior de la terminal:

```bash
python -m pip install -r requirements-tui.txt
python -m bluecrypt.tui
```

Permite registrarse, iniciar sesión y chatear con las mismas cuentas de `datos/`.
Incluye paneles de usuarios, historial verificado y ayuda. La huella permanece
visible arriba y al verificar contactos, por lo que la interfaz visual no tiene
el comando `/huella` de la terminal original. Al iniciar
sesión abre la escucha y el descubrimiento reales. Los comandos de la sección
siguiente funcionan en el campo `bluecrypt>`. `/salir` cierra la sesión y retira
el anuncio; `/desconectar` limpia el chat y al reconectar se recuperan los últimos
150 mensajes verificables del contacto.

Admite `--datos CARPETA`, `--puerto`, `--interfaz` y `--sin-descubrimiento`.
Usa flechas y Enter para el menú, Tab para
cambiar de campo. Escape vuelve al panel desde usuarios, ayuda, historial,
chat y formularios; Ctrl+B también permite volver. En el menú o panel principal,
Escape muestra la confirmación de salida; otro Escape confirma y muestra una
breve despedida. Cualquier otra tecla cancela la confirmación.
Las contraseñas se ocultan al escribir.
El tamaño se reduce si la ventana es pequeña; los paneles largos permiten
desplazarse y los campos siguen accesibles. El modo inline de Textual no está
disponible en Windows; allí se mantiene `python -m bluecrypt`.

### Conectar los dos equipos

1. Conectad ambos equipos a la misma WiFi. La red debe permitir comunicación
   entre clientes. Algunas redes de invitados o universidades la bloquean.
2. Abrid BlueCrypt en ambos equipos. Elegid **Registrarse** y cread cuentas con
   nombres distintos. Después iniciad sesión. La contraseña no se muestra en
   una terminal interactiva.
3. Al iniciar sesión aparecen vuestra huella, el puerto TCP y las direcciones
   anunciadas. El programa solo se anuncia y escucha durante la sesión.
4. Esperad unos segundos y escribid `/usuarios`. Uno de vosotros inicia con
   `/conectar 1`, usando el número de la lista. El otro recibe la solicitud sin
   tener que escribir ni pulsar Enter.
5. Ambos veréis **Tu huella** y **Huella del contacto** completas. Tu huella debe
   coincidir con la que tu compañero ve como huella del contacto, y viceversa.
   Comparadlas en persona o por otro canal fiable. Son hashes SHA-256 de la
   identidad pública, que incluye el nombre y las dos claves públicas.
6. Si coinciden, ambos escribís `/aceptar VERIFICADA`. Si no, `/rechazar`.
   La solicitud caduca a los dos minutos. Los mensajes solo se habilitan cuando
   ambos aceptan.
7. Cuando aparezca **Ya puedes escribir**, escribid el mensaje y pulsad Enter.
   El receptor lo ve después de verificar la firma y la integridad. El emisor
   recibe una confirmación firmada cuando el otro equipo lo verifica y guarda.
8. `/desconectar` termina la conversación. `/salir` cierra la sesión, retira el
   anuncio y vuelve al menú inicial.

Ejemplo de la solicitud, con las huellas abreviadas solo en esta documentación:

```text
Solicitud de conversación con luis.
Tu huella: a1b2 ...
Huella del contacto: c3d4 ...
Contacto nuevo. Compara tu huella con la del contacto en su equipo,
y la huella del contacto con la suya. Usad un canal fiable o hacedlo en persona.
Solo si coincide, escribe /aceptar VERIFICADA; si no, /rechazar.
Ambos usuarios deben aceptar. La solicitud caduca en dos minutos.
```

La aplicación guarda el contacto después de la aceptación mutua. En conexiones
posteriores comprueba que sus claves coinciden con las guardadas y basta
`/aceptar` en ambos equipos. Una clave diferente para un nombre ya verificado
bloquea la conexión; no se reemplaza automáticamente. No hay un comando para
restablecer esa confianza. Conservad los perfiles y verificad cualquier cambio
fuera de la aplicación.

## Comandos

| Comando | Función |
| --- | --- |
| `/usuarios` | Muestra otras sesiones anunciadas en la red. |
| `/conectar 1` | Solicita conversación al número de la última lista. |
| `/ip 192.168.1.20 43123` | Conecta a la IP y al puerto del compañero. |
| `/aceptar VERIFICADA` | Acepta un contacto nuevo tras comparar las huellas. |
| `/aceptar` | Acepta un contacto con las mismas claves ya guardadas. |
| `/rechazar` | Rechaza una solicitud pendiente. |
| `/huella` | Muestra tu huella completa. |
| `/historial` | Verifica y descifra el historial de red de tu cuenta. |
| `/desconectar` | Termina la solicitud o conversación actual. |
| `/ayuda` | Muestra los comandos. |
| `/salir` | Cierra la sesión y vuelve al menú inicial. |

El texto que no empieza por `/` se envía al contacto conectado. Los mensajes
admiten hasta 10.000 caracteres y 40.000 bytes UTF-8. No hay entrega cuando el
otro equipo está desconectado. El historial de envíos guarda una copia local,
pero no acredita recepción. Las confirmaciones se muestran durante el chat y
no se conservan como estado persistente.

## Configurar la red si no conecta

Permitid las conexiones de BlueCrypt/Python en el cortafuegos y, si macOS lo
solicita, el acceso a la red local. En Windows autorizad la red privada que
estéis usando. No hace falta desactivar el cortafuegos ni abrir puertos del
router hacia Internet.

mDNS/Bonjour utiliza UDP 5353; el chat usa el puerto TCP que muestra BlueCrypt.
El puerto predeterminado es `0`, para que el sistema elija uno libre. Se puede
fijar y limitar la escucha a la IPv4 de la WiFi:

```bash
python -m bluecrypt --interfaz 192.168.1.20 --puerto 43123
```

Sustituye la IP por la de tu propio equipo. El compañero usa la suya. Por defecto
el programa escucha en las interfaces IPv4 disponibles. Si tenéis VPN o varias
interfaces, `--interfaz` permite elegir la dirección de la WiFi.

Si el descubrimiento está bloqueado pero TCP funciona, utilizad `/ip` con la IP
y el puerto del otro equipo. También podéis iniciar sin descubrimiento:

```bash
python -m bluecrypt --sin-descubrimiento --puerto 43123
```

Si tampoco funciona la conexión directa, revisad el cortafuegos y probad una red
que permita comunicación entre sus clientes. La lista de `/usuarios` contiene
anuncios de BlueCrypt, no todos los dispositivos de la WiFi. Un anuncio no prueba
la identidad ni garantiza que el equipo siga disponible.

## Conservar cuentas e historial

Por defecto se utiliza `datos/bluecrypt.db` dentro del proyecto, como en la
terminal anterior. No se borran ni migran cuentas, contactos o mensajes. Cada
participante debe conservar su propia base. No compartáis bases ni claves
privadas al compartir el código.

La carpeta puede indicarse con `--datos`. Para abrir desde la terminal las
cuentas que creasteis en la antigua aplicación de Mac:

```bash
python -m bluecrypt --datos "$HOME/Library/Application Support/BlueCrypt"
```

Para las de la antigua aplicación de Windows, desde PowerShell:

```powershell
.\.venv\Scripts\python.exe -m bluecrypt --datos "$env:LOCALAPPDATA\BlueCrypt"
```

Esas carpetas permanecen fuera del repositorio y no se modifican al retirar la
interfaz. Usa siempre la carpeta del perfil que quieras abrir. En macOS/Linux
las carpetas nuevas se crean con permisos `700` y la base con `600`. En Windows
se utilizan los permisos del perfil del usuario.

Se conserva el modo original para consultar los mensajes antiguos de un solo
ordenador:

```bash
python -m bluecrypt --local --detalles
```

Ese modo no transmite por red. Su historial y el de red son independientes.
`--detalles` también funciona en el chat de red y muestra algoritmos y tamaños.

## Qué hace el cifrado

- bcrypt con coste 12 y sal aleatoria verifica la contraseña local.
- Cada usuario tiene dos pares RSA-2048 independientes, para cifrado y firma.
  Las claves privadas se guardan en PKCS8 cifrado con la contraseña y se
  desbloquean localmente durante la sesión.
- Cada mensaje usa una clave AES-256 nueva y un nonce aleatorio de 96 bits.
  AES-GCM cifra el texto y autentica los metadatos mediante AAD, con una etiqueta
  de 128 bits. RSA-OAEP con SHA-256 protege la clave AES para ambos participantes.
- RSA-PSS con SHA-256 firma el sobre completo. Una firma o etiqueta inválida
  provoca el rechazo del mensaje, sin mostrarlo como válido.
- Al conectar, ambos firman sus identidades, roles y retos aleatorios nuevos.
  La aceptación también se firma. El identificador de sesión y las secuencias
  firmadas impiden reutilizar paquetes de otra conexión o fuera de orden.
- El historial conserva los sobres cifrados por cuenta y rechaza identificadores
  duplicados. La lectura verifica la firma y la integridad antes de mostrar texto.

Las huellas vinculan las claves con una persona cuando las comparáis por un
canal fiable. La demostración de posesión de claves por sí sola no identifica a
esa persona; los anuncios mDNS pueden falsificarse.

Los nombres, IP, claves públicas, participantes, fechas, tamaños y horarios de
conexión no se ocultan. No hay secreto hacia adelante: una clave privada de
cifrado comprometida permite descifrar mensajes antiguos capturados para esa
identidad. Tampoco protege frente a malware, administración del equipo o una
base local manipulada. Python no garantiza borrar físicamente las claves de
memoria. Es un proyecto académico sin auditoría independiente.

## Cómo está organizado el código

| Archivo | Responsabilidad |
| --- | --- |
| `bluecrypt/terminal.py` | Registro, login, argumentos y menú local antiguo. |
| `bluecrypt/terminal_red.py` | Comandos, presentación de huellas y eventos del chat. |
| `bluecrypt/nodo.py` | Escucha, conexión, una conversación activa y confirmaciones. |
| `bluecrypt/descubrimiento.py` | Anuncios mDNS/Bonjour y búsqueda de candidatos. |
| `bluecrypt/red.py` | Transporte TCP, identificación, aceptación y secuencias firmadas. |
| `bluecrypt/contactos.py` | Huellas, confianza en contactos e historial cifrado por cuenta. |
| `bluecrypt/servicio.py` | SQLite, registro, sesiones y mensajes locales originales. |
| `bluecrypt/criptografia.py` | Claves, cifrado híbrido, firmas y verificación. |

La terminal lee el teclado en el hilo principal con `input()`, también en
Windows. Un hilo separado presenta los eventos de red mientras esperas entrada.
Ambos comparten un bloqueo para coordinar solicitudes y comandos. Al cerrar la
sesión se detiene ese hilo antes de cerrar el nodo y liberar las claves. Ningún
hilo secundario lee el teclado ni accede a la conexión SQLite del menú.

## Pruebas

```bash
python -m unittest discover -s tests -v
```

La suite contiene 10 pruebas y usa datos temporales. Comprueba cifrado y firmas,
rechazo de terceros y paquetes repetidos, registro, contraseñas incorrectas,
persistencia, cambios de clave y descubrimiento. La prueba de terminal ejecuta
dos procesos reales,
compara las huellas mostradas, intercambia mensajes en ambos sentidos, cierra
sesión, vuelve a iniciar en los mismos procesos y reutiliza los contactos y el
historial.

En Windows, solo el arnés de esa prueba sustituye la lectura de contraseñas por
entrada desde una tubería con contraseñas ficticias. El programa interactivo
conserva `getpass`.

GitHub Actions queda configurado para ejecutar la suite en Linux, Windows y Mac,
sin compilar ni publicar paquetes de escritorio. Las pruebas de TCP usan
loopback y no validan una WiFi física. Sigue pendiente probar dos equipos reales
en vuestra red y comprobar sus permisos y el router.

Para probar dos instancias en un equipo, usa terminales, cuentas y carpetas
distintas:

```bash
# Terminal A
python -m bluecrypt --datos datos/prueba-ana --interfaz 127.0.0.1 --puerto 43123 --sin-descubrimiento
```

```bash
# Terminal B
python -m bluecrypt --datos datos/prueba-luis --interfaz 127.0.0.1 --puerto 43124 --sin-descubrimiento
```

Después del login, conecta desde A con `/ip 127.0.0.1 43124`. La dirección
`127.0.0.1` solo sirve entre procesos del mismo ordenador.
