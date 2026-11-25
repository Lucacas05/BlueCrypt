# Simplificación del chat por IP

Se conserva la interfaz visual compacta del último desarrollo. Ahora es la
única interfaz y se abre con `python -m bluecrypt`. Los paneles, formularios,
estilos, navegación y confirmación de salida se mantienen.

## Qué se ha retirado

- Descubrimiento mDNS/Bonjour y dependencias `zeroconf` e `ifaddr`.
- Comandos `/usuarios` y `/conectar`, y opción `--sin-descubrimiento`.
- Terminal antigua con menús de texto y su presentación paralela de eventos.
- Modo `--local`, tabla de mensajes antigua en bases nuevas y funciones que
  solo utilizaba ese modo.
- Adaptación entre dos interfaces. `RedVisual` gestiona directamente los
  comandos de la interfaz conservada.
- Archivo de instalación opcional de Textual. Todas las dependencias están
  en `requirements.txt`.

Para conectar, uno de los equipos usa `/ip DIRECCION PUERTO`. El puerto se
muestra al iniciar sesión. La IP local se consulta en los ajustes del sistema.

## Qué se conserva

Registro y autenticación, claves privadas protegidas con contraseña, dos pares
RSA por usuario, AES-GCM, RSA-OAEP y RSA-PSS. También siguen la comparación
de huellas, aceptación mutua, rechazo de claves cambiadas, secuencias firmadas,
confirmaciones de recepción e historial cifrado por cuenta.

Se han quitado comprobaciones internas repetidas y se comparte una única
serialización JSON para firmas, huellas y sobres. Las funciones criptográficas
que usan otros archivos tienen nombres públicos.

## Datos anteriores

No se borran bases ni se ejecutan migraciones destructivas. Las cuentas,
contactos e historial de red siguen usando sus tablas y formatos originales.
Las tablas del modo local antiguo permanecen si ya existían, pero esta versión
no ofrece su menú de consulta. Para leerlas, usad la versión anterior con una
copia de la base.

## Pruebas

La suite usa datos temporales y prueba el chat desde la interfaz visual sobre
TCP real en loopback. Comprueba registro, errores de acceso, comparación inicial,
chat bidireccional, reconexión e historial. Se añaden pruebas de ciphertext/tag
manipulados con firma exterior válida, clave o contraseña incorrectas,
repetición persistente y conservación de tablas antiguas.

Se retiran las pruebas del descubrimiento y de los procesos de la terminal
antigua porque esos recorridos ya no existen. Las sustituye la cobertura de la
interfaz que se entrega. Las pruebas automatizadas no sustituyen una
conversación entre dos equipos físicos en vuestra WiFi.
