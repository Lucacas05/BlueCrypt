# Estado de BlueCrypt

## Objetivo

Chat privado por terminal entre dos equipos Linux, Windows o Mac en una red
local, con comparación inicial de huellas, aceptación mutua, cifrado de extremo
a extremo e historial local cifrado. Una conversación activa por instancia.
Sin servidor central, grupos, Bluetooth ni entrega con el compañero desconectado.

## Implementado

1. Registro y login con claves privadas cifradas y contraseña verificada con bcrypt.
2. Identidades públicas y huellas SHA-256, contactos guardados por cuenta y
   rechazo de cambios de clave.
3. TCP autenticado con retos, aceptación firmada y rechazo de repeticiones.
4. Mensajes con AES-GCM, claves protegidas con RSA-OAEP y firmas RSA-PSS.
5. Descubrimiento mDNS/Bonjour y alternativa manual por IP y puerto.
6. Confirmaciones firmadas e historial cifrado independiente del modo local antiguo.
7. Terminal compartida por Linux, Windows y Mac, con eventos de red en paralelo
   y lectura de teclado en el hilo principal.
8. Solicitud con ambas huellas completas y verificación explícita del primer contacto.
9. Retirada de GUI, dependencias gráficas, lanzadores y empaquetado `.app`/`.exe`.
10. Workflow de pruebas para los tres sistemas, sin generación de aplicaciones.

Las bases existentes se conservan. La terminal usa `datos/` por defecto y admite
`--datos` para abrir los perfiles de las antiguas aplicaciones de escritorio.
El modo `--local` permite leer los mensajes originales de un solo ordenador.

## Validación y trabajo pendiente

La suite comprueba criptografía, almacenamiento, descubrimiento, protocolo y
coordinación. Dos procesos reales recorren login, verificación inicial de
huellas, aceptación mutua, chat bidireccional, logout, nuevo login, reutilización
de contactos y lectura del historial. Las pruebas exclusivas de permisos POSIX
se omiten en Windows. El workflow está preparado para Linux, Windows y Mac;
configurarlo no equivale a haberlo ejecutado en los tres sistemas.

Pendiente del grupo:

- Probar dos equipos físicos en la misma WiFi y comprobar permisos y router.
- Capturar el recorrido y los fallos de verificación para la defensa.
- Redactar la memoria con decisiones, parámetros y limitaciones, incluida la
  ausencia de secreto hacia adelante y de auditoría independiente.
- Compartir código e instrucciones sin bases, contraseñas ni claves privadas.

Véanse [README.md](README.md) para instalar y usar el programa y
[CAMBIOS_WIFI.md](CAMBIOS_WIFI.md) para explicar esta simplificación.
