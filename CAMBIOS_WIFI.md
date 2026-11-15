# Qué cambia para hablar entre nuestros dos Mac

Antes, todos los usuarios vivían en el mismo ordenador y los mensajes se
intercambiaban mediante una base de datos común. Ahora cada Mac ejecuta su
propia aplicación y tiene su propia base. Solo se intercambian datos públicos
y mensajes ya cifrados y firmados. Ahora hay una interfaz de consola verde con
ventanas y botones, además de la terminal original.

## Fase 1: cada Mac conserva su identidad

Creamos contactos separados de las cuentas locales. Un contacto solo contiene
su nombre y dos claves públicas. Se guardan después de comprobar la huella y se
rechaza que el mismo nombre presente claves diferentes. El historial de red se
guarda cifrado y por cuenta. No borramos ni cambiamos las tablas antiguas.

## Fase 2: conectamos los equipos

Añadimos TCP con paquetes delimitados y tamaño máximo. Antes de conversar,
ambos equipos firman sus identidades y retos aleatorios para demostrar que
poseen sus claves y vincularlas a esa conexión. La aceptación también se firma.
Las secuencias y el identificador de sesión impiden reutilizar paquetes firmados
de otro momento. Los mensajes conservan AES-GCM, RSA-OAEP y RSA-PSS.

## Fase 3: encontramos la app del otro

Bonjour anuncia que BlueCrypt está abierto y busca otras instancias de la app.
No escanea todos los dispositivos de la Wi-Fi. El anuncio permite encontrar una
IP y un puerto, pero no demuestra quién está detrás del nombre. Por eso la
verificación de huellas ocurre después, al conectar.

## Fase 4: una conversación a la vez

Añadimos solicitudes entrantes y salientes. Ambos usuarios aceptan y solo
entonces se habilita el envío. Mientras haya una solicitud o chat, se rechaza
una segunda conexión. El otro Mac confirma con una firma que ha verificado y
guardado cada mensaje. Al desconectar se puede elegir otro contacto.

## Fase 5: lo utilizamos desde la terminal

Después del login aparecen los comandos de red: `/usuarios`, `/conectar`,
`/aceptar`, `/historial` y `/desconectar`. También hay `/ip` por si Bonjour está
bloqueado. Conservamos el programa anterior con `--local`. Una prueba arranca
dos programas reales y recorre el chat completo.

## Fase 6: comprobamos fallos e instrucciones

Probamos el rechazo de claves cambiadas y anuncios suplantados, la reconexión
con contactos guardados y datos de Bonjour malformados. La suite tiene 101
pruebas y pasa en este Mac. Además probamos descubrimiento real, chat y retirada
del anuncio al cerrar. Queda repetir el recorrido entre nuestros dos Mac físicos.
El README explica instalación, comandos, permisos, limitaciones y pruebas.

## Fase 7: mostramos el cifrado real en la interfaz

Los eventos de red incluyen el ciphertext del mensaje y el resultado de
verificación. No se añaden claves ni contraseñas a los eventos. Esto permite
mostrar el efecto visual sin trasladar la criptografía a la interfaz.

## Fase 8: una ventana con estética de consola verde

Añadimos una aplicación de escritorio en Python con Qt. Se puede crear la cuenta,
iniciar sesión, seleccionar usuarios, solicitar conexión, comparar huellas y
chatear sin comandos. La identidad se sigue verificando igual que antes: el
primer contacto exige confirmar la comparación de las huellas completas.

Los mensajes muestran un fragmento cifrado real y una animación de revelado.
El efecto ocurre después de verificar y descifrar; si falla la verificación, el
texto nunca aparece. Se puede desactivar el efecto. Las tareas lentas no bloquean
la ventana y el cierre espera antes de liberar las claves. El historial de la
ventana se limpia al cambiar de conversación o cerrar sesión.

## Fase 9: lo abrimos y probamos con ventanas

La interfaz se instala con `requirements-gui.txt` y se abre con `--gui`.
El lanzador `Abrir_BlueCrypt.command` permite abrirla desde Finder después de
instalar el entorno. La terminal no necesita instalar Qt.

Las 107 pruebas pasan con la interfaz instalada. Las seis pruebas gráficas cubren
registro, login incorrecto, dos ventanas conectadas, aceptación de huellas,
animaciones, rechazo de mensajes y cierre durante el login. Además se probó el
recorrido visual completo con Bonjour real entre dos instancias del mismo Mac.
Sigue pendiente repetirlo en nuestros dos equipos físicos.

## Fase 10: limpiamos el chat y recuperamos la conversación

Al desconectar se quitan los mensajes, el borrador y el nombre del contacto de
la vista. Esto ocurre también cuando el otro Mac cierra la conexión. El historial
permanece cifrado en la base local.

Al volver a conectar y aceptar, cargamos automáticamente los últimos 150 mensajes
de ese contacto, verificando sus firmas e integridad. Conservamos sus horas y
no repetimos las animaciones. Los contactos no se mezclan y los envíos antiguos
no se presentan como entregados si no conservamos esa confirmación.

La carga se realiza en segundo plano. Si llegan mensajes mientras se lee el
historial, se incorporan sin duplicados. Si desconectamos, una carga que termine
más tarde no puede hacer reaparecer la conversación. Tampoco se permite que un
envío pendiente termine dirigido a una conexión nueva. La suite tiene 110 pruebas.

## Fase 11: abrimos una aplicación de Mac con doble clic

Creamos una `.app` independiente con Python y las dependencias incluidas. El
otro Mac solo necesita descomprimir el ZIP y abrir BlueCrypt: ya no necesita
instalar el entorno ni ejecutar comandos. El paquete está dirigido a Apple
Silicon con macOS 14.4 o posterior y lleva el icono de consola verde.

Las cuentas se guardan en la carpeta de datos de la aplicación del usuario,
fuera del paquete. La aplicación compartida no incluye contraseñas, claves ni
historiales y no necesita que exista la carpeta del repositorio. El perfil de
la `.app` es independiente de los perfiles de prueba de la terminal.

Añadimos una receta reproducible, comprobación de la compatibilidad de los
binarios y verificación del ejecutable empaquetado con datos temporales. La
suite tiene 112 pruebas. La firma es local; no se ha publicado ni notarizado
la app como producto de un desarrollador registrado en Apple.

## Fase 12: el mismo escritorio para Windows y Mac

Adaptamos la carpeta de cuentas para Windows sin cambiar la de Mac. La interfaz
se refiere a equipos y conserva exactamente el mismo protocolo, cifrado y
comparación de huellas. Los mensajes privados y el historial funcionan con el
mismo código en ambas plataformas. Windows utiliza la interfaz gráfica; el modo
de consola interactiva se mantiene para sistemas POSIX.

## Fase 13: compilamos las dos aplicaciones en GitHub

Añadimos una receta de Windows que genera un paquete portátil con `BlueCrypt.exe`
y sus dependencias, sin requerir Python ni administrador para usarlo. Conservamos
la receta de `BlueCrypt.app` y fijamos las dependencias condicionales de ambos
sistemas. Los binarios siguen fuera de Git y nunca incluyen cuentas reales.

El workflow de GitHub ejecuta las 115 pruebas (con omisiones específicas de
plataforma), compila en Windows y en Mac y comprueba cada producto con un chat
TCP real bidireccional antes de publicarlo como artefacto descargable. Se puede
ejecutar al subir código o manualmente. Las descargas se guardan 30 días dentro
del repositorio privado. Queda probar físicamente Mac–Windows en la misma Wi-Fi.

## Qué sigue fuera de alcance

No hay canal general, grupos, Bluetooth, entrega con el otro usuario desconectado
ni recuperación de contraseñas. No hay secreto hacia adelante ni una app móvil.
La memoria de la práctica sigue
pendiente y debe explicar el funcionamiento que entendamos y podamos defender.
