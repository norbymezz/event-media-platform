# Persistencia SQLite de trabajos de normalización audiovisual

## Alcance

`SQLiteMediaNormalizationJobRepository` implementa la persistencia de los trabajos de normalización audiovisual mediante SQLite.

El repositorio administra la identidad del trabajo, sus estados, los intentos de ejecución, los leases, los informes de conformidad y la asociación transaccional con los activos derivados.

No ejecuta la normalización audiovisual ni administra un worker.

## Identidad y restricciones

Cada trabajo se identifica mediante:

- Activo audiovisual original.
- Identificador del perfil de normalización.
- Versión del perfil.

La combinación de estos tres valores es única. La creación utiliza `create_if_absent`, por lo que una solicitud repetida recupera el trabajo existente en lugar de crear otro.

Cada trabajo reserva un identificador único para el activo derivado. Este identificador debe ser diferente del correspondiente al original.

La tabla establece además:

- Clave primaria para el identificador del trabajo.
- Integridad referencial del activo original, con `ON DELETE RESTRICT`.
- Estados limitados a `PENDING`, `PROCESSING`, `FAILED` y `COMPLETED`.
- Contador de intentos no negativo.
- Restricciones de consistencia entre estado, fechas, lease, informe y motivo de fallo.
- Índices para consultar estados y vencimientos de leases.

## Operaciones del repositorio

### Creación

`create_if_absent` inserta el trabajo si no existe otro con la misma identidad. La operación se ejecuta dentro de una transacción SQLite.

### Reclamación

`claim` permite reclamar trabajos:

- `PENDING`.
- `FAILED`.
- `PROCESSING` cuyo lease haya vencido.

La operación es transaccional y atómica. Al reclamar un trabajo:

- Cambia su estado a `PROCESSING`.
- Incrementa el contador de intentos.
- Registra el inicio del intento.
- Asigna un nuevo token de lease y su vencimiento.
- Limpia los datos de finalización, fallo e informe del intento anterior.

Un trabajo con un lease vigente no puede reclamarse.

### Finalización

`complete` exige que el trabajo continúe en estado `PROCESSING`, que el token coincida con el vigente y que el lease no haya vencido.

También verifica la identidad del activo derivado, sus fuentes y la correspondencia del perfil y versión con el trabajo.

En una única transacción persiste:

1. El estado `COMPLETED` y las fechas de finalización.
2. El informe de conformidad serializado.
3. El activo audiovisual derivado.
4. Sus relaciones de derivación.
5. La referencia `storage_key` al archivo físico.
La persistencia del activo derivado no depende de que el informe resulte conforme: también se registra cuando la conformidad es `NON_COMPLIANT` o `INDETERMINATE`.

Si las verificaciones de concurrencia no se cumplen, la operación devuelve `False`. Los errores de integridad o persistencia provocan el rollback de la transacción.

### Registro de fallos

`fail` registra el estado `FAILED`, la fecha de finalización y el motivo del fallo.

La operación requiere que el trabajo esté en procesamiento, que el token coincida y que el lease siga vigente. Al finalizar, libera el lease y elimina cualquier informe anterior.

### Consultas

El repositorio permite recuperar trabajos mediante:

- `get`: identificador del trabajo.
- `get_by_identity`: activo original, perfil y versión.

## Concurrencia y recuperación

Las operaciones que modifican el estado utilizan `BEGIN IMMEDIATE` para serializar las escrituras y evitar reclamaciones concurrentes incompatibles.

El token de lease identifica al intento autorizado para completar o registrar el fallo. Un intento anterior no puede modificar un trabajo después de que otro intento lo haya reclamado con un token diferente.

Los trabajos cuyo lease venció pueden volver a reclamarse. El repositorio implementa esta recuperación al ejecutar `claim`; no existe un proceso autónomo que busque y reclame trabajos.

## Persistencia y almacenamiento físico

El informe de conformidad se serializa como JSON en `validation_report_json`.

El activo derivado y sus relaciones se persisten junto con la finalización del trabajo. Su archivo físico se identifica mediante `storage_key`.

La escritura del archivo físico y la transacción SQLite no constituyen una única transacción distribuida. La coordinación y eventual limpieza de archivos ante fallos requieren tratamiento adicional.

El almacenamiento de los intentos utiliza destinos aislados mediante la identidad del trabajo y su token, evitando que intentos diferentes compartan accidentalmente el mismo destino.

## Límites actuales

La persistencia no implementa por sí misma:

- Ejecución efectiva de FFmpeg.
- Worker para procesar automáticamente los trabajos.
- Renovación de leases durante una ejecución.
- Limpieza automática de archivos físicos huérfanos.
- Política de habilitación de activos derivados para entrega, composición o publicación.
- Persistencia independiente de perfiles y versiones.

El estado `COMPLETED` representa la finalización técnica del trabajo. La conformidad se determina mediante el informe asociado y puede ser `COMPLIANT`, `NON_COMPLIANT` o `INDETERMINATE`.

La existencia persistida de un activo derivado no implica que esté habilitado para su consumo.
