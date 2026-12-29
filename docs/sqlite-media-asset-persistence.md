# Persistencia SQLite de activos audiovisuales

## Alcance

La persistencia implementa el almacenamiento de las entidades `MediaAsset`
y de sus relaciones recursivas de derivación.

Esta implementación conserva la identidad de cada activo, sus metadatos
técnicos, el orden de los activos de origen y, cuando corresponde, la
referencia al archivo físico asociado.

El almacenamiento físico de los archivos originales no está integrado
en este repositorio. Los archivos derivados de la normalización se
almacenan mediante un mecanismo separado, que aísla cada intento de
ejecución.

Los informes de conformidad se persisten como parte de los trabajos de
normalización, no en la tabla `media_assets`. El registro del activo
derivado y sus relaciones se realiza al completar el trabajo, sin
condicionar esa persistencia al resultado de conformidad.

No implementa todavía:

- La persistencia de perfiles de normalización y sus versiones como
  entidades independientes.
- La coordinación entre la eliminación de un activo y la eliminación
  de su archivo físico.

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
| `storage_key` | TEXT | Nullable; referencia al archivo físico; índice único parcial |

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
4. Inserta el activo, incluidos sus metadatos técnicos y los identificadores
   y versiones de perfil de normalización, cuando existen.
5. Inserta sus relaciones de derivación conservando el orden de la tupla
   `derived_from`.
6. Confirma la transacción.

Esta operación no registra `storage_key`. La asociación de esa referencia
con un activo derivado se realiza mediante el repositorio de trabajos de
normalización al completar el trabajo.

Si falla cualquiera de las inserciones, se revierte la transacción.
No queda un activo parcialmente registrado.

Todos los activos de origen deben existir previamente.

### Consulta

`get(media_asset_id)`:

- Valida que el identificador sea un UUID.
- Recupera el activo por UUID.
- Consulta sus relaciones de derivación ordenadas por `position`.
- Reconstruye los metadatos técnicos desde JSON.
- Reconstruye la entidad mediante `media_asset_from_dict`.
- No incorpora `storage_key` a la entidad de dominio; esa referencia se
  consulta mediante `get_storage_key()`.
- Devuelve `None` cuando el identificador no existe.

`get_storage_key(media_asset_id)`:

- Valida que el identificador sea un UUID.
- Recupera la referencia física almacenada en `media_assets.storage_key`.
- Devuelve `None` si el activo no existe o no tiene una referencia
  registrada.

### Eliminación

`delete(media_asset_id)`:

- Valida que el identificador sea un UUID.
- Elimina el activo si existe.
- No produce error si el identificador no existe.
- Las relaciones en las que el activo aparece como derivado se eliminan
  mediante `ON DELETE CASCADE`.
- SQLite rechaza la eliminación si el activo todavía es utilizado como
  origen por otros activos, mediante `ON DELETE RESTRICT`.
- No elimina el archivo físico asociado ni coordina su eliminación
  con el almacenamiento.

La eliminación coordinada de registros y archivos físicos queda pendiente.

## Integridad y transacciones

Las conexiones habilitan las claves foráneas de SQLite.

La inserción del activo y sus derivaciones se ejecuta dentro de una única
transacción. Las restricciones de integridad referencial complementan
las validaciones realizadas por el dominio.

La inicialización del esquema utiliza `CREATE TABLE IF NOT EXISTS`
y aplica una migración para incorporar `storage_key` a bases existentes
cuando la columna todavía no está presente. También crea el índice único
parcial sobre los valores no nulos de `storage_key`. Estas operaciones
pueden ejecutarse repetidamente sin recrear ni eliminar las tablas
existentes.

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
