# Event Media Platform

Plataforma modular para capturar, sincronizar, componer y distribuir contenido audiovisual generado por espectadores en eventos en vivo.

## Principios

- Separación entre dominio, aplicación, infraestructura y presentación.
- Contratos explícitos y versionados.
- Trazabilidad de los medios originales y derivados.
- Procesamiento desacoplado de la captura.
- Evolución incremental sin acoplar el dominio a proveedores.
- Diseño con visión de futuro e implementación ajustada a las necesidades presentes.

## Estructura

- `contracts/`: contratos de datos e interfaces.
- `docs/`: documentación del dominio, decisiones y verificaciones.
- `src/`: implementación de la plataforma.
- `tests/`: pruebas automatizadas.

## Estado de implementación

El modelo conceptual y lógico, los contratos y varios servicios de aplicación están implementados. La infraestructura SQLite cubre funciones, mesas, participaciones, autorizaciones y activos audiovisuales con sus relaciones de derivación. También existe una aplicación web Flask y un punto de entrada ejecutable para iniciar el flujo de participación desde dispositivos conectados a la red.

### Funcionalidades de dominio y aplicación

- Creación y consulta de participaciones.
- Identificación del origen de una participación mediante la combinación de referencia de navegador, función y mesa.
- Detección de participaciones vigentes para un mismo origen.
- Detección explícita de conflictos cuando ya existe una participación vigente.
- Reemplazo atómico de participaciones, conservando el registro histórico de la anterior.
- Registro y consulta de autorizaciones independientes por finalidad.
- Aplicación de la última decisión registrada para cada finalidad.
- Bloqueo de nuevas autorizaciones y operaciones de ingesta para participaciones sustituidas.
- Ingesta de videos previamente grabados y aportados por espectadores.
- Validación del contenido antes de su almacenamiento.
- Conservación del archivo original.
- Registro de `MEDIA_ASSET` con procedencia `SPECTATOR_UPLOAD`.
- Asociación N:M entre activos audiovisuales y participaciones.
- Compensación ante fallos durante la ingesta.
- Validación técnica del contenido audiovisual durante la ingesta mediante FFprobe.
- Modelo, contratos y servicios para normalización audiovisual mediante perfiles.
- Persistencia de trabajos de normalización, informes de conformidad y activos derivados.
- Gestión de destinos de entrega asociados a participaciones vigentes.

### Autorizaciones

Se contemplan dos finalidades independientes:

- `INDIVIDUAL_DELIVERY`: permite procesar y entregar el video individualmente.
- `PUBLICATION`: permite utilizar el contenido en publicaciones públicas.

La autorización para una finalidad no implica autorización para la otra. Una denegación posterior prevalece sobre una concesión anterior para la misma finalidad.

La interfaz web permite registrar ambas decisiones mediante acciones independientes de autorización y denegación. La ausencia de una decisión se distingue de una denegación expresa. Cada decisión queda registrada en el historial y la última prevalece para su finalidad.

Las decisiones se vinculan exclusivamente con la participación correspondiente. Al reemplazar una participación, las autorizaciones anteriores permanecen en su historial y no se transfieren a la nueva.

La ingesta requiere autorización vigente para `INDIVIDUAL_DELIVERY` y una participación que continúe vigente. El servicio reserva la participación durante un máximo de 60 minutos y vuelve a verificar ambas condiciones al confirmar la operación. La confirmación persiste el activo y su asociación con la participación dentro de una transacción SQLite. El servicio admite la recepción mediante un flujo reposicionable (`ingest_stream`), además de conservar la interfaz compatible para contenido recibido como `bytes`.

### Persistencia SQLite

La infraestructura SQLite implementa persistencia para:

- Funciones.
- Mesas y su habilitación por función.
- Participaciones y sus reemplazos.
- Autorizaciones e historial de decisiones.
- Destinos de entrega asociados a participaciones, con soporte para múltiples destinos por participación.
- Activos audiovisuales y relaciones ordenadas de derivación.
- Asociaciones N:M entre participaciones y activos audiovisuales.
- Trabajos persistentes de normalización, incluidos estados, leases e informes de conformidad.

Incluye:

- Esquema e integridad referencial mediante claves foráneas.
- Provisión transaccional e idempotente de funciones y mesas.
- Normalización de horarios a UTC.
- Conservación del estado de habilitación de las mesas en provisiones repetidas.
- Exclusividad de una participación vigente por origen.
- Creación condicional de participaciones.
- Reemplazo atómico, conservando el historial.
- Registro de decisiones de autorización con secuencia creciente por participación y finalidad.
- Persistencia transaccional de las decisiones y su secuencia.
- Configuración uniforme de conexiones y timeout.
- Recuperación de trabajos con leases vencidos.
- Finalización transaccional de trabajos, informes, activos derivados, relaciones y referencias de almacenamiento.
- Referencias `storage_key` para localizar archivos físicos asociados a activos.

Las pruebas automatizadas incluyen una prueba concurrente de escritura de autorizaciones con ocho workers y ocho decisiones por worker.

La persistencia de activos audiovisuales, sus relaciones de derivación y su asociación N:M con participaciones está implementada.

### Almacenamiento físico de archivos

La infraestructura incluye `LocalFileMediaStorage`, un adaptador de almacenamiento local de archivos.

Sus características son:

- Escritura por bloques para evitar cargar el archivo completo en memoria durante el almacenamiento.
- Cálculo de tamaño y huella SHA-256 durante la escritura.
- Escritura inicial en un archivo temporal.
- Sincronización de los datos antes de publicar el archivo.
- Publicación sin sobrescribir un archivo existente.
- Eliminación del archivo temporal después de completar la operación o ante un fallo.
- Límite configurable de tamaño, con un valor predeterminado de 2 GiB.
- Tamaño de bloque configurable, con un valor predeterminado de 1 MiB.

El recibo de almacenamiento contiene el tamaño en bytes y la huella SHA-256.

La descarga individual está implementada mediante el servicio `MediaDeliveryService` y la interfaz HTTP. Sin embargo, `retrieve` carga actualmente el archivo completo como `bytes`, que Flask entrega mediante `BytesIO`. La transferencia de descarga todavía no está implementada de extremo a extremo por bloques.

El almacenamiento físico está integrado en el flujo web de ingesta. Los archivos recibidos se validan y almacenan mediante el servicio de aplicación, conservando el archivo original.

El almacenamiento de archivos derivados de la normalización utiliza un mecanismo separado, que aísla los archivos de cada intento mediante la identidad del trabajo y su token. Esto evita que los intentos concurrentes o repetidos compartan accidentalmente el mismo destino físico.

### Validación del contenido audiovisual

La infraestructura incluye `FFprobeMediaContentValidator`, que utiliza el ejecutable externo FFprobe para inspeccionar archivos audiovisuales.

La validación comprueba:

- Que el archivo no esté vacío.
- Que FFprobe pueda inspeccionar su contenido.
- Que el contenedor audiovisual pueda identificarse.
- Que exista al menos una pista de video real.
- Que las pistas de audio sean opcionales.
- Que una imagen adjunta (`attached_pic`), como la portada de un archivo de audio, no se considere una pista de video válida.

El validador admite tanto contenido en memoria como flujos (`validate_stream`). En el segundo caso, copia el contenido a un archivo temporal por bloques de 1 MiB para que FFprobe pueda inspeccionarlo sin cargar el archivo completo en memoria. El archivo temporal se elimina después de la operación, incluso cuando la validación falla.

La ejecución de FFprobe tiene un timeout configurable. Los errores de ejecución, los archivos inválidos y la ausencia de una pista de video producen un error de validación.

Esta validación comprueba la estructura reconocida por FFprobe, pero no garantiza que todos los cuadros del video puedan decodificarse correctamente.

FFprobe es un ejecutable externo y debe estar disponible en el `PATH` del sistema. No se incorpora una dependencia Python para FFmpeg.

El adaptador está implementado y probado. La validación por streaming está integrada en el servicio de ingesta de aplicación y conectada al endpoint HTTP de carga desde dispositivos móviles.

### Normalización audiovisual

La normalización cuenta con modelos de dominio, contratos, perfiles, servicios de aplicación y persistencia de trabajos en SQLite.

Los trabajos mantienen sus estados, leases, vencimientos e informes de conformidad. La recuperación permite volver a reclamar trabajos cuyos leases hayan vencido.

La finalización de un trabajo persiste transaccionalmente su estado, el informe de conformidad, el activo derivado, sus relaciones de derivación y la referencia al archivo físico.

El estado `COMPLETED` representa la finalización técnica de la ejecución y no determina la conformidad del resultado. El informe registra por separado si el resultado es `COMPLIANT`, `NON_COMPLIANT` o `INDETERMINATE`. Los activos derivados y sus informes se conservan también cuando el resultado es `NON_COMPLIANT` o `INDETERMINATE`, con fines de diagnóstico. Solo un informe `COMPLIANT` cumple la condición para que el derivado esté disponible como material normalizado para la segunda etapa.

La habilitación como material normalizado para la segunda etapa no autoriza por sí misma la entrega individual, la composición ni la publicación. Las políticas correspondientes a esas operaciones permanecen pendientes de definición.

El adaptador concreto de `MediaNormalizer` basado en FFmpeg está implementado y probado. Sigue pendiente el worker que tome y procese automáticamente los trabajos. También está pendiente la persistencia de perfiles y sus versiones como entidades independientes.

### Interfaz web y punto de entrada

La aplicación Flask permite:

- Acceder a la página de una mesa.
- Crear una participación para el navegador.
- Detectar una participación vigente y presentar el conflicto.
- Confirmar explícitamente el reemplazo de una participación.
- Conservar el historial de la participación sustituida.
- Impedir que un navegador reemplace la participación de otro.
- Validar las solicitudes POST mediante token CSRF.
- Mantener una referencia de navegador mediante una cookie de sesión.
- Registrar explícitamente autorización o denegación para cada finalidad.
- Visualizar independientemente el estado de entrega individual y publicación.
- Restringir el registro de autorizaciones al navegador propietario de una participación vigente.
- Mostrar el formulario de carga de videos cuando existe una participación vigente y la autorización `INDIVIDUAL_DELIVERY` está concedida.
- Recibir videos mediante `multipart/form-data` en `POST /participaciones/<participation_id>/media`.
- Validar la propiedad del navegador y la vigencia de la participación en el endpoint. La autorización individual y la exclusividad del original se verifican transaccionalmente al reservar y confirmar la ingesta.
- Transferir el contenido por streaming al servicio `MediaIngestionService`, sin cargar el archivo completo en memoria.
- Responder con códigos HTTP específicos ante errores de validación, autorización, conflicto, tamaño y disponibilidad del servicio.
- Ofrecer la finalización de la participación una vez recibido el video.
- Exigir una decisión explícita para `PUBLICATION`, tanto de concesión como de denegación.
- Registrar o actualizar el destino de correo electrónico para la entrega individual futura.
- Mostrar el estado de la decisión de publicación y el correo registrado al completar el flujo.

La finalización registra el destino, pero no envía correos, genera enlaces ni ejecuta la entrega. Los canales Instagram, X y WhatsApp están contemplados en el dominio y la persistencia, pero todavía no están disponibles en la interfaz.

La fábrica `create_app` recibe los repositorios, los servicios, la función activa y la clave de sesión. La aplicación está cubierta por pruebas automatizadas.

El módulo ejecutable `event_media_platform.presentation.web.run`:

- Lee la configuración desde variables de entorno.
- Inicializa SQLite.
- Aprovisiona de forma idempotente la función y sus mesas.
- Construye la aplicación web con los repositorios persistentes.
- Configura el almacenamiento local de archivos.
- Configura el ejecutable externo FFprobe.
- Construye e inyecta `MediaIngestionService` en la aplicación web.
- Construye e inyecta `DeliveryDestinationService` para gestionar los destinos de entrega.
- Inicia el servidor Flask.

Variables de entorno principales:

- `EVENT_MEDIA_FUNCTION_ID`: identificador UUID de la función.
- `EVENT_MEDIA_SHOW_SCRIPT_ID`: identificador del guion del espectáculo.
- `EVENT_MEDIA_SCHEDULED_AT`: fecha y hora ISO 8601 con zona horaria.
- `EVENT_MEDIA_SECRET_KEY`: clave secreta para firmar las sesiones.
- `EVENT_MEDIA_DATABASE_PATH`: ruta de la base SQLite; por defecto `instance/event-media.sqlite3`.
- `EVENT_MEDIA_STORAGE_PATH`: directorio de almacenamiento de los videos; por defecto `instance/media`.
- `EVENT_MEDIA_FFPROBE_EXECUTABLE`: ejecutable de FFprobe; por defecto `ffprobe`.
- `EVENT_MEDIA_TABLE_REFERENCES`: referencias de mesas separadas por comas; por defecto `Mesa 1,Mesa 2`.
- `EVENT_MEDIA_HOST`: dirección de escucha; por defecto `0.0.0.0`.
- `EVENT_MEDIA_PORT`: puerto HTTP; por defecto `5000`.
- `EVENT_MEDIA_SECURE_COOKIE`: habilita el atributo Secure de la cookie; debe activarse cuando la aplicación se sirve mediante HTTPS.
- `EVENT_MEDIA_DEBUG`: activa o desactiva el modo de depuración.

La clave secreta y el identificador de función deben mantenerse estables entre reinicios de una misma función. La base SQLite local se almacena en `instance/`, directorio excluido del control de versiones.

### Verificación funcional en dispositivos móviles

Se realizaron pruebas funcionales desde dos teléfonos y dos mesas diferentes. Se verificó el acceso tanto desde la misma red Wi-Fi local como mediante datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal.

Se verificó la captura directa desde la cámara del teléfono. También se utilizó un video previamente grabado como recurso adicional de prueba de ingesta. El uso de un archivo pregrabado durante las pruebas no implica que deba ofrecerse esa opción en la interfaz del espectador.

Se verificaron:

- El acceso a las páginas de ambas mesas.
- El registro y la persistencia de participaciones.
- La detección de participaciones vigentes.
- El aislamiento entre dispositivos y mesas.
- El registro de autorizaciones desde un teléfono.
- La independencia entre `INDIVIDUAL_DELIVERY` y `PUBLICATION`.
- La secuencia de concesión, denegación y nueva concesión para una misma finalidad.
- La persistencia de las decisiones en SQLite.
- La recuperación de los estados vigentes después de recargar la página.

El detalle de la prueba de autorizaciones se encuentra en `docs/verification/mobile-authorization-flow.md`.
La prueba integral de ingesta y reemplazo desde un dispositivo móvil se documenta en `docs/verification/mobile-ingestion-flow.md`.

Ninguna de las dos pruebas incluyó el uso de códigos QR físicos. La prueba integral posterior verificó el reemplazo de participaciones, pero ninguna de las pruebas constituye una evaluación jurídica del mecanismo de consentimiento.

### Códigos QR

El criterio funcional está definido: el QR identifica la mesa, no la función. El servidor determina la función activa al iniciar la participación, lo que permite reutilizar el mismo QR entre funciones.

La generación, administración e impresión de los códigos QR todavía no están implementadas ni verificadas.

## Dependencias e instalación

La aplicación utiliza Flask como dependencia de ejecución. Las dependencias de desarrollo se encuentran en `requirements-dev.txt`.

En un entorno virtual de Python:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

FFprobe debe instalarse por separado y estar disponible en el `PATH` del sistema, o indicarse mediante `EVENT_MEDIA_FFPROBE_EXECUTABLE`. El proceso debe tener permisos de lectura y escritura sobre el directorio configurado mediante `EVENT_MEDIA_STORAGE_PATH`.

## Verificación automatizada

Última ejecución informada de la suite automatizada: **472 pruebas aprobadas y 40 subtests aprobados**.

Para ejecutar las pruebas desde la raíz del repositorio:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

### Verificación real de FFprobe

Se realizaron pruebas de integración con el ejecutable FFprobe sobre archivos de prueba reales.

Resultados verificados:

- Video MP4 con audio: aceptado.
- Video MP4 sin audio: aceptado.
- Archivo MP3 con imagen de portada, pero sin video: rechazado.
- Archivo MP4 corrupto: rechazado.

Resultado: **4 de 4 casos correctos**.

## Próximas tareas

### Operación

1. Definir e implementar una operación controlada de limpieza y reinicio de datos de prueba. Su alcance debe contemplar participaciones, autorizaciones y revocaciones, activos audiovisuales, trabajos de normalización y archivos físicos asociados. También debe definirse qué configuración se conserva.
2. Implementar la generación, administración e impresión de códigos QR físicos.

### Interfaz móvil

3. Revisar la experiencia de captura en teléfonos: centrar la vista previa, ajustar su tamaño y posición a la pantalla y mejorar la accesibilidad de los botones.
4. Ocultar o deshabilitar en la interfaz del espectador la selección de videos pregrabados, priorizando la captura directa desde la cámara. Se conserva el soporte interno de ingesta de archivos para pruebas e integraciones.

### Ingesta y entrega

5. Incorporar validación de formato de correo electrónico en el servidor y cobertura HTTP para el camino exitoso de finalización y el rechazo de direcciones inválidas.
6. Implementar el envío efectivo del enlace individual por correo electrónico.

### Infraestructura de procesamiento audiovisual

7. Implementar la persistencia de perfiles de normalización y sus versiones.
8. Implementar la infraestructura de workers que coordine la ejecución automática de los trabajos de normalización.

### Producción audiovisual

9. Definir la política que habilita los activos derivados para entrega, composición y publicación.
10. Implementar la sincronización audiovisual y la composición de producciones individuales.
