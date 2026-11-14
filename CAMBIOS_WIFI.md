# Qué cambia para hablar entre nuestros dos Mac

Antes, todos los usuarios vivían en el mismo ordenador y los mensajes se
intercambiaban mediante una base de datos común. Ahora cada Mac ejecuta su
propia aplicación y tiene su propia base. Solo se intercambian datos públicos
y mensajes ya cifrados y firmados. La interfaz sigue siendo de terminal.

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

## Qué sigue fuera de alcance

No hay canal general, grupos, Bluetooth, entrega con el otro usuario desconectado
ni recuperación de contraseñas. No hay secreto hacia adelante. No se ha creado
una interfaz de ventanas ni una app móvil. La memoria de la práctica sigue
pendiente y debe explicar el funcionamiento que entendamos y podamos defender.
