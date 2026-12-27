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

El modelo conceptual y lógico, los contratos y varios servicios de aplicación están implementados. La infraestructura SQLite cubre actualmente funciones, mesas y participaciones. También existe una primera interfaz web Flask para iniciar y reemplazar participaciones.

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
- `PUBLICATION`: permite utilizar el contenido en publicaciones páblicas.

La autorización para una finalidad no implica autorización para la otra. Una denegación posterior prevalece sobre una concesión anterior para la misma finalidad.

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

### Interfaz web

La aplicación Flask permite:

- Acceder a la página de una mesa.
- Crear una participación para el navegador.
- Detectar una participación vigente y presentar el conflicto.
- Confirmar explícitamente el reemplazo de una participación.
- Conservar el historial de la participación sustituida.
- Impedir que un navegador reemplace la participación de otro.
- Validar las solicitudes POST mediante token CSRF.
- Mantener una referencia de navegador mediante una cookie de sesión.

La fábrica `create_app` recibe los repositorios, la función activa y la clave de sesión. La aplicación está cubierta por pruebas automatizadas.

Todavía no existe un punto de entrada ejecutable que inicialice la base de datos, aprovisione la función y las mesas y arranque el servidor. Tampoco está implementada la generación de códigos QR ni se han realizado pruebas con dispositivos móviles reales.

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

Última ejecución de la suite automatizada: **216 tests aprobados y 25 subtests aprobados**.

## Demostración inicial prevista

La primera demostración funcional comprende:

- Una función activa.
- Dos mesas.
- Un código QR permanente por mesa.
- Dos dispositivos móviles reales.

El QR identifica la mesa, no la función. La función activa se determina en el servidor al iniciar la participación. Este criterio permite reutilizar los códigos QR entre funciones.

## Próxima etapa

Completar el punto de entrada ejecutable de Flask: configuración de SQLite, provisión inicial idempotente de la función y sus mesas, construcción de la aplicación y arranque del servidor. Después se incorporarán los códigos QR y se validará el flujo desde dispositivos móviles reales.
