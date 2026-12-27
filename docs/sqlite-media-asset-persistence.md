# Persistencia SQLite de activos audiovisuales

## Alcance

La persistencia implementa el almacenamiento de las entidades `MediaAsset`
y de sus relaciones recursivas de derivación.

Esta implementación conserva la identidad de cada activo, sus metadatos
técnicos y el orden de los activos de origen.

No implementa todavía:

- El almacenamiento físico de los archivos audiovisuales.
- La persistencia de perfiles de normalización.
- La persistencia de informes de conformidad.
- El registro automático de activos derivados a partir de resultados
  conformes de normalización.

La asociación entre activos y participaciones se implementa mediante
la tabla `participation_media_assets`. Su esquema y comportamiento se
documentan en `sqlite-participation-media-persistence.md`.

## Esquema
### `media_assets`

Almacena la identidad y los atributos principales de cada activo.

| Columna | Tipo SQLite | Restricción |
|---|---|---|
| `id` | TEXT | Clave primaria; UUID |
| `provenance` | TEXT | Obligatorio y no vacío |
| `created_at` | TEXT | Obligatorio; timestamp ISO 8601 |
| `technical_metadata_json` | TEXT | JSON nullable |
| `normalization_profile_id` | TEXT | Nullable |
| `normalization_profile_version` | TEXT | Nullable |

Los identificadores de perfiles de normalización deben estar informados
conjuntamente o ser ambos nulos.

Los metadatos técnicos se serializan como JSON mediante las funciones
de serialización del dominio. La ausencia de metadatos se representa
mediante SQL `NULL`.

### `media_asset_derivations`

Representa las relaciones entre un activo y sus activos de origen.

| Columna | Tipo SQLite | Restricción |
|---|---|---|
| `media_asset_id` | TEXT | FK a `media_assets(id)` |
| `source_media_asset_id` | TEXT | FK a `media_assets(id)` |
| `position` | INTEGER | Obligatorio; mayor o igual que cero |

La clave primaria está formada por `media_asset_id` y
`source_media_asset_id`.

La combinación `media_asset_id` y `position` también es única.
Esto impide repetir posiciones dentro de las relaciones de un mismo activo.

La restricción de clave foránea impide registrar derivaciones hacia activos
inexistentes. Un activo tampoco puede derivar de sí mismo.

El índice sobre `source_media_asset_id` permite localizar los activos
que utilizan otro activo como origen.

## Operaciones del repositorio

La implementación se encuentra en
`sqlite_media_asset_repository.py`, mediante la clase
`SQLiteMediaAssetRepository`.

### Alta

`add(media_asset)`:

1. Comprueba que el argumento sea una instancia de `MediaAsset`.
2. Serializa la entidad utilizando las funciones existentes del dominio.
3. Inicia una transacción `BEGIN IMMEDIATE`.
4. Inserta el activo.
5. Inserta sus relaciones de derivación conservando el orden de la tupla
   `derived_from`.
6. Confirma la transacción.

Si falla cualquiera de las inserciones, se revierte la transacción.
No queda un activo parcialmente registrado.

Todos los activos de origen deben existir previamente.

### Consulta

`get(media_asset_id)`:

- Recupera el activo por UUID.
- Consulta sus relaciones de derivación ordenadas por `position`.
- Reconstruye los metadatos técnicos desde JSON.
- Reconstruye la entidad mediante `media_asset_from_dict`.
- Devuelve `None` cuando el identificador no existe.

### Eliminación

`delete(media_asset_id)`:

- Elimina el activo si existe.
- No produce error si el identificador no existe.
- Las relaciones en las que el activo aparece como derivado se eliminan
  mediante `ON DELETE CASCADE`.
- SQLite rechaza la eliminación si el activo todavía es utilizado como
  origen por otros activos, mediante `ON DELETE RESTRICT`.

## Integridad y transacciones

Las conexiones habilitan las claves foráneas de SQLite.

La inserción del activo y sus derivaciones se ejecuta dentro de una única
transacción. Las restricciones de integridad referencial complementan
las validaciones realizadas por el dominio.

La inicialización del esquema utiliza `CREATE TABLE IF NOT EXISTS`,
por lo que puede ejecutarse repetidamente sin recrear ni eliminar
las tablas existentes.

## Verificación

La cobertura automatizada del repositorio comprueba:

- Alta y consulta sin metadatos técnicos.
- Reconstrucción de metadatos de video y audio.
- Conservación del orden de las derivaciones.
- Consulta de identificadores inexistentes.
- Eliminación y cascada de relaciones dependientes.
- Rechazo de fuentes inexistentes y rollback de la inserción.
- Rechazo de la eliminación de activos que siguen siendo utilizados
  como fuentes.
- Rechazo de identificadores duplicados.
- Validación de tipos de argumentos.

La prueba de inicialización de SQLite comprueba también la existencia
de `media_assets` y `media_asset_derivations`.
