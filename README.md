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
- Normalización y validación audiovisual mediante perfiles identificados y versionados.

### Autorizaciones

Se contemplan dos finalidades independientes:

- `INDIVIDUAL_DELIVERY`: permite procesar y entregar el video individualmente.
- `PUBLICATION`: permite utilizar el contenido en publicaciones públicas.

La autorización para una finalidad no implica autorización para la otra. Una denegación posterior prevalece sobre una concesión anterior para la misma finalidad.

La interfaz web permite registrar ambas decisiones mediante acciones independientes de autorización y denegación. La ausencia de una decisión se distingue de una denegación expresa. Cada decisión queda registrada en el historial y la última prevalece para su finalidad.

Las decisiones se vinculan exclusivamente con la participación correspondiente. Al reemplazar una participación, las autorizaciones anteriores permanecen en su historial y no se transfieren a la nueva.

La ingesta requiere autorización vigente para `INDIVIDUAL_DELIVERY` y una participación que continúe vigente. El servicio de aplicación admite la recepción mediante un flujo reposicionable (`ingest_stream`), además de conservar la interfaz compatible para contenido recibido como `bytes`.

### Persistencia SQLite

La infraestructura SQLite implementa persistencia para:

- Funciones.
- Mesas y su habilitación por función.
- Participaciones y sus reemplazos.
- Autorizaciones e historial de decisiones.
- Activos audiovisuales y relaciones ordenadas de derivación.
- Asociaciones N:M entre participaciones y activos audiovisuales.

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

La operación `retrieve` devuelve actualmente el contenido completo como `bytes`. Una futura operación HTTP de descarga deberá transmitir el contenido por bloques para evitar consumos de memoria proporcionales al tamaño del archivo.

El almacenamiento físico está integrado en el flujo web de ingesta. Los archivos recibidos se validan y almacenan mediante el servicio de aplicación, conservando el archivo original.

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
- Validar la propiedad del navegador, la vigencia de la participación y la autorización individual antes de aceptar el archivo.
- Transferir el contenido por streaming al servicio `MediaIngestionService`, sin cargar el archivo completo en memoria.
- Responder con códigos HTTP específicos ante errores de validación, autorización, conflicto, tamaño y disponibilidad del servicio.

La fábrica `create_app` recibe los repositorios, la función activa y la clave de sesión. La aplicación está cubierta por pruebas automatizadas.

El módulo ejecutable `event_media_platform.presentation.web.run`:

- Lee la configuración desde variables de entorno.
- Inicializa SQLite.
- Aprovisiona de forma idempotente la función y sus mesas.
- Construye la aplicación web con los repositorios persistentes.
- Configura el almacenamiento local de archivos.
- Configura el ejecutable externo FFprobe.
- Construye e inyecta `MediaIngestionService` en la aplicación web.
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

Se realizaron pruebas funcionales desde dos teléfonos y dos mesas diferentes, conectados a la misma red local.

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

La prueba no incluyó el uso de códigos QR físicos. Tampoco constituye una validación definitiva de la experiencia de reemplazo de participaciones ni una evaluación jurídica del mecanismo de consentimiento.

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

Última ejecución registrada de la suite automatizada: **323 pruebas aprobadas y 31 subtests aprobados**.

Para ejecutar las pruebas desde la raíz del repositorio:

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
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

1. Verificar la transferencia real de videos desde dispositivos móviles, su integridad y su asociación con las participaciones.
2. Revisar la presentación y el orden del conflicto de participación y las opciones de autorización en la interfaz.
3. Definir e implementar una operación local de reinicio del entorno de demostración, protegida contra su ejecución accidental y que conserve la configuración de funciones y mesas.
4. Implementar la generación y validación de códigos QR físicos.

El reinicio del entorno de demostración todavía no está implementado. Su alcance previsto es eliminar los datos de participaciones y autorizaciones de prueba, conservando la función y las mesas configuradas.
