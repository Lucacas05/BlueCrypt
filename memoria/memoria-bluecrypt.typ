// Completar los datos del grupo antes de exportar el PDF definitivo.
#let grupo = "________________________________"
#let id-practicas = "________________________________"
#let alumno-1 = "________________________________"
#let correo-1 = "________________________________"
#let alumno-2 = "________________________________"
#let correo-2 = "________________________________"
#let repo = "https://github.com/Lucacas05/BlueCrypt"
#set document(title: "BlueCrypt · Memoria de la práctica final")
#set text(font: "Times New Roman", size: 11pt, lang: "es")
#show raw: set text(font: "Times New Roman", size: 11pt)
#set par(leading: 0.55em, spacing: 0.7em)
#set page(paper: "a4", margin: (x: 24mm, top: 22mm, bottom: 21mm))
#set heading(numbering: "1.")
#let azul = rgb("#111879")
#let linea = rgb("#ABB0CD")
#let suave = rgb("#F3F4FA")
#show heading: set text(fill: azul, weight: "bold", size: 11pt)

#let captura(archivo, altura: 65mm) = align(
  center, image("capturas/" + archivo, width: 100%, height: altura, fit: "contain"),
)

#align(center)[
  #set text(fill: azul)
  #v(7mm)
  #image("escudo-uc3m.png", width: 56mm)
  #v(8mm)
  #text(size: 15pt)[_Universidad Carlos III de Madrid_] \
  #text(size: 14pt)[Criptografía y Seguridad Informática]

  #v(11mm)
  #text(size: 14pt)[_Práctica final_] \
  #text(size: 28pt, weight: "bold")[BlueCrypt] \
  #text(size: 13pt)[Chat cifrado entre dos equipos por IP]
  #v(3mm)
  #line(length: 95mm, stroke: 0.65pt + azul)

  #v(14mm)
  #table(
    columns: (34mm, 68mm),
    align: left,
    stroke: none,
    inset: (y: 4pt, x: 2pt),
    [*Grupo*], [#grupo],
    [*ID de prácticas*], [#id-practicas],
    [*Integrante 1*], [#alumno-1],
    [*Correo*], [#correo-1],
    [*Integrante 2*], [#alumno-2],
    [*Correo*], [#correo-2],
  )
  #v(6mm)
  #link(repo)
]

#pagebreak()
#counter(page).update(1)
#set page(
  header: context [
    #set text(fill: azul)
    BlueCrypt #h(1fr) Criptografía y Seguridad Informática
    #line(length: 100%, stroke: 0.55pt + azul)
  ],
  footer: context [
    #set text(fill: azul)
    #line(length: 100%, stroke: 0.55pt + azul)
    BlueCrypt #h(1fr) pág. #counter(page).display("1")
  ],
)

= Propósito y estructura

Hemos desarrollado BlueCrypt para que dos personas puedan intercambiar mensajes cifrados desde equipos de una misma red local. Cada participante inicia sesión en su propia instalación y se conecta al otro por IPv4 y un puerto TCP. Cada equipo conserva sus cuentas, contactos e historial en SQLite. Así podemos repetir la demo, cerrar la conexión y volver a consultar los mensajes guardados.

El flujo normal es registrar una cuenta, iniciar sesión, conectar por IP, comparar las huellas de los contactos y aceptar la conversación en los dos equipos. A partir de ahí, la interfaz permite enviar mensajes y consultar el historial.

#table(
  columns: (55mm, 1fr),
  align: left + horizon,
  fill: (x, y) => if y == 0 { suave },
  stroke: (x: none, y: 0.45pt + linea),
  inset: 7pt,
  table.header([*Módulo*], [*Responsabilidad*]),
  [`tui.py` y `tui_red.py`], [Interfaz de terminal, comandos y presentación de los avisos y mensajes.],
  [`servicio.py`], [Registro, inicio de sesión y acceso a la base de datos local.],
  [`criptografia.py`], [Hash de contraseñas, generación de claves, cifrado autenticado y firma de sobres.],
  [`contactos.py`], [Huellas, persistencia de contactos verificados e historial de mensajes.],
  [`red.py` y `nodo.py`], [Protocolo sobre TCP y coordinación de la escucha, la conversación y los recibos.],
)

== Del envío a la recepción

+ El emisor crea un sobre que contiene el mensaje cifrado, sus metadatos, dos copias cifradas de la clave AES y la firma.
+ El nodo conserva el sobre en el historial local y lo envía dentro de un paquete firmado de la sesión TCP.
+ El receptor comprueba el paquete, la identidad esperada, la firma del sobre y la etiqueta de GCM. Si todo es válido, guarda el sobre, muestra el mensaje y devuelve un recibo firmado.

La copia local de un envío indica que el emisor guardó el sobre. Cuando llega el recibo firmado del otro equipo, el estado del envío cambia de «◷ Pendiente» a «✓ Entregado» debajo del mismo mensaje.

#pagebreak()
= Autenticación, cifrado y gestión de claves

== Autenticación de usuarios

Al registrarse, el usuario elige un nombre y una contraseña. Aceptamos nombres de entre 3 y 30 caracteres tras normalizarlos. La contraseña debe ocupar entre 12 y 72 bytes en UTF-8 y se usa tal como se escribe. El límite superior corresponde a bcrypt y se comprueba antes de calcular el hash.

Usamos `bcrypt.hashpw` con una sal nueva por cuenta y un coste de 12. SQLite guarda el resultado que incluye los parámetros y la sal. Durante el inicio de sesión, `bcrypt.checkpw` comprueba la contraseña introducida. Si las credenciales fallan, mostramos «Usuario o contraseña incorrectos». Si el nombre es válido pero el usuario no existe, comparamos la contraseña con un hash bcrypt señuelo de coste 12, para reducir las diferencias de tiempo entre intentos fallidos. Un nombre con formato inválido se rechaza sin calcular bcrypt, porque ninguna cuenta puede llamarse así. Cuando las credenciales son correctas, la contraseña también permite abrir las dos claves privadas para esa sesión. La figura 1 muestra la sesión de la cuenta de prueba después de autenticarse.

La práctica 1 nos sirvió para distinguir un hash rápido, como SHA-256, de una función pensada para contraseñas. La sal hace que dos contraseñas iguales produzcan resultados distintos y el coste de bcrypt encarece cada intento de comprobación.

== Cifrado híbrido

Para cada mensaje generamos una clave AES de 256 bits con `AESGCM.generate_key` y un nonce de 12 bytes con `os.urandom`. AES-GCM cifra el texto y produce una etiqueta de 16 bytes. El nonce viaja en el sobre y, como generamos una clave para cada mensaje, no mantenemos una clave compartida con la que haya que coordinar nonces entre envíos.

Ciframos la clave AES con RSA-2048 y OAEP, con SHA-256 tanto para el hash como para MGF1. Usamos una copia para el destinatario y otra para el emisor, cada una bajo su clave pública de cifrado. Así los dos pueden abrir su historial con su propia privada. La clave AES se guarda únicamente en su forma cifrada dentro del sobre.

== Generación y almacenamiento

Cada cuenta tiene dos pares RSA-2048 con exponente público 65537. Un par se dedica al cifrado de claves AES y el otro a la firma. Las privadas se serializan en `PKCS#8` y se cifran con AES-256-GCM. La clave de ese cifrado se deriva de la contraseña con scrypt (N = 2#super[17], r = 8, p = 1, unos 128 MiB por intento) y una sal aleatoria de 16 bytes. La cabecera y la sal se autentican como AAD. El coste de memoria de scrypt encarece cada intento de adivinar la contraseña a partir de una privada cifrada. Tras autenticarse, el usuario desbloquea ambas privadas en memoria. Las públicas se intercambian al conectar. En macOS y Linux el programa solicita permisos 700 para el directorio nuevo y aplica 600 al archivo SQLite.

#pagebreak()
= Integridad, firma e identidad del contacto

== Qué verifica GCM

AES-GCM comprueba la integridad del texto cifrado mediante su etiqueta. También autentica la versión del formato, el identificador, la fecha, el emisor y el receptor como datos asociados (AAD). Los AAD pueden leerse, pero no se pueden cambiar sin que falle la verificación. Si se altera el cifrado o la etiqueta, se rechaza el mensaje antes de mostrarlo o incorporarlo al historial. El chat muestra «✓ Verificado» cuando pasan la firma y la etiqueta GCM. Con `--depuracion`, cada mensaje incluye los algoritmos y sus parámetros (AES-256-GCM, RSA-OAEP-2048 y RSA-PSS-2048 con SHA-256) y el inicio del texto cifrado.

En la práctica 2 observamos que cifrar por sí solo, como sucedía en el ejemplo con CBC, no garantiza la integridad. AES-GCM ya proporciona cifrado autenticado, por lo que usamos su etiqueta para cubrir ese requisito. La firma tiene una función adicional, comprobar el origen con la clave pública del emisor.

== Qué garantiza la firma

Firmamos todos los campos del sobre, salvo el campo de la propia firma, con RSA-PSS y SHA-256. PSS usa MGF1 con SHA-256 y una sal de 32 bytes. Ordenamos el JSON antes de firmar para que emisor y receptor trabajen con los mismos bytes. Al recibir, se comprueba la firma con la clave pública de firma del contacto antes de abrir la clave AES y comprobar GCM. Una firma inválida detiene el procesamiento. La figura 5 recoge la salida de la prueba de rechazo.

== Cómo sabemos con quién hablamos

Los equipos firman los retos aleatorios, sus identidades y el rol de cada parte para probar que poseen la clave privada de firma anunciada. En la primera conexión, los usuarios comparan por un canal de confianza una huella SHA-256 que incluye el nombre y las dos claves públicas. Solo después se acepta el contacto y se guardan sus claves. Si cambian en una conexión posterior, BlueCrypt la bloquea.

Los paquetes de conversación llevan además un identificador de sesión y un número de secuencia firmados. Esto permite comprobar que corresponden a esta conexión y que llegan en el orden esperado. El historial también rechaza identificadores de mensaje duplicados.

== Alcance de la protección

El texto viaja cifrado. La IP, las claves públicas y otros metadatos como los nombres, las fechas o los tamaños siguen siendo observables. La confianza inicial depende de comparar bien las huellas. Si alguien obtiene la privada RSA de cifrado de un participante y los sobres antiguos dirigidos a esa clave, puede recuperar sus claves AES. No hay secreto hacia adelante, porque el historial se guarda cifrado con esas mismas claves para poder releerlo. El diseño protege los mensajes mientras las privadas permanezcan bajo control de sus titulares. El nodo admite una sola conversación a la vez. Un equipo de la red podría ocupar ese hueco con una solicitud, pero el usuario puede cancelarla llamando con `/ip` a su contacto o rechazarla, y entonces su IP queda bloqueada durante la sesión.

#pagebreak()
= Pruebas de funcionamiento y seguridad

Las 26 pruebas de la versión final pasaron en macOS con Python 3.14.10 (69,442 s). Las 25 pruebas de la revisión usada en la demostración pasaron en Linux con Python 3.12.14 (28,806 s). También comprobamos la instalación de las dependencias y la ejecución de `python -m bluecrypt --help` en un entorno limpio con Python 3.12. Las pruebas crean cuentas y bases temporales. La prueba de conversación usa TCP en el mismo equipo y cubre la aceptación del contacto, el intercambio en ambos sentidos, la desconexión y la recuperación del historial al reconectar.

#table(
  columns: (49mm, 1fr),
  align: left + horizon,
  fill: (x, y) => if y == 0 { suave },
  stroke: (x: none, y: 0.45pt + linea),
  inset: 7pt,
  table.header([*Caso de prueba*], [*Resultado comprobado*]),
  [Registro y acceso correctos], [La cuenta se guarda y vuelve a estar disponible al reabrir SQLite.],
  [Contraseña incorrecta], [El acceso se deniega y la contraseña incorrecta tampoco abre la clave privada.],
  [Firma del sobre alterada], [La verificación falla y el sobre no se descifra.],
  [Cifrado o etiqueta alterados], [GCM rechaza el sobre aunque la firma exterior sea válida.],
  [Repetición de mensajes], [Se rechaza una secuencia repetida en la conexión y un identificador duplicado en el historial.],
  [Cambio de clave del contacto], [La conexión se bloquea al detectar una identidad distinta de la guardada.],
  [Sobre guardado con formato incorrecto], [La lectura del historial lo rechaza y devuelve un aviso controlado.],
)

== Tres casos de rechazo y sus causas

+ *Firma modificada.* La firma vincula los campos del sobre con la clave privada del emisor. Si la firma cambia, la verificación con su pública falla y el texto no se descifra.
+ *Cifrado o etiqueta manipulados.* La verificación de GCM falla y el receptor no obtiene el texto. La prueba aísla esta comprobación al volver a firmar el sobre en un entorno de prueba.
+ *Repetición de un envío.* Los valores de sesión y secuencia impiden aceptar un paquete repetido; al guardar un mensaje, el identificador único evita que el mismo sobre se registre dos veces para la misma cuenta.

La prueba entre dos equipos físicos está documentada en las figuras 1 a 4. Tras la demostración se mejoró la indicación de la IPv4 local y el estado del recibo. La prueba de interfaz verifica que un recibo cambia el estado de su envío y conserva el de los demás.

#pagebreak()
= Instalación y reproducción

En una copia del repositorio, abrimos una terminal en la carpeta que contiene `README.md` y `requirements.txt`. El proyecto requiere Python 3.12 o posterior. Las dependencias criptográficas son `bcrypt==5.0.0` y `cryptography==48.0.1`. La interfaz usa `textual==8.2.8`. El archivo `requirements.txt` fija también las versiones de las dependencias indirectas.

== macOS y Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bluecrypt
```

== Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m bluecrypt
```

== Guion de la demostración

+ Abrir BlueCrypt en dos equipos de la misma red local, registrar cuentas de prueba con nombres distintos e iniciar sesión.
+ En uno de los equipos, copiar el comando que aparece en «Para conectar contigo» y ejecutarlo en el otro. Si hay varias redes activas, comprobar que la IPv4 corresponde a la red compartida.
+ Comparar las huellas en los dos equipos y escribir `/aceptar VERIFICADA` en ambos.
+ Enviar un mensaje en cada sentido. Comprobar el aviso de verificación y el recibo en el emisor. Desconectar con `/desconectar` y consultar `/historial`.

== Repetir las pruebas

```text
.venv/bin/python -m unittest discover -s tests -v
```

Para ver solo el rechazo de la firma modificada, ejecutamos:

```text
.venv/bin/python -m unittest discover -s tests -v -k firma_alterada
```

El resultado `ok` en esa prueba indica que se produjo el rechazo esperado. En Windows se sustituye el ejecutable por `.\.venv\Scripts\python.exe`.

== Material de la asignatura consultado

Guiones de *Práctica 1. Funciones hash* y *Práctica 2. Cifrado*. Apuntes M3 de cifrado por bloques y modos, M4 de integridad y autenticación simétrica, M5 de cifrado asimétrico y M6 de distribución de claves.

#pagebreak()
#heading(numbering: none)[Anexo A. Demostración entre dos equipos]

#captura("01-acceso.png")
*Figura 1.* Sesión iniciada en Windows con la cuenta de prueba `lucia_windows`. BlueCrypt escucha en el puerto TCP 43124.

#v(5mm)
*Datos de la prueba entre equipos*

#table(
  columns: (52mm, 1fr),
  stroke: (x: none, y: 0.45pt + linea),
  inset: 7pt,
  [Fecha], [27 de noviembre de 2026],
  [Equipo 1], [macOS 27.0.1, Python 3.14.10, terminal Warp],
  [Equipo 2], [Windows, Python 3.14.10, Windows Terminal],
  [Resultado], [Se compararon ambas huellas y se intercambiaron dos mensajes por la red local. Ambos receptores verificaron la firma y GCM. Tras desconectar, el Mac recuperó los dos mensajes con `/historial`.],
)

La demostración se realizó con la revisión `7c4ef69`. Las capturas conservan la interfaz de esa revisión, que mostraba la confirmación en una línea aparte.

#pagebreak()
#heading(numbering: none)[Anexo A. Verificación de las huellas]

*macOS · Warp*
#captura("02-huellas-mac.png", altura: 78mm)

*Windows · Windows Terminal*
#captura("02-huellas-windows.png", altura: 78mm)

*Figura 2.* Cada equipo muestra su propia huella y la del contacto antes de aceptar. La huella de `ana_mac` coincide en ambos lados, al igual que la de `lucia_windows`.

#pagebreak()
#heading(numbering: none)[Anexo A. Mensajes y recibos]

*macOS · Warp*
#captura("03-chat-mac.png", altura: 78mm)

*Windows · Windows Terminal*
#captura("03-chat-windows.png", altura: 78mm)

*Figura 3.* Windows recibe «Prueba 1» y el Mac recibe «Prueba 2». Cada receptor muestra que la firma RSA-PSS y la etiqueta GCM son válidas. Ambos emisores reciben la confirmación correspondiente a su envío.

#pagebreak()
#heading(numbering: none)[Anexo A. Historial y prueba de firma]

#captura("04-historial.png")
*Figura 4.* Tras cerrar la conversación, `/historial` recupera y verifica los dos mensajes guardados en el Mac.

#v(7mm)
#captura("05-firma.png", altura: 52mm)
*Figura 5.* La prueba en macOS modifica la firma de un sobre. El resultado «OK» indica que la comprobación de la firma y el intento de abrir el sobre produjeron el rechazo esperado.
