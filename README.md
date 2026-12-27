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
- `docs/`: documentación del dominio y decisiones de diseño.
- `src/`: implementación de la plataforma.
- `tests/`: pruebas automatizadas.

## Estado de implementación

El modelo conceptual y lógico, los contratos y varios servicios de aplicación están implementados. La infraestructura SQLite cubre actualmente funciones, mesas y participaciones. También existe una aplicación web Flask y un punto de entrada ejecutable para iniciar el flujo de participación desde dispositivos conectados a la red.

### Funcionalidades de dominio y aplicación

- Creación y consulta de participaciones.
- Identificación del origen de una participación mediante la combinación de referencia de navegador, función y mesa.
- Detección de participaciones vigentes para un mismo origen.
- Detección explícita de conflictos cuando ya existe una participación vigente.
- Reemplazo de participaciones, conservando el registro histórico de la anterior.
- Definición contractual de operaciones atómicas para creación condicional y reemplazo de participaciones.
- Registro y consulta de autorizaciones independientes por finalidad.
- Aplicación de la última decisión registrada para cada finalidad.
- Bloqueo de nuevas autorizaciones y operaciones de ingesta para participaciones sustituidas.
- Ingesta de videos previamente grabados y aportados por espectadores.
- Validación del contenido antes de su almacenamiento.
- Conservación del archivo original.
- Registro de `MEDIA_ASSET` con procedencia `SPECTATOR_UPLOAD`.
- Asociación del activo con su participación.
- Compensación ante fallos durante la ingesta.
- Normalización y validación audiovisual mediante perfiles identificados y versionados.

### Autorizaciones

Se contemplan dos finalidades independientes:

- `INDIVIDUAL_DELIVERY`: permite procesar y entregar el video individualmente.
- `PUBLICATION`: permite utilizar el contenido en publicaciones públicas.

La autorización para una finalidad no implica autorización para la otra. Una denegación posterior prevalece sobre una concesión anterior para la misma finalidad.

La interfaz web permite registrar ambas decisiones de forma explícita mediante acciones independientes de autorización y denegación. La ausencia de una decisión se distingue de una denegación expresa. Cada nueva decisión queda registrada y la última prevalece para su finalidad.

Las decisiones se vinculan exclusivamente con la participación correspondiente. Al reemplazar una participación, las autorizaciones anteriores permanecen en su historial y no se transfieren a la nueva.

La ingesta requiere autorización vigente para `INDIVIDUAL_DELIVERY` y una participación que continúe vigente.

### Persistencia SQLite

Se encuentra implementada una primera infraestructura SQLite para funciones, mesas y participaciones.

Incluye:

- Esquema e integridad referencial mediante claves foráneas.
- Provisión transaccional e idempotente de funciones y mesas.
- Normalización de horarios a UTC.
- Conservación del estado de habilitación de las mesas en provisiones repetidas.
- Exclusividad de una participación vigente por origen.
- Creación condicional de participaciones.
- Reemplazo atómico, conservando el historial.
- Configuración uniforme de conexiones y timeout.

La persistencia concreta de otras entidades todavía no está implementada. La verificación mediante pruebas de concurrencia real sigue pendiente.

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
- Registro explícito de autorización o denegación para cada finalidad.
- Visualización independiente del estado de entrega individual y publicación.
- Restricción del registro de autorizaciones al navegador propietario de una participación vigente.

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

La aplicación se ejecutó y probó en una red local desde dos teléfonos y dos mesas diferentes. Se verificaron:

- El acceso a las páginas de ambas mesas.
- El registro de participaciones.
- La persistencia de las participaciones entre recargas.
- La detección de participaciones vigentes.
- El reemplazo explícito de una participación anterior.
- La independencia entre las participaciones de ambos dispositivos y mesas.

Estas pruebas funcionales no sustituyen las pruebas de concurrencia real ni verifican todavía el uso de códigos QR físicos.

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

## Verificación

Última ejecución de la suite automatizada: **222 tests aprobados**.

Para ejecutar las pruebas desde la raíz del repositorio:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

## Demostración funcional realizada

La demostración comprobó:

- Una instancia del servidor con una función activa.
- Dos mesas independientes.
- Dos dispositivos móviles reales.
- Acceso desde la red local.
- Registro de una participación por navegador y mesa.
- Persistencia de la participación al recargar la página.
- Detección de una participación vigente al intentar iniciar otra.
- Reemplazo explícito de la participación anterior.
- Independencia entre las participaciones de los dos dispositivos.

El QR permanente por mesa forma parte del criterio de diseño, pero todavía no se generó ni se probó físicamente.

## Próxima etapa

Integrar el flujo de autorizaciones con la interfaz web y el consentimiento del espectador, manteniendo separadas las finalidades `INDIVIDUAL_DELIVERY` y `PUBLICATION`. Después, avanzar con la entrega individual, las reglas de publicación y la generación y validación de los códigos QR. Las pruebas de concurrencia real deberán incorporarse como parte de la validación de la persistencia.
