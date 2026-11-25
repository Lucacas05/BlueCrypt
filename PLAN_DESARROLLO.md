# Estado de BlueCrypt

## Alcance

Chat cifrado entre dos equipos de la misma red local, con una sola interfaz
visual de terminal y conexión por IPv4 y puerto TCP. Sin búsqueda automática,
servidor central, grupos ni modo de mensajería local antiguo.

## Implementado

- Registro y login con bcrypt y claves privadas cifradas.
- Dos pares RSA independientes por usuario, para cifrado y firma.
- Identidades públicas, huellas SHA-256 y contactos verificados por cuenta.
- TCP con retos, aceptación mutua, secuencias firmadas y rechazo de repeticiones.
- Mensajes con AES-GCM, RSA-OAEP y RSA-PSS.
- Confirmaciones firmadas e historial local cifrado.
- Interfaz compacta en macOS/Linux y a pantalla completa en Windows.
- Pruebas de la interfaz, almacenamiento, criptografía y protocolo.

El formato de cuentas, contactos e historial de red se mantiene.
No se borran tablas antiguas. El acceso al historial del modo local antiguo
requiere la versión anterior y una copia de la base.

## Pendiente para la entrega

- Probar dos equipos físicos en la misma red y revisar sus permisos y cortafuegos.
- Verificar la interfaz en los sistemas que vaya a utilizar el grupo.
- Guardar capturas de funcionamiento y de rechazos de datos manipulados.
- Redactar la memoria y preparar la explicación de claves, nonces, firmas,
  huellas, protección de contraseñas y limitaciones.
- Entregar el código sin bases, contraseñas ni claves privadas reales.

Las instrucciones están en `README.md` y los recortes realizados en
`CAMBIOS_WIFI.md`.
