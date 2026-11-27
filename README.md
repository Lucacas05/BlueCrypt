# BlueCrypt

**Un chat cifrado entre dos equipos**

Práctica final de Criptografía

Hemos hecho una aplicación en Python para enviar mensajes entre dos ordenadores de la misma red local. Se abre en la terminal y cada equipo guarda su cuenta, sus claves y su historial en una base SQLite propia. Los dos equipos se conectan directamente por IP y puerto.

[Instalación](#instalación) · [Prueba del chat](#prueba-del-chat) · [Diseño criptográfico](#diseño-criptográfico) · [Pruebas](#pruebas)

## Instalación

Se necesita Python 3.12 o posterior. Abre una terminal en la carpeta del proyecto, donde están este README y `requirements.txt`. Los comandos crean un entorno virtual, instalan las versiones fijadas y abren la aplicación.

**macOS y Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bluecrypt
```

**Windows (PowerShell, con Python 3.12)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m bluecrypt
```

Para abrirla otro día basta con repetir el último comando de tu sistema. La primera vez, elige **Registrarse** en el menú. Usa un nombre de entre 3 y 30 caracteres (letras ASCII, números o guion bajo) y una contraseña de entre 12 y 72 chars en UTF-8. Después, elige **Iniciar sesión**. La base de datos se crea en `datos/bluecrypt.db`.

## Prueba del chat

1. Abre BlueCrypt en dos equipos de la misma red local e inicia sesión con cuentas de nombres distintos.
2. En uno de los equipos, copia el comando que aparece junto a **Para conectar contigo** tras iniciar sesión. Si tienes varias redes activas, comprueba que la IPv4 corresponde a la red que compartís.
3. Desde el otro equipo escribe `/ip 192.168.1.20 43123` en el chat, usando la IPv4 y el puerto del paso anterior. Solo uno de los dos tiene que iniciar la conexión.
4. En la primera conexión, cada persona comprueba que su huella propia coincide con la huella del contacto que ve la otra. Si ambas coinciden, escribid `/aceptar VERIFICADA` en los dos equipos. Para un contacto ya verificado, basta con `/aceptar`.
5. Enviad un mensaje en cada sentido. En el receptor aparece **✓ Verificado**. En el emisor, el estado del mismo mensaje cambia de **◷ Pendiente** a **✓ Entregado** cuando llega el recibo firmado. Probad también `/desconectar` y `/historial` para comprobar que podéis volver a leer los mensajes.

| Comando | Qué hace |
| --- | --- |
| `/ip DIRECCIÓN PUERTO` | Solicita una conexión a la IPv4 y puerto del otro equipo. Cancela una solicitud entrante que aún no se haya aceptado. |
| `/aceptar VERIFICADA` | Acepta un contacto nuevo tras comparar las huellas. |
| `/aceptar` | Acepta una conexión con un contacto ya verificado. |
| `/rechazar` | Rechaza la solicitud. Si era entrante, esa IP no puede volver a llamar durante la sesión. |
| `/historial` | Verifica y descifra los mensajes guardados. |
| `/desconectar` | Termina la conversación. |
| `/salir` | Cierra la sesión. |

Si la conexión falla, comprobad que el otro equipo sigue con la sesión abierta y que usáis el puerto que aparece en ese momento. La red y el cortafuegos deben permitir la conexión entre ambos equipos.

También se puede hacer la demo en un solo ordenador. Abre dos terminales y ejecuta una línea en cada una. En Windows, usa el ejecutable de Python del entorno de PowerShell indicado arriba.

```bash
.venv/bin/python -m bluecrypt --datos datos/ana --interfaz 127.0.0.1 --puerto 43123
.venv/bin/python -m bluecrypt --datos datos/luis --interfaz 127.0.0.1 --puerto 43124
```

Crea una cuenta distinta en cada ventana. Desde la primera, conecta con `/ip 127.0.0.1 43124`.

## Diseño criptográfico

| Para qué | Qué hemos usado y por qué |
| --- | --- |
| Autenticar al usuario | **bcrypt** con sal aleatoria por cuenta y coste 12. Guardamos el hash y lo comprobamos al iniciar sesión. El coste encarece cada intento de adivinar la contraseña y la sal evita que dos cuentas con la misma contraseña tengan el mismo hash. |
| Cifrar y comprobar la integridad del mensaje | **AES-256-GCM**, con una clave de 256 bits nueva por mensaje, un nonce aleatorio de 96 bits y una etiqueta de 128 bits. GCM cifra el texto y autentica también los metadatos (versión, identificador, fecha, emisor y receptor) como datos asociados o AAD. |
| Proteger la clave AES | **RSA-2048 con OAEP y SHA-256**. Ciframos la clave AES una vez para el receptor y otra para el emisor. Así cada uno puede abrir su historial con su propia clave privada. |
| Verificar la firma del emisor | **RSA-2048 con PSS y SHA-256**, con un par de claves distinto del que usamos para OAEP. Firmamos el sobre completo, salvo el propio campo de firma. La aplicación verifica la firma antes de descifrar y rechaza también el sobre si falla la etiqueta GCM. |
| Asociar claves públicas a un contacto | **SHA-256** sobre el nombre y las dos claves públicas. Comparamos la huella por un canal de confianza en la primera conexión. Tras la aceptación mutua se guardan las claves públicas, y un cambio posterior bloquea la conexión. |

Al registrarse se generan los dos pares RSA. Las privadas se guardan en SQLite en PKCS#8 cifrado con AES-256-GCM. La clave de ese cifrado se deriva de la contraseña con **scrypt** (N = 2¹⁷, r = 8, p = 1, unos 128 MiB por intento) y una sal aleatoria de 16 bytes, así que robar la base no da un atajo más barato que bcrypt. Si el usuario no existe, el login compara la contraseña con un hash bcrypt señuelo para tardar lo mismo y no revelar qué cuentas hay. Las claves AES solo se conservan en el sobre cifradas con RSA. Al iniciar con `python -m bluecrypt --depuracion`, el chat añade los algoritmos, sus parámetros y el inicio del texto cifrado. Las claves y contraseñas quedan fuera de esa vista. Para generar la clave AES usamos `AESGCM.generate_key` y para el nonce y los retos de red usamos `os.urandom`. Al generar una clave nueva por mensaje, evitamos reutilizar el nonce bajo una clave compartida entre mensajes.

Durante la conexión, cada equipo firma los retos, las identidades y su rol para demostrar que posee su clave privada de firma. Luego, los paquetes de la conversación llevan un identificador de sesión y un número de secuencia firmados. Esto permite rechazar paquetes repetidos, fuera de orden o de otra sesión. El recibo que ve el emisor corresponde a una confirmación firmada del otro equipo.

La práctica 1 de funciones hash nos sirvió para el uso de bcrypt y la sal. En la práctica 2 probamos AES-GCM y vimos cómo la etiqueta detecta cambios en el cifrado o en los datos asociados. Para combinar AES con RSA y distinguir el cifrado de la firma, nos basamos en los temas de cifrado por bloques, integridad, cifrado asimétrico y distribución de claves (M3–M6).

### Alcance

El contenido de los mensajes viaja cifrado. Las IP, los nombres, las claves públicas, las fechas y los tamaños son visibles. La primera conexión depende de que ambas personas comparen bien las huellas. Las claves RSA de cifrado son de largo plazo, por lo que no hay secreto hacia adelante: si se obtiene una de esas claves privadas se pueden descifrar los sobres antiguos de esa identidad. Lo asumimos porque el historial se guarda cifrado con esas mismas claves para poder releerlo. Solo hay una conversación a la vez. Un equipo de la red puede enviar una solicitud para ocupar ese hueco, pero quien la recibe puede rechazarla (y esa IP queda bloqueada durante la sesión) o llamar con `/ip` a su contacto, lo que la cancela.

## Organización del código

| Archivo | Responsabilidad |
| --- | --- |
| [`tui.py`](bluecrypt/tui.py) y [`tui_red.py`](bluecrypt/tui_red.py) | Interfaz de terminal, comandos y presentación del estado del chat. |
| [`servicio.py`](bluecrypt/servicio.py) | Registro, autenticación y apertura de la base de datos. |
| [`criptografia.py`](bluecrypt/criptografia.py) | Contraseñas, claves RSA, cifrado autenticado y firmas de los sobres. |
| [`contactos.py`](bluecrypt/contactos.py) | Huellas, contactos verificados e historial cifrado. |
| [`red.py`](bluecrypt/red.py) y [`nodo.py`](bluecrypt/nodo.py) | Protocolo TCP, verificación de la conexión y coordinación de la conversación. |

## Pruebas

Desde la carpeta del proyecto:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

En Windows, ejecuta `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`. Las pruebas crean sus propias cuentas y bases temporales. La prueba del chat usa TCP en el mismo equipo y comprueba el envío en ambos sentidos, la desconexión y la recuperación del historial.

| Caso | Resultado esperado |
| --- | --- |
| Firma del sobre modificada | Se rechaza el sobre antes de descifrar. |
| Texto cifrado o etiqueta GCM alterados con una firma válida | GCM rechaza el mensaje. |
| Contraseña o clave privada incorrectas | Falla la autenticación o la apertura del sobre. |
| Paquete repetido o cambio de clave de un contacto | Se rechaza el paquete o se bloquea la conexión. |
| Clave privada guardada y manipulada | AES-GCM impide desbloquearla. |
| Login con un usuario que no existe | También se ejecuta bcrypt, con el mismo tiempo de respuesta. |
| Solicitud entrante que ocupa el hueco | `/ip` la cancela y `/rechazar` bloquea su IP. |

Para reproducir la prueba de rechazo de una firma modificada, ejecuta:

```bash
.venv/bin/python -m unittest tests.test_criptografia.PruebasSobre.test_firma_alterada_invalida_el_sobre -v
```

En esta prueba, `ok` indica que la aplicación ha rechazado la firma tal como se esperaba.

Las dependencias criptográficas son `cryptography==48.0.1` y `bcrypt==5.0.0`. La interfaz usa `textual==8.2.8`. Todas las versiones de instalación están en [`requirements.txt`](requirements.txt).
