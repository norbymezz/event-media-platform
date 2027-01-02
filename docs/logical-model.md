# Modelo lógico del dominio

## 1. Convenciones

Este documento define la estructura lógica de los datos del dominio, independientemente de su mecanismo de persistencia.

Convenciones generales:

- Los identificadores de entidades son UUID, salvo que se indique otra cosa.
- Los nombres de atributos utilizan `snake_case`.
- Las referencias entre entidades se expresan mediante identificadores.
- Las fechas y horas utilizan valores ISO 8601 con zona horaria.
- Los atributos opcionales admiten valor nulo.
- Las restricciones de unicidad, cardinalidad e integridad se expresan en cada entidad o relación.
- Los objetos de valor pueden formar parte de una entidad sin constituir entidades independientes.
- Los detalles de tablas, índices, transacciones y mecanismos de concurrencia se documentan en `sqlite-persistence.md`.

## 2. Entidades y objetos de valor

### 2.1 SHOW_SCRIPT

Representa una versión del guion estructural de un espectáculo.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| name | string | Sí |
| version | string | Sí |
| created_at | datetime | Sí |

Restricciones:

- La combinación `name` + `version` es única.
- Una modificación estructural del guion genera una nueva versión.
- Las funciones pueden referenciar una versión concreta del guion.

### 2.2 SHOW_SCRIPT_SEGMENT

Representa un segmento previsto dentro de una versión del guion.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| show_script_id | UUID | Sí |
| name | string | Sí |
| segment_type | string | Sí |
| sequence_order | integer | Sí |
| estimated_duration_seconds | number | Sí |

Restricciones:

- `show_script_id` referencia un `SHOW_SCRIPT`.
- `sequence_order` es único dentro de cada guion.
- `sequence_order` es no negativo.
- `estimated_duration_seconds` debe ser mayor que cero.

### 2.3 FUNCTION

Representa una función concreta del espectáculo.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| show_script_id | UUID | Sí |
| scheduled_at | datetime | Sí |
| started_at | datetime | No |
| ended_at | datetime | No |
| created_at | datetime | Sí |

Restricciones:

- `show_script_id` referencia un `SHOW_SCRIPT`.
- Si existen `started_at` y `ended_at`, el final no puede preceder al inicio.
- La función conserva su identidad aunque su ejecución difiera del guion previsto.

### 2.3.1 FUNCTION_TABLE

Representa una mesa habilitada o deshabilitada para participar en una función.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| function_id | UUID | Sí |
| table_reference | string | Sí |
| enabled | boolean | Sí |

Identidad lógica compuesta: `function_id` + `table_reference`.

Restricciones:

- `function_id` referencia una `FUNCTION`.
- Una mesa se identifica dentro del ámbito de una función.
- La habilitación o deshabilitación determina si pueden iniciarse nuevas participaciones.
- Deshabilitar una mesa no invalida ni elimina las participaciones históricas.

### 2.4 FUNCTION_SEGMENT

Representa la ejecución efectiva de un segmento previsto en una función.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| function_id | UUID | Sí |
| show_script_segment_id | UUID | Sí |
| is_completed | boolean | Sí |
| completed_at | datetime nullable | Sí |

Restricciones:

- `function_id` referencia una `FUNCTION`.
- `show_script_segment_id` referencia un `SHOW_SCRIPT_SEGMENT` perteneciente al guion asociado a la función.
- La combinación `function_id` + `show_script_segment_id` es única.
- Si `is_completed` es falso, `completed_at` debe ser nulo.
- Si `is_completed` es verdadero, `completed_at` debe contener la fecha y hora de finalización.

`completed_at` es un atributo obligatorio del modelo, pero admite valor nulo mientras el segmento no haya finalizado.

### 2.5 PARTICIPATION

Representa la participación de un navegador asociado a una mesa durante una función.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| function_id | UUID | Sí |
| browser_reference | string | Sí |
| table_reference | string | Sí |
| is_current | boolean | Sí |
| superseded_by | UUID nullable | No |
| created_at | datetime | Sí |

Restricciones:

- `function_id` referencia una `FUNCTION`.
- `table_reference` debe identificar una mesa registrada en `FUNCTION_TABLE` para esa misma función.
- `browser_reference` identifica el contexto del navegador; no representa por sí mismo una identidad personal verificada.
- Una participación puede ser reemplazada por otra del mismo navegador, función y mesa.
- Para una misma combinación de navegador, función y mesa puede existir como máximo una participación vigente.
- Una participación reemplazada no puede utilizarse para iniciar nuevas operaciones.
- `superseded_by`, cuando existe, referencia la participación que la reemplaza y debe pertenecer a la misma combinación de navegador, función y mesa.
- El reemplazo no debe dejar dos participaciones vigentes para la misma combinación.

### 2.6 AUTHORIZATION

Registra una decisión de autorización asociada a una participación.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| participation_id | UUID | Sí |
| purpose | enum | Sí |
| granted | boolean | Sí |
| recorded_at | datetime | Sí |
| decision_sequence | integer | Sí |

Valores de `purpose`:

- `INDIVIDUAL_DELIVERY`
- `PUBLICATION`

Restricciones:

- `participation_id` referencia una `PARTICIPATION`.
- Los propósitos son independientes: autorizar una entrega individual no autoriza la publicación, ni a la inversa.
- Cada decisión recibe un `decision_sequence` estrictamente creciente dentro de la combinación participación + propósito.
- La combinación `participation_id` + `purpose` + `decision_sequence` es única.
- La decisión vigente para un propósito es la que posee la mayor secuencia.
- La vigencia no se determina exclusivamente comparando marcas de tiempo.
- Una decisión posterior puede revocar una autorización anterior.

### 2.7 MEDIA_ASSET

Representa un activo audiovisual recibido, derivado o generado durante el proceso de producción.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| provenance | string | Sí |
| created_at | datetime | Sí |
| derived_from | Collection[UUID] | Sí |
| technical_metadata | MediaTechnicalMetadata nullable | No |
| normalization_profile_id | string nullable | No |
| normalization_profile_version | string nullable | No |

Restricciones:

- `derived_from` identifica los activos de origen. Puede estar vacío.
- Un activo no puede derivar de sí mismo.
- Las referencias de derivación deben corresponder a activos existentes.
- `technical_metadata` puede estar ausente cuando todavía no se realizó una inspección técnica.
- Si existe `technical_metadata`, debe contener la información obligatoria de la pista de video y puede incluir información de audio.
- `normalization_profile_id` y `normalization_profile_version` deben estar presentes conjuntamente o ser ambos nulos.
- La pareja de perfil y versión identifica la configuración aplicada al activo.
- Un activo normalizado debe disponer de metadatos técnicos y referencias a sus activos de origen.

#### MediaTechnicalMetadata

Objeto de valor que describe las características técnicas del activo.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| container | string | Sí |
| duration | number | Sí |
| video | VideoStreamMetadata | Sí |
| audio | AudioStreamMetadata nullable | No |

#### VideoStreamMetadata

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| codec | string | Sí |
| width | integer | Sí |
| height | integer | Sí |
| frame_rate | Fraction | Sí |
| pixel_format | string nullable | No |
| bit_depth | integer nullable | No |
| display_rotation_degrees | integer | Sí |
| sample_aspect_ratio | Fraction nullable | No |

Restricciones:

- `width` y `height` deben ser mayores que cero.
- `frame_rate` debe ser positivo.
- `display_rotation_degrees` representa una rotación equivalente a múltiplos de 90 grados.
- Si existe `sample_aspect_ratio`, su numerador y denominador deben ser positivos.

#### AudioStreamMetadata

Objeto de valor que describe la pista de audio cuando existe. Sus atributos representan las características técnicas obtenidas durante la inspección del archivo.

#### Fraction

Representa una cantidad racional mediante numerador y denominador enteros.

Se utiliza para conservar valores exactos, por ejemplo, frecuencias de cuadros y relaciones de aspecto, sin introducir errores derivados de aproximaciones decimales.

#### Relaciones de aspecto

La relación de aspecto de píxel (SAR) y la relación de aspecto de visualización (DAR) son conceptos diferentes.

La relación de aspecto de visualización se obtiene considerando las dimensiones de la imagen y su relación de aspecto de píxel:

`DAR = (width / height) × SAR`

La geometría efectiva de presentación debe considerar la rotación declarada. Una rotación de 90 o 270 grados intercambia las dimensiones efectivas y requiere invertir la relación de aspecto de píxel correspondiente.

### 2.8 PRODUCTION

Representa una operación de producción audiovisual asociada a una función.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| function_id | UUID | Sí |
| created_at | datetime | Sí |

Restricciones:

- `function_id` referencia una `FUNCTION`.
- Una producción puede utilizar uno o varios `MEDIA_ASSET` como entradas.
- Una producción puede generar uno o varios `MEDIA_ASSET` como resultados.
- Los activos utilizados y los activos generados conservan sus identidades propias.
- Los roles, el orden de utilización y los parámetros de composición podrán formalizarse cuando los requisitos de producción los determinen.

### 2.9 NORMALIZATION_PROFILE

Representa una configuración versionada que define los requisitos técnicos de normalización audiovisual.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| profile_id | string | Sí |
| version | string | Sí |
| container | string | Sí |
| video_codec | string | Sí |
| pixel_format | string | Sí |
| bit_depth | integer | Sí |
| max_width | integer | Sí |
| max_height | integer | Sí |
| max_frame_rate | Fraction | Sí |
| audio_codec | string nullable | No |
| audio_sample_rate | integer nullable | No |
| orientation_policy | string | Sí |
| scaling_policy | string | Sí |

Identidad lógica compuesta: `profile_id` + `version`.

Restricciones:

- La combinación `profile_id` + `version` identifica una versión inmutable del perfil.
- Un cambio de configuración genera una nueva versión.
- `max_width`, `max_height`, `bit_depth` y `max_frame_rate` deben representar límites válidos y positivos.
- `audio_codec` y `audio_sample_rate` deben estar presentes conjuntamente o ser ambos nulos.
- Si el perfil no establece requisitos de audio, la normalización debe conservar la presencia o ausencia de audio del original y no generar una pista inexistente.
- La evaluación de dimensiones y frecuencia debe considerar la geometría efectiva de presentación.

### 2.10 MEDIA_NORMALIZATION_JOB

Representa un trabajo de normalización de un activo original mediante una versión concreta de un perfil.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| original_media_asset_id | UUID | Sí |
| profile_id | string | Sí |
| profile_version | string | Sí |
| derived_media_asset_id | UUID | Sí |
| status | enum | Sí |
| attempt_count | integer | Sí |
| created_at | datetime | Sí |
| updated_at | datetime | Sí |
| started_at | datetime nullable | No |
| finished_at | datetime nullable | No |
| failure_reason | string nullable | No |
| validation_report | NORMALIZATION_VALIDATION_REPORT nullable | No |

Valores de `status`:

- `PENDING`
- `PROCESSING`
- `FAILED`
- `COMPLETED`

Restricciones:

- `original_media_asset_id` referencia el activo original.
- `derived_media_asset_id` identifica el activo derivado reservado para el trabajo.
- El activo original y el derivado deben ser diferentes.
- `profile_id` y `profile_version` identifican una versión existente de `NORMALIZATION_PROFILE`.
- La identidad funcional del trabajo corresponde a la combinación de activo original, perfil y versión.
- Para esa combinación existe como máximo un trabajo.
- `attempt_count` es mayor o igual que cero.
- Un trabajo `PENDING` todavía no registra intentos de ejecución.
- Un trabajo `PROCESSING` tiene al menos un intento iniciado.
- Un trabajo `FAILED` tiene al menos un intento y registra el motivo del fallo.
- Un trabajo `COMPLETED` tiene al menos un intento y un informe de validación.
- `updated_at` no puede preceder a `created_at`.
- Cuando existen `started_at` y `finished_at`, el final no puede preceder al inicio.

`COMPLETED` indica que la ejecución y la persistencia del resultado finalizaron correctamente. No significa que el resultado sea conforme al perfil.

### 2.11 MEDIA_NORMALIZATION_ATTEMPT

Representa una ejecución individual de un trabajo de normalización.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| job_id | UUID | Sí |
| attempt_number | integer | Sí |
| started_at | datetime | Sí |
| finished_at | datetime nullable | No |
| status | enum | Sí |
| failure_reason | string nullable | No |
| size_bytes | integer nullable | No |
| sha256 | string nullable | No |
| validation_report | NORMALIZATION_VALIDATION_REPORT nullable | No |

Valores de `status`:

- `PROCESSING`
- `COMPLETED`
- `FAILED`
- `LEASE_EXPIRED`

Restricciones:

- `job_id` referencia un `MEDIA_NORMALIZATION_JOB`.
- `attempt_number` es mayor o igual que uno y se incrementa dentro del trabajo.
- La combinación `job_id` + `attempt_number` es única.
- `finished_at`, cuando existe, no puede preceder a `started_at`.
- Un intento `PROCESSING` todavía no tiene fecha de finalización.
- Un intento `COMPLETED` tiene fecha de finalización, metadatos del resultado e informe de validación.
- Un intento `FAILED` tiene fecha de finalización y motivo del fallo.
- Un intento `LEASE_EXPIRED` tiene fecha de finalización y representa una ejecución cuyo período de reserva venció sin completar el trabajo.

Los intentos constituyen un historial de ejecuciones. Un reintento crea un nuevo registro y no reemplaza el anterior.

Los detalles de reservas temporales, tokens, vencimientos y recuperación de trabajos se especifican en `sqlite-persistence.md`.

### 2.12 NORMALIZATION_CHECK

Objeto de valor que representa el resultado de evaluar un criterio individual del perfil.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| criterion_id | string | Sí |
| status | enum | Sí |
| expected | any nullable | No |
| observed | any nullable | No |
| reason | string nullable | No |

Valores de `status`:

- `PASS`
- `FAIL`
- `INDETERMINATE`
- `NOT_APPLICABLE`

Restricciones:

- `criterion_id` identifica el criterio evaluado.
- Cada criterio aparece como máximo una vez en un informe.
- `expected` y `observed` describen los valores considerados cuando corresponde.
- `reason` explica el resultado o la imposibilidad de determinarlo.

### 2.13 NORMALIZATION_VALIDATION_REPORT

Objeto de valor que reúne los resultados de evaluar un activo derivado frente a un perfil.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| profile_id | string | Sí |
| profile_version | string | Sí |
| checks | Collection[NORMALIZATION_CHECK] | Sí |
| status | enum | Sí |

Valores de `status`:

- `COMPLIANT`
- `NON_COMPLIANT`
- `INDETERMINATE`

Restricciones:

- El informe identifica el perfil y su versión.
- `checks` contiene al menos una evaluación.
- No se repiten criterios dentro del informe.
- Si existe al menos un criterio `FAIL`, el informe es `NON_COMPLIANT`.
- Si no hay criterios `FAIL` pero existe al menos uno `INDETERMINATE`, el informe es `INDETERMINATE`.
- El informe es `COMPLIANT` cuando no existen resultados `FAIL` ni `INDETERMINATE`; los criterios `NOT_APPLICABLE` no implican incumplimiento.

El informe forma parte del resultado del trabajo de normalización. No constituye una entidad persistente independiente.

### 2.14 DELIVERY_DESTINATION

Representa un destino de contacto asociado a una participación para una eventual entrega individual.

| Atributo | Tipo lógico | Obligatorio |
|---|---|---|
| id | UUID | Sí |
| participation_id | UUID | Sí |
| channel | enum | Sí |
| value | string | Sí |
| created_at | datetime | Sí |
| updated_at | datetime | Sí |

Valores de `channel`:

- `EMAIL`
- `INSTAGRAM`
- `X`
- `WHATSAPP`

Restricciones:

- `participation_id` referencia una `PARTICIPATION`.
- `value` no puede estar vacío.
- Una participación puede registrar varios destinos, incluso del mismo canal.
- No existe una restricción de unicidad por participación y canal.
- `updated_at` no puede preceder a `created_at`.
- La creación, consulta y actualización de destinos requiere que la participación esté vigente.
- Una actualización conserva la identidad del destino, su participación y `created_at`.
- Registrar un destino no concede autorizaciones ni implica que se haya enviado una comunicación o realizado una entrega.

## 3. Relaciones principales

| Origen | Destino | Cardinalidad | Significado |
|---|---|---|---|
| SHOW_SCRIPT | SHOW_SCRIPT_SEGMENT | 1:N | Un guion contiene segmentos |
| SHOW_SCRIPT | FUNCTION | 1:N | Un guion puede utilizarse en varias funciones |
| FUNCTION | FUNCTION_TABLE | 1:N | Una función habilita mesas |
| FUNCTION_TABLE | PARTICIPATION | 1:N | Una mesa puede tener participaciones |
| FUNCTION | FUNCTION_SEGMENT | 1:N | Una función registra segmentos ejecutados |
| SHOW_SCRIPT_SEGMENT | FUNCTION_SEGMENT | 1:N | Un segmento previsto puede ejecutarse en varias funciones |
| FUNCTION | PARTICIPATION | 1:N | Una función contiene participaciones |
| PARTICIPATION | AUTHORIZATION | 1:N | Una participación registra decisiones |
| PARTICIPATION | DELIVERY_DESTINATION | 1:N | Una participación registra destinos |
| FUNCTION | MEDIA_ASSET | N:M | Los activos pueden asociarse a una función |
| PARTICIPATION | MEDIA_ASSET | N:M | Los activos pueden asociarse a participaciones |
| FUNCTION | PRODUCTION | 1:N | Una función puede tener producciones |
| PRODUCTION | MEDIA_ASSET (entrada) | N:M | Una producción puede utilizar varios activos |
| PRODUCTION | MEDIA_ASSET (resultado) | 1:N | Una producción puede generar varios activos |
| MEDIA_ASSET | MEDIA_ASSET (derivación) | N:M | Un activo puede derivar de uno o varios activos |
| NORMALIZATION_PROFILE | MEDIA_NORMALIZATION_JOB | 1:N | Una versión de perfil puede utilizarse en varios trabajos |
| MEDIA_ASSET | MEDIA_NORMALIZATION_JOB | 1:N | Un activo original puede ser origen de varios trabajos con perfiles diferentes |
| MEDIA_NORMALIZATION_JOB | MEDIA_NORMALIZATION_ATTEMPT | 1:N | Un trabajo conserva sus intentos |
| MEDIA_NORMALIZATION_JOB | MEDIA_ASSET (derivado) | 0:1 | Un trabajo puede producir como máximo un activo derivado |

Las relaciones N:M expresan asociaciones lógicas del dominio. Su representación física puede requerir entidades asociativas o tablas intermedias.

## 4. Criterios de integridad y consistencia

### 4.1 Identidad y vigencia

- Las entidades mantienen una identidad estable.
- Las participaciones reemplazadas se conservan como historial.
- La vigencia de una participación no se deduce exclusivamente de su fecha de creación.
- Las decisiones de autorización se ordenan mediante `decision_sequence`, no mediante una comparación aislada de fechas.

### 4.2 Autorizaciones y destinos

- La autorización para entrega individual y la autorización para publicación son independientes.
- La decisión más reciente de cada propósito determina su vigencia.
- La existencia de un destino no implica autorización.
- La existencia de una autorización no implica que exista un destino ni que se haya efectuado una entrega.

### 4.3 Identidad y derivación de activos

- Los activos originales no se reemplazan por sus derivados.
- Cada derivado conserva su identidad y sus referencias de origen.
- Los metadatos técnicos describen las características observadas del archivo, no una garantía de conformidad.
- La asociación de un activo con una participación o función no implica autorización de uso.

### 4.4 Normalización y conformidad

- Los perfiles son versionados e inmutables.
- Cada trabajo corresponde a un activo original y una versión concreta de un perfil.
- Los reintentos pertenecen al mismo trabajo y se conservan como registros independientes.
- Un trabajo puede finalizar técnicamente con un resultado `COMPLIANT`, `NON_COMPLIANT` o `INDETERMINATE`.
- La persistencia de un activo derivado y de su informe no implica que el activo sea conforme.
- Sólo un resultado `COMPLIANT` satisface el requisito de conformidad técnica del perfil.
- Los resultados no conformes o indeterminados pueden conservarse para diagnóstico y trazabilidad.
- La conformidad técnica no concede autorización para entrega individual, composición o publicación.
- La normalización no modifica ni elimina el activo original.

## 5. Aspectos pendientes de formalización

Los siguientes aspectos requieren decisiones o integración adicionales. No deben interpretarse como funcionalidades ya implementadas:

- Integración de la creación y gestión de trabajos de normalización con el flujo de ingesta.
- Despacho automático de trabajos pendientes hacia el worker mediante un mecanismo de selección todavía no implementado.
- Renovación de reservas temporales durante ejecuciones prolongadas, si los casos reales lo requieren.
- Integración de activos derivados en los procesos de entrega individual.
- Política completa de selección de activos para entrega, composición y publicación según su conformidad y las autorizaciones vigentes.
- Formalización de roles, orden y parámetros de composición audiovisual cuando se definan los requisitos de producción.
- Verificación de la captura y sus restricciones en dispositivos y navegadores móviles reales.
- Sincronización de los registros audiovisuales individuales con el audio de consola y composición de los resultados de una función.

La persistencia de perfiles, trabajos, intentos e informes está implementada. También está implementado un worker que ejecuta explícitamente un trabajo identificado, gestiona su intento y persiste el resultado. El despacho automático y la integración con los flujos de ingesta y producción son etapas posteriores.

## 6. Documentación complementaria

- `domain-model.md`: entidades, relaciones y reglas conceptuales del dominio.
- `system-overview.md`: arquitectura general y límites funcionales.
- `sqlite-persistence.md`: estructura física SQLite, repositorios, transacciones, reservas y persistencia de intentos.
- `project-status.md`: estado actual, funcionalidades verificadas y trabajo pendiente.
- `decisions/`: decisiones arquitectónicas registradas.
- `verification/`: evidencia de verificaciones funcionales realizadas.
