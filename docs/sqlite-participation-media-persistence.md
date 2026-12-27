# Persistencia SQLite de asociaciones entre participaciones y activos

## Alcance

La persistencia implementa la relación muchos a muchos (N:M) entre
`Participation` y `MediaAsset`.

Una participación puede tener asociados varios activos audiovisuales.
Un mismo activo puede estar asociado a varias participaciones.

La relación se representa mediante una tabla asociativa. No introduce
una entidad adicional en el modelo de dominio ni limita la reutilización
de activos.

La implementación se encuentra en
`sqlite_participation_media_repository.py`, mediante la clase
`SQLiteParticipationMediaRepository`.

## Esquema

### `participation_media_assets`

| Columna | Tipo SQLite | Restricción |
|---|---|---|
| `participation_id` | TEXT | FK a `participations(id)` |
| `media_asset_id` | TEXT | FK a `media_assets(id)` |

La clave primaria está formada por ambas columnas:

`(participation_id, media_asset_id)`.

Esto impide registrar dos veces la misma asociación, pero permite que
un activo esté asociado a distintas participaciones y que una
participación tenga distintos activos.

Ambas claves foráneas utilizan `ON DELETE CASCADE`:

- Al eliminar una participación, se eliminan sus asociaciones, pero
  no los activos asociados.
- Al eliminar un activo, se eliminan sus asociaciones, pero no las
  participaciones.

Un índice sobre `media_asset_id` permite localizar las participaciones
asociadas a un activo.

## Operaciones del repositorio

### Asociación

`associate(participation_id, media_asset_id)`:

- Requiere identificadores de tipo `UUID`.
- Inserta la asociación entre los registros existentes.
- Es idempotente: repetir una asociación existente no produce
  duplicados ni errores.
- Las claves foráneas impiden asociar identificadores inexistentes.

La operación no evalúa si la participación está vigente. La asociación
es un vínculo de persistencia y puede conservarse para participaciones
históricas.

### Desasociación

`dissociate(participation_id, media_asset_id)`:

- Requiere identificadores de tipo `UUID`.
- Elimina la asociación indicada.
- No produce error si la asociación no existe.
- No elimina la participación ni el activo.

## Integridad

La clave primaria compuesta garantiza la unicidad de cada vínculo.
Las claves foráneas garantizan la existencia de ambos extremos y
establecen la eliminación en cascada de las asociaciones.

La conexión SQLite utiliza la configuración común de la infraestructura,
incluida la habilitación de claves foráneas.

La tabla se crea durante la inicialización del esquema mediante
`CREATE TABLE IF NOT EXISTS`.

## Verificación

La cobertura automatizada comprueba:

- Asociación entre una participación y un activo existentes.
- Rechazo de participaciones inexistentes.
- Rechazo de activos inexistentes.
- Idempotencia de la asociación.
- Un activo asociado a múltiples participaciones.
- Una participación asociada a múltiples activos.
- Eliminación de asociaciones existentes.
- Desasociación idempotente.
- Eliminación en cascada al borrar una participación.
- Eliminación en cascada al borrar un activo.
- Validación de tipos de los identificadores.