# Verificación funcional: ingesta y reemplazo desde dispositivo móvil

- **Fecha:** 2026-12-29
- **Proyecto:** Event Media Platform
- **Área:** interfaz web, autorizaciones, ingesta y persistencia
- **Tipo:** prueba funcional manual integral

## 1. Propósito

Verificar desde un teléfono el flujo de participación, autorización de entrega individual, recepción de un video, autorización de publicación y reemplazo de una participación.

La prueba también comprueba que los activos originales y sus asociaciones se conservan cuando una participación es sustituida.

## 2. Alcance

Se verificaron:

- Acceso a la interfaz desde teléfonos conectados a la misma red Wi-Fi local.
- Acceso desde un teléfono mediante datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal.
- Captura directa desde la cámara del teléfono mediante el navegador.
- Creación y recuperación de una participación.
- Registro de autorización para `INDIVIDUAL_DELIVERY`.
- Presentación del formulario de carga solo después de conceder esa autorización.
- Indicación visual de carga y bloqueo del envío duplicado desde la interfaz.
- Recepción y persistencia del archivo audiovisual.
- Asociación del activo con la participación correspondiente.
- Presentación de la autorización `PUBLICATION` después de recibir el video.
- Independencia entre las dos finalidades de autorización.
- Reemplazo de una participación y creación de una nueva.
- Conservación de los activos y asociaciones de ambas participaciones.
- Ausencia de transferencia de autorizaciones a la nueva participación.

No se verificaron los códigos QR físicos. El acceso mediante datos móviles sí fue probado utilizando un Cloudflare Quick Tunnel temporal.

## 3. Entorno y configuración

- Servidor Flask ejecutado en Windows.
- Teléfono conectado al servidor mediante HTTPS a través de un túnel público de Cloudflare para habilitar el acceso del navegador a la cámara.
- Navegador móvil en modo incógnito para utilizar una identidad de navegador nueva.
- Persistencia SQLite local.
- Almacenamiento físico local.
- FFprobe disponible en el `PATH` del servidor.

### 3.1 Preparación

Desde la raíz del repositorio, con el entorno virtual activo:

```powershell
$env:PYTHONPATH = "src"
$env:EVENT_MEDIA_FUNCTION_ID = "UUID-DE-LA-FUNCION"
$env:EVENT_MEDIA_SHOW_SCRIPT_ID = "el-querandi-show-v1"
$env:EVENT_MEDIA_SCHEDULED_AT = "2026-12-29T23:00:00+00:00"
$env:EVENT_MEDIA_DATABASE_PATH = "instance\event-media.sqlite3"
$env:EVENT_MEDIA_STORAGE_PATH = "instance\media"
$env:EVENT_MEDIA_TABLE_REFERENCES = "Mesa 1,Mesa 2"
$env:EVENT_MEDIA_HOST = "0.0.0.0"
$env:EVENT_MEDIA_PORT = "5000"
$env:EVENT_MEDIA_DEBUG = "false"
$env:EVENT_MEDIA_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"

python -m event_media_platform.presentation.web.run
```

`UUID-DE-LA-FUNCION` debe sustituirse por un UUID válido y mantenerse estable durante los reinicios de una misma función. La fecha de `EVENT_MEDIA_SCHEDULED_AT` debe ajustarse a la función de prueba. La clave secreta debe mantenerse estable mientras se necesite conservar las sesiones.

El servidor informa las direcciones de escucha. Desde el teléfono, conectado a la misma red, se accede a:

`http://<dirección-ip-del-servidor>:5000/mesa/Mesa%201`

FFprobe debe estar instalado y ser ejecutable por el proceso del servidor. Para detener el servidor se utiliza `Ctrl+C`.

## 4. Procedimiento realizado

1. Se inició el servidor Flask con SQLite y almacenamiento local.
2. Se accedió desde el teléfono, en modo incógnito, a la página de Mesa 1.
3. Se creó una participación nueva.
4. Se concedió `INDIVIDUAL_DELIVERY`.
5. Se comprobó que la interfaz presentaba el formulario de carga y no mantenía controles redundantes de autorización individual.
6. Se realizó una captura directa desde la cámara del teléfono y se envió el video. Además, se utilizó un archivo de video previamente grabado como recurso adicional de prueba de ingesta.
7. Durante el envío se observó el indicador `Subiendo...` y el bloqueo del botón para evitar envíos repetidos desde la interfaz.
8. Tras la respuesta del servidor, la interfaz mostró la confirmación de video recibido.
9. Se comprobó que la autorización `PUBLICATION` se presentaba después de la recepción.
10. Se registraron decisiones de denegación y concesión para `PUBLICATION`. La última decisión quedó vigente.
11. Se recargó la página y se comprobó la recuperación del estado persistido.
12. Se confirmó el reemplazo de la participación.
13. Se concedió autorización individual a la nueva participación y se envió otro video.
14. Se comprobó que la nueva participación no había heredado las autorizaciones de la anterior.

## 5. Evidencia de persistencia

La inspección de SQLite confirmó:

- La participación anterior quedó con `is_current = 0`.
- El campo `superseded_by` de la anterior referencia a la nueva participación.
- La nueva participación quedó con `is_current = 1` y `superseded_by = NULL`.
- La tabla `participation_media_assets` conserva una asociación para cada participación.
- Cada participación quedó asociada a un `MEDIA_ASSET` diferente.
- Ambos activos conservan procedencia `SPECTATOR_UPLOAD`.
- Los identificadores de los activos son distintos.
- Los archivos originales permanecen almacenados.
- La nueva participación no heredó las autorizaciones de la anterior.

Los identificadores concretos de participaciones y activos se omiten porque pertenecen a la base local de prueba.

## 6. Resultados

| Comprobación | Resultado |
|---|---|
| Acceso desde teléfono por Wi-Fi local y datos móviles mediante Quick Tunnel | Correcto |
| Creación de participación | Correcto |
| Autorización individual previa a la carga | Correcto |
| Formulario condicionado por autorización | Correcto |
| Indicador de carga y bloqueo del envío | Correcto |
| Recepción y confirmación posterior a persistencia | Correcto |
| Asociación del activo con la participación | Confirmada en SQLite |
| Autorización pública posterior a la recepción | Correcto |
| Independencia de las finalidades | Correcto |
| Precedencia de la última decisión | Correcto |
| Reemplazo de participación | Correcto |
| Conservación del activo anterior | Confirmada en SQLite |
| Asociación de un activo nuevo | Confirmada en SQLite |
| No transferencia de autorizaciones | Correcto |

La suite automatizada completa también se ejecutó: **384 pruebas aprobadas**.

## 7. Conclusiones

La prueba integral confirma el funcionamiento del flujo de captura e ingesta desde dispositivos móviles tanto en la red Wi-Fi local como mediante datos móviles. Para el acceso externo se utilizó HTTPS a través de un Cloudflare Quick Tunnel temporal.

La recepción del archivo, su almacenamiento y su asociación con la participación se completan antes de mostrar la confirmación al usuario. La autorización de publicación se solicita después de la recepción y permanece independiente de la autorización de entrega individual.

El reemplazo crea una participación nueva sin transferir autorizaciones ni activos. La participación anterior permanece como registro histórico y conserva su asociación con el archivo original.

La prueba valida la captura directa desde la cámara del teléfono mediante el navegador móvil, así como la recepción y persistencia del archivo original. También se utilizó un video previamente grabado como recurso adicional de prueba. No se verificó la correspondencia temporal del video con los segmentos de la función.

## 8. Limitaciones y siguiente etapa

- El acceso mediante datos móviles se realizó con un Cloudflare Quick Tunnel temporal; no representa un hosting ni un despliegue permanente.
- No se probaron códigos QR físicos.
- La normalización técnica está parcialmente implementada: el adaptador FFmpeg está implementado y probado; también están implementadas la validación de conformidad y la persistencia de trabajos. La ejecución automática mediante workers, la persistencia independiente de perfiles y versiones, la sincronización con el audio de consola y la composición audiovisual quedan pendientes.
- La sincronización con el audio de consola y la composición audiovisual pertenecen a la segunda etapa.
- La prueba no constituye una evaluación jurídica del mecanismo de consentimiento.

La captura directa desde la cámara permitió verificar la recepción y persistencia del archivo original. La asociación temporal con el audio de referencia sigue siendo un objetivo posterior.
