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

La ingesta requiere autorización vigente para `INDIVIDUAL_DELIVERY` y una participación que continúe vigente.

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

La persistencia de activos audiovisuales, sus relaciones de derivación y su asociación N:M con participaciones está implementada. El almacenamiento físico de archivos y la persistencia de resultados de normalización todavía están pendientes.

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

La fábrica `create_app` recibe los repositorios, la función activa y la clave de sesión. La aplicación está cubierta por pruebas automatizadas.

El módulo ejecutable `event_media_platform.presentation.web.run`:

- Lee la configuración desde variables de entorno.
- Inicializa SQLite.
- Aprovisiona de forma idempotente la función y sus mesas.
- Construye la aplicación web con los repositorios persistentes.
- Inicia el servidor Flask.

Variables de entorno principales:

- `EVENT_MEDIA_FUNCTION_ID`: identificador UUID de la función.
- `EVENT_MEDIA_SHOW_SCRIPT_ID`: identificador del guion del espectáculo.
- `EVENT_MEDIA_SCHEDULED_AT`: fecha y hora ISO 8601 con zona horaria.
- `EVENT_MEDIA_SECRET_KEY`: clave secreta para firmar las sesiones.
- `EVENT_MEDIA_DATABASE_PATH`: ruta de la base SQLite; por defecto `instance/event-media.sqlite3`.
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

## Verificación automatizada

Última ejecución registrada de la suite automatizada: **271 pruebas aprobadas**.

Para ejecutar las pruebas desde la raíz del repositorio:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

## Próximas tareas

1. Revisar la presentación y el orden del conflicto de participación y las opciones de autorización en la interfaz.
2. Definir e implementar una operación local de reinicio del entorno de demostración, protegida contra su ejecución accidental y que conserve la configuración de funciones y mesas.
3. Implementar la generación y validación de códigos QR físicos.
4. Continuar con la integración de ingesta audiovisual y las etapas posteriores de producción y entrega individual.

El reinicio del entorno de demostración todavía no está implementado. Su alcance previsto es eliminar los datos de participaciones y autorizaciones de prueba, conservando la función y las mesas configuradas.
