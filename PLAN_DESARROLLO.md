# Plan de desarrollo de BlueCrypt

Aplicación académica en Python para terminal en Linux y macOS. Solo mensajes
de texto entre usuarios del mismo ordenador. Sin red, adjuntos ni grupos.
La memoria de la práctica se redactará después de revisar el código.

## Etapas y commits

1. Preparar estructura, dependencias e instrucciones de ejecución.
2. Implementar contraseñas, claves protegidas, cifrado y firmas.
3. Implementar registro, sesiones y mensajes persistentes en SQLite.
4. Añadir el menú de terminal y pruebas positivas y negativas.
5. Revisar, corregir y publicar en un repositorio privado BlueCrypt.

## Estado al terminar

Las cinco etapas están completadas. La revisión final añadió un sexto commit de
desarrollo para conservar permisos de carpetas existentes, rechazar carpetas
enlazadas y tratar datos corruptos y límites de lectura de forma consistente.
La instalación en un entorno limpio funcionó en Linux con Python 3.12.14.
La suite final contiene 81 pruebas y todas pasan. El código está preparado para
macOS, pero no se ha ejecutado en un Mac durante este desarrollo.

Repositorio privado: https://github.com/Lucacas05/BlueCrypt

Las respuestas de la memoria siguen pendientes. Para empezar la revisión del
grupo, seguid la instalación y el recorrido de uso del README.

## Organización prevista

- `bluecrypt/criptografia.py`: operaciones criptográficas.
- `bluecrypt/servicio.py`: usuarios, mensajes y almacenamiento SQLite.
- `bluecrypt/terminal.py`: menús, entradas y presentación.
- `tests/`: pruebas reproducibles con unittest y datos temporales.
- `README.md`: instalación, ejecución y recorrido de uso.

Funciones cortas, nombres en español y comentarios para las operaciones menos
evidentes. Dependencias externas limitadas a cryptography y bcrypt, utilizadas
en los laboratorios. SQLite y unittest pertenecen a la biblioteca estándar.

## Límites de la demostración

Los usuarios de BlueCrypt comparten una aplicación local y un almacén de claves
públicas de confianza. Los nombres de usuario, destinatarios y fechas son visibles
en la base de datos; el contenido se cifra. No se pretende proteger frente a un
administrador del sistema, código modificado ni sustitución completa de la base
de datos. Tampoco se afirma ofrecer un protocolo de mensajería por Internet.

La firma y la autenticación del cifrado deben verificarse antes de mostrar el
mensaje. Un identificador único impide insertar dos veces el mismo sobre; leer
el historial varias veces es una operación válida. Se probarán contraseñas
incorrectas, contenido y firmas manipulados, acceso ajeno y sobres duplicados.
