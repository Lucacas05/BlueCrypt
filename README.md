# BlueCrypt

Mensajería cifrada local en Python, con interfaz de terminal para Linux y macOS.
Permite registrar usuarios, iniciar y cerrar sesión, enviar mensajes de texto,
consultar recibidos y leer el historial de mensajes enviados y recibidos.
Los datos se conservan al cerrar la aplicación.

Proyecto académico. Las respuestas de la memoria quedan pendientes para que los
autores las redacten después de revisar el código.

## Instalar y ejecutar

Necesitas Python 3.12 o posterior. Desde la carpeta del proyecto:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m bluecrypt
```

Si `python3` corresponde a una versión antigua, utiliza `python3.12` en los dos
primeros comandos. En Linux algunas distribuciones requieren instalar el paquete
de `venv` correspondiente a su versión de Python. En macOS se necesita una
instalación propia de Python compatible, sin modificar el Python del sistema.

La aplicación crea `datos/bluecrypt.db`. No es necesario instalar un servidor
de bases de datos. SQLite viene incluido con Python.

En Linux y macOS, una carpeta nueva de datos se crea con permisos `700` y la
base se protege con `600`. Si eliges una carpeta existente mediante `--datos`,
sus permisos se conservan. La carpeta indicada y el archivo de base no pueden
ser enlaces simbólicos. Usa una carpeta dedicada a BlueCrypt.

Para volver a ejecutarla otro día:

```bash
cd /ruta/a/BlueCrypt
source .venv/bin/activate
python -m bluecrypt
```

Las contraseñas no se muestran mientras las escribes. Es normal que no aparezcan
asteriscos. Registro e inicio de sesión pueden tardar un momento.

## Primer recorrido

1. Registra `ana` y `luis`, cada uno con su propia contraseña.
2. Inicia sesión como `ana` y elige **Enviar mensaje**.
3. Escribe `luis` como destinatario y redacta un mensaje.
4. Abre **Historial** y selecciona el número del mensaje para leer la copia de Ana.
5. Cierra la sesión e inicia sesión como `luis`.
6. En **Recibidos**, selecciona el mensaje. Solo se muestra el texto después de
   verificar su firma y su integridad.
7. Sal de la aplicación, vuelve a abrirla y comprueba que el historial continúa.

Los nombres admiten letras ASCII, números y `_`, entre 3 y 30 caracteres.
La aplicación convierte las mayúsculas a minúsculas y elimina espacios en los
extremos del nombre. Las contraseñas conservan sus espacios y mayúsculas.
La contraseña debe ocupar entre 12 y 72 bytes UTF-8. Usa una frase larga que
puedas recordar. Las letras con tilde y otros caracteres pueden ocupar varios bytes.
Los mensajes admiten hasta 10.000 caracteres y 40.000 bytes UTF-8.

No hay recuperación de contraseñas en esta versión. Conserva las contraseñas de
las cuentas que quieras volver a utilizar. No uses contraseñas de otros servicios.

Para mostrar los algoritmos y tamaños de clave durante el recorrido:

```bash
python -m bluecrypt --detalles
```

Para una demostración separada de tus datos habituales:

```bash
python -m bluecrypt --datos datos/demo --detalles
```

Puedes salir con la opción del menú o con Ctrl+C. La opción **Cerrar sesión**
permite cambiar de usuario sin cerrar el programa.

## Ejecutar las pruebas

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
```

Las pruebas crean archivos temporales y no utilizan tu carpeta `datos/`.
Incluyen funcionamiento normal, persistencia, contraseñas incorrectas, accesos de
otro usuario, mensajes y firmas alterados y rechazo de mensajes duplicados.
También recorren los menús de registro, envío y lectura de extremo a extremo.

Para ejecutar una sola parte:

```bash
python -m unittest tests.test_criptografia -v
python -m unittest tests.test_servicio -v
python -m unittest tests.test_terminal -v
```

## Leer el código

Un orden útil para la revisión del grupo:

1. `bluecrypt/terminal.py`: menús y entradas del usuario.
2. `bluecrypt/servicio.py`: registro, sesiones y persistencia de mensajes.
3. `bluecrypt/criptografia.py`: contraseñas, claves, cifrado y firmas.
4. `tests/`: ejemplos de uso y situaciones que deben rechazarse.

`bluecrypt/__main__.py` es el punto de entrada. `bluecrypt/errores.py` contiene
el error común que permite mostrar los fallos esperados sin un traceback.

Las dependencias externas son `cryptography` y `bcrypt`, utilizadas en las
prácticas de laboratorio. Sus versiones y las dependencias indirectas están
fijadas en `requirements.txt`. `requirements.in` recoge las dependencias directas.
No es necesario instalar `uv` para ejecutar el proyecto.

Documentación oficial de consulta:

- [RSA, firmas y protección de claves en cryptography](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/rsa/).
- [AES-GCM en cryptography](https://cryptography.io/en/latest/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM).
- [bcrypt](https://github.com/pyca/bcrypt).

## Alcance de esta versión

Todos los usuarios se gestionan dentro de la misma aplicación y del mismo
ordenador. No hay comunicación por Internet ni sincronización entre equipos.
El directorio de claves públicas de la base local se considera de confianza.
No se incluye una PKI para comprobar identidades fuera de esa base.

El contenido de los mensajes se guarda cifrado. Los participantes, identificadores,
fechas y número de mensajes son visibles en la base. Las claves privadas se guardan
protegidas con la contraseña y solo se desbloquean durante la sesión. Al cerrarla
se eliminan las referencias de la sesión; Python no garantiza el borrado físico
de esos datos en memoria.

La aplicación rechaza un sobre duplicado al guardarlo. Leer un mensaje del
historial varias veces está permitido. No se protege frente a un administrador
del equipo, código del programa modificado, eliminación de datos ni restauración
de una copia antigua de toda la base. Tampoco ofrece secreto hacia adelante.

La aplicación es un ejercicio académico para datos de prueba, sin auditoría
independiente para uso real.

## Historial de desarrollo

```bash
git log --oneline --reverse
git show <identificador-del-commit>
```

Los commits recogen etapas terminadas. La base de datos, que contiene las claves
privadas en PEM cifrado, y el entorno virtual están excluidos de Git. Los archivos
`.pem` también se excluyen por si se crean durante una prueba. No publiques ni
adjuntes la base de datos al entregar el proyecto. Para compartirlo, basta el
código y las instrucciones.
