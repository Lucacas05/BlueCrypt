# BlueCrypt

Chat cifrado entre dos equipos de la misma red local. Cada equipo guarda sus
cuentas, claves y mensajes en su propia base SQLite. No hay servidor central.
Solo se permite una conversación pendiente o activa por instancia.

Se conserva la interfaz visual compacta de terminal. La conexión es únicamente
por IPv4 y puerto TCP, sin búsqueda automática ni Bonjour. También funciona
por Ethernet: Python no gestiona la conexión WiFi del sistema operativo.

## Instalar y abrir

Necesitas Python 3.12 o posterior.

En macOS o Linux, desde la carpeta del proyecto:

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

En Windows no hace falta activar el entorno. En macOS y Linux, la interfaz
aparece debajo del comando y conserva la salida anterior de la terminal.
En Windows se abre a pantalla completa porque Textual no admite el modo inline.
`python -m bluecrypt.tui` abre la misma interfaz.

Las dependencias, incluida Textual, están fijadas en `requirements.txt`.
`requirements.in` enumera las dependencias directas.

## Conectar dos equipos

1. Conectad ambos equipos a la misma red. El router debe permitir comunicación
   entre sus clientes.
2. Abrid BlueCrypt, registraos con nombres distintos e iniciad sesión.
   La contraseña debe ocupar entre 12 y 72 bytes UTF-8. No se recorta.
3. Consultad la IPv4 local del equipo que recibirá la conexión en los ajustes
   de red del sistema. También podéis usar `ipconfig` en Windows o `ip addr`
   en Linux. El puerto TCP aparece en la cabecera y en el panel superior.
4. En el otro equipo, escribid, sustituyendo los valores del ejemplo:

   ```text
   /ip 192.168.1.20 43123
   ```

   Solo uno de los dos debe iniciar la conexión. No utilicéis `0.0.0.0` como
   destino: significa que la aplicación escucha en todas las interfaces.
5. Ambos veréis vuestra huella y la del contacto. Comparadlas en persona o
   por otro canal fiable. La huella propia debe coincidir con la que el otro
   ve como huella del contacto, y viceversa.
6. Si coinciden, escribid `/aceptar VERIFICADA` en ambos equipos. Si no,
   `/rechazar`. La solicitud caduca si no se acepta a tiempo.
7. Cuando aparezca el chat conectado, escribid un mensaje y pulsad Enter.
   El receptor solo lo ve tras verificar la firma y la integridad.
8. `/desconectar` termina la conversación. `/salir` cierra sesión y detiene
   la escucha de red.

El contacto se guarda después de la aceptación mutua. En conexiones posteriores
basta `/aceptar` si sus claves siguen siendo las mismas. Un cambio de clave
bloquea la conexión. No se sustituye automáticamente una identidad verificada.

Para elegir una IP de escucha y un puerto fijo:

```bash
python -m bluecrypt --interfaz 192.168.1.20 --puerto 43123
```

La IP debe pertenecer a tu equipo. Sin `--interfaz`, escucha en todas las
interfaces IPv4. Sin `--puerto`, el sistema elige un puerto libre, que puede
cambiar al volver a iniciar sesión.

Si no conecta, comprobad IP, puerto, permisos de red local y cortafuegos.
Permitid Python en la red privada que estéis usando. No hace falta desactivar
el cortafuegos ni abrir puertos del router hacia Internet.

## Comandos y navegación

- `/ip DIRECCION PUERTO`: conectar con el otro equipo.
- `/aceptar VERIFICADA`: aceptar un contacto nuevo después de comparar huellas.
- `/aceptar`: aceptar un contacto ya verificado.
- `/rechazar`: rechazar una solicitud.
- `/historial`: verificar y descifrar el historial de tu cuenta.
- `/desconectar`: terminar la conversación.
- `/ayuda`: mostrar los comandos.
- `/salir`: cerrar sesión.

La huella propia permanece visible en el panel superior.
Usa flechas y Enter en el menú, Tab para cambiar de campo y Escape o Ctrl+B
para volver al panel. En el panel principal, otro Escape confirma la salida;
cualquier otra tecla cancela esa confirmación.

Los mensajes admiten hasta 10.000 caracteres y 40.000 bytes UTF-8.
No se entregan si el compañero está desconectado. La copia local de un envío
no acredita recepción. La confirmación firmada se muestra durante el chat,
pero no se conserva como estado persistente.

## Cuentas y datos existentes

La carpeta predeterminada es `datos/`. Puedes elegir otra con `--datos CARPETA`.
No compartáis bases, contraseñas ni claves privadas al entregar el código.

Se conservan las cuentas, los contactos y el historial de red existentes.
Se ha retirado el modo local antiguo y la opción `--local`. Sus tablas no se
borran de las bases existentes, pero esta versión ya no ofrece un menú para
consultarlas. Si necesitáis esos mensajes, conservad una copia de la base y
usad la versión anterior. Las bases nuevas no crean la tabla de mensajes antigua.

En macOS y Linux, las carpetas nuevas se crean con permisos 700 y la base con
600. En Windows se utilizan los permisos del perfil del usuario.

## Seguridad y explicación para la defensa

- bcrypt con coste 12 y sal aleatoria comprueba la contraseña.
- Cada usuario tiene dos pares RSA-2048 separados, uno para cifrar y otro
  para firmar. Las privadas se guardan en PKCS8 cifrado con la contraseña.
- Cada mensaje genera una clave AES-256 nueva y un nonce aleatorio de 96 bits.
  AES-GCM cifra el texto y autentica los metadatos mediante AAD. Su etiqueta
  tiene 128 bits. Una etiqueta inválida provoca el rechazo.
- RSA-OAEP con SHA-256 protege la clave AES para emisor y receptor, de modo
  que ambos puedan abrir su historial.
- RSA-PSS con SHA-256 firma el sobre completo. Se verifica antes de descifrar.
- Al conectar se firman los retos aleatorios, las identidades y los roles.
  También se firma la aceptación. Las secuencias y el identificador de sesión
  impiden reutilizar paquetes de otra conexión o fuera de orden.
- La huella SHA-256 vincula el nombre y las dos claves públicas. Compararla
  por un canal fiable evita confiar solo en una IP o en una clave recibida.
- El historial conserva sobres cifrados, verifica los mensajes al leerlos
  y rechaza identificadores duplicados.

Los nombres, IP, claves públicas, fechas y tamaños no se ocultan.
No hay secreto hacia adelante: quien obtenga una privada de cifrado podrá
descifrar mensajes antiguos capturados para esa identidad. La aplicación no
protege frente a malware o manipulación de la base local por quien controla
el equipo. Python no garantiza borrar físicamente los secretos de memoria.
Es un proyecto académico sin auditoría independiente.

## Organización

- `bluecrypt/tui.py`: interfaz visual, registro, login y presentación del chat.
- `bluecrypt/tui_red.py`: comandos y recogida de eventos para esa interfaz.
- `bluecrypt/nodo.py`: escucha TCP, conversación activa y confirmaciones.
- `bluecrypt/red.py`: paquetes, identificación y secuencias firmadas.
- `bluecrypt/contactos.py`: huellas, contactos verificados e historial cifrado.
- `bluecrypt/servicio.py`: SQLite, registro y sesiones de usuarios.
- `bluecrypt/criptografia.py`: claves, contraseñas, cifrado y firmas.

La interfaz usa un hilo de trabajo para sus operaciones de red y SQLite.
El nodo recibe conexiones y mensajes en hilos separados y publica eventos
en una cola. Los bloqueos coordinan el acceso a la conversación activa.

## Pruebas

```bash
python -m unittest discover -s tests -v
```

Todas las pruebas usan cuentas y bases temporales. Incluyen registro, login,
persistencia, protección de claves, cifrado, firma alterada, ciphertext/tag
manipulados con firma exterior válida, privada o contraseña incorrectas,
mensajes repetidos, cambios de identidad y comandos inválidos.

Las pruebas de la interfaz ejercitan el chat sobre TCP real en loopback,
aceptación inicial, envío en ambos sentidos, desconexión y recuperación del
historial al reconectar. No requieren una pantalla gráfica.

GitHub Actions instala las mismas dependencias y ejecuta las pruebas en Linux,
Windows y macOS. Esa configuración no significa que esta rama ya se haya
probado en los tres sistemas. Sigue siendo necesario probar dos equipos
físicos en vuestra red y guardar capturas para la memoria.

Para probar dos instancias en un solo equipo:

```bash
# Terminal A
python -m bluecrypt --datos datos/prueba-ana --interfaz 127.0.0.1 --puerto 43123

# Terminal B
python -m bluecrypt --datos datos/prueba-luis --interfaz 127.0.0.1 --puerto 43124
```

Crea cuentas distintas e inicia sesión. Desde A, conecta con
`/ip 127.0.0.1 43124`. La dirección 127.0.0.1 solo sirve en el mismo ordenador.
