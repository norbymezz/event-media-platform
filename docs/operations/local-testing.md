# Pruebas locales y verificación operativa

Esta guía establece el procedimiento para ejecutar y verificar las pruebas de captura de multimedia desde un dispositivo móvil.

## 1. Requisitos

- Entorno virtual del proyecto activado.
- Dependencias instaladas.
- FFmpeg y FFprobe disponibles en el sistema.
- Cloudflare Tunnel instalado si se necesita acceder desde fuera de la red local.

Comprobar FFprobe:

```powershell
Get-Command ffprobe
ffprobe -version
```

Si FFprobe no está en PATH, configurar `EVENT_MEDIA_FFPROBE_EXECUTABLE` con la ruta del ejecutable.

## 2. Configuración del servidor

La aplicación requiere estas variables de entorno:

| Variable | Propósito |
|---|---|
| `EVENT_MEDIA_FUNCTION_ID` | UUID de la función que se va a probar. |
| `EVENT_MEDIA_SHOW_SCRIPT_ID` | Identificador del guion asociado. |
| `EVENT_MEDIA_SCHEDULED_AT` | Fecha y hora ISO 8601, incluyendo zona u offset. |
| `EVENT_MEDIA_SECRET_KEY` | Clave secreta para las sesiones. |

Ejemplo de configuración en PowerShell:

```powershell
$env:EVENT_MEDIA_FUNCTION_ID = [guid]::NewGuid().ToString()
$env:EVENT_MEDIA_SHOW_SCRIPT_ID = "<identificador-del-guion>"
$env:EVENT_MEDIA_SCHEDULED_AT = (Get-Date).ToString("yyyy-MM-ddTHH:mm:sszzz")
$env:EVENT_MEDIA_SECRET_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:EVENT_MEDIA_SECURE_COOKIE = "true"
$env:EVENT_MEDIA_DEBUG = "false"
```

El identificador de función debe mantenerse mientras se prueba la misma función. Para probar otra función, generar un UUID nuevo.

La clave secreta debe mantenerse estable durante las sucesivas ejecuciones de una misma prueba para no invalidar las sesiones existentes.

La fecha programada debe corresponder a la prueba actual. No reutilizar una fecha obsoleta.

### Variables opcionales

| Variable | Valor predeterminado |
|---|---|
| `EVENT_MEDIA_DATABASE_PATH` | `instance/event-media.sqlite3` |
| `EVENT_MEDIA_STORAGE_PATH` | `instance/media` |
| `EVENT_MEDIA_FFPROBE_EXECUTABLE` | `ffprobe` |
| `EVENT_MEDIA_TABLE_REFERENCES` | `Mesa 1,Mesa 2` |
| `EVENT_MEDIA_HOST` | `0.0.0.0` |
| `EVENT_MEDIA_PORT` | `5000` |
| `EVENT_MEDIA_SECURE_COOKIE` | `false` |
| `EVENT_MEDIA_DEBUG` | `false` |

Los valores predeterminados corresponden a una ejecución local. Para acceder mediante HTTPS a través de Cloudflare Tunnel, configurar `EVENT_MEDIA_SECURE_COOKIE` en `true`.

## 3. Iniciar y detener Flask

Con el entorno virtual activado y las variables configuradas:

```powershell
python -m event_media_platform.presentation.web.run
```

El servidor utiliza el puerto 5000 de forma predeterminada.

Mantener esta terminal abierta durante la prueba. Para detener el servidor, usar `Ctrl+C`.

## 4. Acceso desde el teléfono mediante Cloudflare Tunnel

En una segunda terminal, ejecutar:

```powershell
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --protocol http2 --url http://localhost:5000
```

Cloudflare mostrará una URL temporal con el dominio `trycloudflare.com`.

Desde el teléfono, abrir:

`https://<dominio-temporal>/mesa/Mesa%201`

La URL temporal cambia cuando se inicia un nuevo túnel. No reutilizar una URL de una ejecución anterior.

El acceso desde un teléfono conectado a la misma red Wi-Fi puede realizarse mediante la dirección IP local del servidor, sin necesidad de Cloudflare Tunnel. Para las pruebas desde datos móviles o desde otra red se utilizó Quick Tunnel. Este mecanismo es temporal y no equivale a un hosting o despliegue permanente.

Para detener el túnel, usar `Ctrl+C` en su terminal.

**Advertencia:** Quick Tunnel expone temporalmente el servidor a Internet. Utilizarlo solamente para pruebas controladas; no introducir datos reales ni utilizarlo como despliegue de producción.

## 5. Ubicación de los datos

Con la configuración predeterminada:

- Base SQLite: `instance/event-media.sqlite3`
- Archivos multimedia: `instance/media/`
- Archivo original: `instance/media/<UUID>.media`

Las rutas pueden cambiar mediante `EVENT_MEDIA_DATABASE_PATH` y `EVENT_MEDIA_STORAGE_PATH`.

No eliminar ni modificar manualmente estos archivos durante una prueba que se quiera conservar.

## 6. Inspección de SQLite

Los siguientes comandos se ejecutan desde la raíz del repositorio.

### Comprobar integridad y claves foráneas

```powershell
python -c "import sqlite3; c=sqlite3.connect('instance/event-media.sqlite3'); print('integrity:', c.execute('PRAGMA integrity_check').fetchone()[0]); print('foreign_key_errors:', list(c.execute('PRAGMA foreign_key_check'))); c.close()"
```

El resultado esperado de `integrity_check` es `ok`. La lista de errores de claves foráneas debe estar vacía.

### Enumerar tablas

```powershell
$script = @"
import sqlite3

connection = sqlite3.connect("instance/event-media.sqlite3")
try:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type=? ORDER BY name",
        ("table",),
    )
    for row in rows:
        print(row[0])
finally:
    connection.close()
"@

$script | .\.venv\Scripts\python.exe -
```

### Consultar la estructura de una tabla

Ejemplo con `participations`:

```powershell
python -c "import sqlite3; c=sqlite3.connect('instance/event-media.sqlite3'); print(*c.execute('PRAGMA table_info(participations)'), sep='\n'); c.close()"
```

Cambiar el nombre de la tabla para inspeccionar otra estructura.

### Consultar registros

Ejemplo:

```powershell
python -c "import sqlite3; c=sqlite3.connect('instance/event-media.sqlite3'); print(*c.execute('SELECT * FROM participations ORDER BY created_at DESC'), sep='\n'); c.close()"
```

Tablas principales del flujo:

- `functions`
- `function_tables`
- `participations`
- `authorizations`
- `media_assets`
- `media_asset_derivations`
- `participation_media_assets`
- `media_normalization_jobs`
- `delivery_destinations`

Para relacionar una captura con su origen, consultar `media_assets` y `participation_media_assets`. Para comprobar las decisiones de autorización, consultar `authorizations`.

Para inspeccionar los destinos de entrega asociados a las participaciones, consultar `delivery_destinations`.

```powershell
python -c "import sqlite3; c=sqlite3.connect('instance/event-media.sqlite3'); print(*c.execute('SELECT id, participation_id, channel, created_at, updated_at FROM delivery_destinations ORDER BY created_at DESC'), sep='\n'); c.close()"
```

## 7. Verificación de archivos multimedia

Comprobar que el archivo exista:

```powershell
Test-Path "instance/media/<UUID>.media"
```

Consultar tamaño y fecha:

```powershell
Get-Item "instance/media/<UUID>.media" | Format-List FullName,Length,LastWriteTime
```

Calcular SHA-256:

```powershell
Get-FileHash "instance/media/<UUID>.media" -Algorithm SHA256
```

Inspeccionar el contenido con FFprobe:

```powershell
ffprobe -v error -show_format -show_streams "instance/media/<UUID>.media"
```

El análisis permite verificar contenedores, códecs, dimensiones, frecuencia de cuadros, pistas de audio y duración.

La extensión `.media` es la utilizada por el almacenamiento interno. No implica que el contenido carezca de un formato multimedia reconocible.

## 8. Secuencia de prueba desde el teléfono

1. Iniciar Flask con las variables correspondientes.
2. Iniciar Cloudflare Tunnel en otra terminal.
3. Abrir desde el teléfono la URL de la mesa.
4. Iniciar una participación y registrar las autorizaciones solicitadas.
5. Capturar un video desde la cámara del dispositivo.
6. Enviar el contenido y esperar la confirmación de la operación.
7. Comprobar que se haya creado el archivo en `instance/media/`.
8. Identificar el UUID del recurso y localizarlo en `media_assets`.
9. Comprobar la asociación con la participación en `participation_media_assets`.
10. Consultar `authorizations` y verificar las decisiones registradas.
11. Recuperar el original mediante el servicio de entrega y verificar que el contenido corresponda al archivo almacenado.

No considerar suficiente una respuesta HTTP exitosa: verificar también la persistencia, las asociaciones y el contenido del archivo.

## 9. Observaciones de las pruebas realizadas

En las pruebas móviles se verificaron el acceso desde la red Wi-Fi local y el acceso mediante datos móviles a través de un Cloudflare Quick Tunnel temporal. En la prueba integral del 29/12/2026 se verificaron:

- Captura directa desde la cámara del teléfono.
- Uso adicional de un video previamente grabado como recurso de prueba de ingesta.
- Recepción y persistencia de los archivos.
- Registro del recurso en SQLite.
- Asociación con la participación.
- Registro de autorizaciones.
- Recuperación del original mediante `MediaDeliveryService`.
- Coincidencia del contenido recuperado con el original almacenado.

El archivo probado fue un MP4 con video H.264 y audio Opus. El audio Opus no resultó compatible con el reproductor utilizado en el teléfono. Esto no indicó corrupción del archivo; queda pendiente la normalización de audio a AAC.

También queda pendiente mejorar la respuesta de descarga para informar el MIME correspondiente y utilizar una extensión `.mp4` en el nombre descargado.

Estas dos observaciones son tareas pendientes; no deben confundirse con fallas de la captura o persistencia que ya fueron verificadas.
