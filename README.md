# Event Media Platform

Plataforma modular para capturar, sincronizar, componer y distribuir contenido audiovisual generado por espectadores en eventos en vivo.

El proyecto se desarrolla inicialmente para el espectáculo de tango **El Querandí**, con una arquitectura reutilizable para otros eventos.

## Principios

- Separación entre dominio, aplicación, infraestructura y presentación.
- Contratos explícitos y versionados.
- Trazabilidad de los medios originales y derivados.
- Procesamiento desacoplado de la captura.
- Evolución incremental sin acoplar el dominio a proveedores.
- Diseño con visión de futuro e implementación ajustada a las necesidades presentes.

## Estructura

- `contracts/`: contratos de datos e interfaces.
- `docs/`: documentación técnica, decisiones y verificaciones.
- `src/`: implementación de la plataforma.
- `tests/`: pruebas automatizadas.

## Instalación

Requiere Python y FFprobe. Este último debe instalarse por separado y estar disponible en el `PATH` del sistema.

Para preparar el entorno Python:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

La configuración de ejecución, las variables de entorno y los procedimientos de verificación se documentan en [Pruebas y operación local](docs/operations/local-testing.md).

## Documentación

### Estado y arquitectura

- [Estado del proyecto](docs/project-status.md)
- [Descripción general del sistema](docs/system-overview.md)
- [Modelo de dominio](docs/domain-model.md)
- [Modelo lógico](docs/logical-model.md)
- [Persistencia SQLite](docs/sqlite-persistence.md)

### Decisiones técnicas

- [Identidad de los activos audiovisuales](docs/decisions/0001-media-asset-identity.md)

### Operación

- [Pruebas y operación local](docs/operations/local-testing.md)
- [Restablecimiento de participaciones de prueba](docs/operations/reset-test-participations.md)

### Verificaciones

- [Flujo móvil de autorizaciones](docs/verification/mobile-authorization-flow.md)
- [Flujo móvil de ingesta](docs/verification/mobile-ingestion-flow.md)

## Pruebas automatizadas

Desde la raíz del repositorio:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

El estado y los resultados de las verificaciones se mantienen en [Estado del proyecto](docs/project-status.md).