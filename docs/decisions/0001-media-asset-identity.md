# ADR 0001: Identidad y procedencia de MEDIA_ASSET

- **Estado:** Aceptado
- **Fecha:** 2026-12-25

## Contexto

La plataforma recibe archivos audiovisuales de distintas fuentes y también genera nuevos archivos durante el procesamiento.

Un mismo contenido puede existir en distintos archivos físicos: original, normalizado, comprimido o renderizado.

## Decisiones

1. Cada archivo físico constituye un `MEDIA_ASSET` independiente.
2. Cada activo tiene un identificador propio.
3. La procedencia se registra al incorporar el archivo al sistema.
4. Los activos derivados mantienen referencias a sus activos de origen.
5. Los medios originales y los generados comparten el mismo modelo de entidad.

## Procedencias iniciales

- `SPECTATOR_UPLOAD`: archivo aportado por un espectador.
- `SHOW_RECORDING`: grabación del espectáculo.
- `CONSOLE_AUDIO`: audio proveniente de la consola.
- `SYSTEM_GENERATED`: archivo generado por la plataforma.

La lista es inicial y podrá ampliarse según las fuentes que incorpore el sistema.

## Consecuencias

Se conserva la identidad de cada archivo y se puede reconstruir su procedencia sin confundir archivos diferentes que representen el mismo contenido audiovisual.

La relación de derivación permite mantener trazabilidad entre originales, archivos intermedios y resultados.

## Aspectos pendientes

- Definir si la procedencia será un catálogo extensible o un conjunto cerrado.
- Definir cómo se identifican y validan los archivos almacenados.
- Precisar las reglas de integridad de las relaciones de derivación.