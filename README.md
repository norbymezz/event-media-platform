# Event Media Platform

Plataforma modular para capturar, sincronizar, componer y distribuir contenido audiovisual generado por espectadores en eventos en vivo.

## Principios

- Separación entre dominio, infraestructura y tecnología.
- Contratos explícitos y versionados.
- Trazabilidad de los medios originales y derivados.
- Procesamiento desacoplado de la captura.
- Evolución incremental sin acoplar el dominio a proveedores.

## Estructura

- `contracts/`: contratos de datos e interfaces.
- `docs/`: documentación del dominio y decisiones de diseño.
- `src/`: implementación.
- `tests/`: pruebas automatizadas.

## Estado

Modelo conceptual y lógico definidos, con contratos e implementación inicial de los principales servicios de aplicación.

### Funcionalidades implementadas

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

La ingesta requiere autorización vigente para `INDIVIDUAL_DELIVERY` y una participación que continúe vigente.

### Alcance de la persistencia

Los contratos de repositorio definen las operaciones necesarias para garantizar la exclusividad de participaciones vigentes y el reemplazo atómico. La implementación concreta de persistencia y la verificación de concurrencia real todavía están pendientes.

### Verificación

Suite automatizada: **174 pruebas aprobadas**.

### Próxima etapa

Interfaz web para iniciar una participación mediante QR y cargar un video desde un dispositivo móvil.
