# BlueCrypt por terminal y WiFi

Cada equipo ejecuta su propia instancia y guarda su identidad e historial.
El chat utiliza TCP/IP; mDNS/Bonjour permite encontrar al compañero. El sistema
operativo se ocupa de conectar el equipo a la WiFi. Linux, Windows y Mac
intercambian el mismo formato de mensajes.

## Se conserva el sistema de red y criptografía

Se mantienen el registro, el login, las claves privadas protegidas por
contraseña, las identidades públicas, los contactos verificados, la aceptación
mutua y las confirmaciones firmadas de recepción. Los mensajes siguen usando
AES-GCM, RSA-OAEP y RSA-PSS. No se modifica el protocolo ni el formato de la base.

Se conservan el descubrimiento automático, la conexión directa por IP y puerto,
el límite de una conversación activa y el historial cifrado por cuenta. El modo
local antiguo continúa disponible con `--local` para acceder a sus mensajes.

## Se retiran las ventanas y la generación de aplicaciones

Se eliminan la interfaz Qt, sus animaciones y pruebas específicas, el icono y el
lanzador de Finder. También se retiran las recetas de PyInstaller, los scripts
de empaquetado, las dependencias gráficas y de compilación y el workflow que
publicaba aplicaciones `.app` y `.exe`.

Cada participante instala Python y `requirements.txt` y abre el programa desde
su terminal. El nuevo workflow solo ejecuta pruebas en Linux, Windows y Mac.
No genera paquetes de escritorio.

## La terminal comparte código en los tres sistemas

Antes el chat leía stdin con `select`, que no admite ese uso en Windows, y
bloqueaba explícitamente su ejecución en ese sistema. Ahora `input()` lee el
teclado en el hilo principal y otro hilo presenta las solicitudes y los mensajes
sin esperar a que el usuario pulse Enter.

Un bloqueo coordina comandos y eventos. Al salir se detiene y espera al hilo de
presentación antes de cerrar la red y volver al menú. No queda ningún lector de
teclado compitiendo con el siguiente login. Las operaciones de SQLite del menú
y la lectura de contraseñas permanecen en el hilo principal.

## La solicitud muestra las dos huellas

Cada solicitud muestra tu huella y la del contacto completas. Cada persona
compara su huella con la que el otro ve para ella, y viceversa. La primera
conexión exige `/aceptar VERIFICADA` en ambos equipos. Después se guardan las
claves verificadas y basta `/aceptar` si coinciden en las siguientes conexiones.
Una clave cambiada sigue bloqueando la conexión.

## Los datos existentes permanecen

La carpeta predeterminada de terminal sigue siendo `datos/`. No se borran bases
ni se importan identidades automáticamente. Las cuentas de las antiguas
aplicaciones de escritorio se abren indicando su carpeta con `--datos`; las
rutas de Mac y Windows están documentadas en el README.

## Validación

La prueba con dos procesos cubre las dos huellas, el rechazo de una aceptación
sin verificación inicial, chat bidireccional y confirmaciones. También vuelve a
iniciar sesión en los mismos procesos, recupera contactos e historial y envía
un nuevo mensaje cifrado con tildes. El arnés prepara la entrada de contraseñas
ficticias por tubería en Windows; la aplicación mantiene `getpass`.

Las pruebas de loopback no sustituyen una conversación entre dos equipos
físicos. Queda comprobar ese recorrido en vuestra WiFi.
