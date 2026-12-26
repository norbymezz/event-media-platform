# Event Media Platform

Plataforma modular para capturar, sincronizar, componer y distribuir
contenido audiovisual generado por espectadores en eventos en vivo.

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

Modelo conceptual y lógico definidos, con contratos iniciales implementados.

### Funcionalidades implementadas

- Creación de participaciones.
- Registro y consulta de autorizaciones por finalidad.
- Ingesta de videos previamente grabados y aportados por espectadores.
- Validación del contenido antes de su almacenamiento.
- Conservación del archivo original.
- Registro de `MEDIA_ASSET` con procedencia `SPECTATOR_UPLOAD`.
- Asociación del activo con su participación.
- Compensación ante fallos durante la ingesta.

La ingesta requiere autorización vigente para `INDIVIDUAL_DELIVERY`.

### Verificación

Suite automatizada: 60 pruebas aprobadas.

### Próxima etapa

Interfaz web para iniciar una participación mediante QR y cargar un video desde un dispositivo móvil.
