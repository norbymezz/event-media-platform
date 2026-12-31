# Modelo lógico del dominio

## 1. Convenciones

- Los identificadores primarios utilizan UUID.
- Los nombres de atributos utilizan `snake_case`.
- Las fechas y horas se representan mediante timestamps ISO 8601 con zona horaria.
- Las relaciones se expresan mediante identificadores.
- Los atributos obligatorios y las restricciones se especifican por entidad.
- Este modelo es independiente de la tecnología de persistencia.

## 2. Entidades

### 2.1 SHOW_SCRIPT

Representa una versión del guion del espectáculo.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `name` | String | Sí | No vacío |
| `version` | String | Sí | No vacío |
| `created_at` | Timestamp | Sí | Fecha de creación |

**Restricciones:**
- La combinación `name` + `version` es única.
- Cada modificación estructural del guion genera una nueva versión.

### 2.2 SHOW_SCRIPT_SEGMENT

Representa un componente previsto del guion.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `show_script_id` | UUID | Sí | FK a SHOW_SCRIPT |
| `name` | String | Sí | No vacío |
| `segment_type` | String | Sí | Tipo de segmento |
| `sequence_order` | Integer | Sí | Posición dentro del guion |
| `estimated_duration_seconds` | Number | Sí | Mayor que cero |

**Restricciones:**
- Cada segmento pertenece a un único guion.
- `sequence_order` determina el orden previsto.
- El orden no puede repetirse dentro de un mismo guion.
- La duración estimada es obligatoria para todos los segmentos.

### 2.3 FUNCTION

Representa una realización concreta del espectáculo.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `show_script_id` | UUID | Sí | FK a SHOW_SCRIPT |
| `scheduled_at` | Timestamp | Sí | Inicio programado |
| `started_at` | Timestamp | No | Inicio efectivo |
| `ended_at` | Timestamp | No | Finalización efectiva |
| `created_at` | Timestamp | Sí | Fecha de creación |

**Restricciones:**
- Cada función utiliza una versión determinada del guion.
- `started_at` y `ended_at` representan momentos efectivos, no estimaciones.
- `ended_at` no puede ser anterior a `started_at`.

### 2.3.1 FUNCTION_TABLE

Representa la asociación entre una función y un QR habilitado para participar en ella. La referencia del QR identifica operativamente la mesa.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `function_id` | UUID | Sí | FK a FUNCTION |
| `table_reference` | String | Sí | Identificador del QR; no vacío |
| `enabled` | Boolean | Sí | Indica si el QR admite nuevas participaciones |

**Restricciones:**
- La combinación `function_id` + `table_reference` es única y constituye la clave primaria.
- Un QR puede configurarse para distintas funciones.
- Su habilitación se determina independientemente para cada función.
- Una referencia QR deshabilitada no admite nuevas participaciones ni reemplazos en esa función.
- Deshabilitar un QR no modifica ni elimina las participaciones históricas existentes.

### 2.4 FUNCTION_SEGMENT

Registra el seguimiento de los segmentos previstos durante una función.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `function_id` | UUID | Sí | FK a FUNCTION |
| `show_script_segment_id` | UUID | Sí | FK a SHOW_SCRIPT_SEGMENT |
| `is_completed` | Boolean | Sí | Valor inicial: false |
| `completed_at` | Timestamp nullable | Sí | Fecha y hora de confirmación; null mientras no esté completado |

**Restricciones:**
- Cada registro corresponde a un segmento previsto de la función.
- El segmento referenciado debe pertenecer al guion utilizado por la función.
- La combinación `function_id` + `show_script_segment_id` es única.
- Cuando `is_completed` es true, `completed_at` debe estar informado.
- Cuando `is_completed` es false, `completed_at` debe ser nulo.
- Cuando se confirma la finalización, la plataforma registra automáticamente la fecha y hora.

### 2.5 PARTICIPATION

Representa una participación individual de una persona en una función.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `function_id` | UUID | Sí | FK a FUNCTION |
| `browser_reference` | String | Sí | Referencia anónima y opaca del navegador; no vacía |
| `table_reference` | String | Sí | Identificador del QR que representa la mesa; no vacío |
| `is_current` | Boolean | Sí | Indica si la participación está vigente |
| `superseded_by` | UUID nullable | No | FK a PARTICIPATION que reemplaza esta participación |
| `created_at` | Timestamp | Sí | Inicio de participación |

**Restricciones:**
- Cada participación pertenece a una función.
- `table_reference` identifica el QR utilizado para iniciar la participación y representa operativamente la mesa.
- El QR debe estar habilitado para la función a la que pertenece la participación.
- En el alcance inicial representa a una persona.
- La combinación `browser_reference` + `function_id` + `table_reference` identifica el origen de una participación.
- Para cada combinación puede existir como máximo una participación vigente (`is_current = true`).
- Una participación reemplazada conserva su registro histórico, pero deja de estar vigente.
- Una participación reemplazada no puede utilizarse para iniciar nuevas operaciones.
- `superseded_by` debe referenciar una participación distinta, perteneciente a la misma función y a la misma combinación de referencia de navegador y mesa.
- Una participación vigente no puede tener informado `superseded_by`.
- Una participación reemplazada debe identificar la participación que la reemplazó.
- El reemplazo debe realizarse atómicamente: la participación anterior deja de estar vigente y la nueva pasa a estar vigente como una única operación.
- La referencia del navegador no debe representar directamente información personal identificable.

La restricción de unicidad sobre las participaciones vigentes debe aplicarse considerando conjuntamente `browser_reference`, `function_id` y `table_reference`, únicamente para los registros vigentes.

### 2.6 AUTHORIZATION

Registra las decisiones de autorización otorgadas o denegadas por una participación.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `participation_id` | UUID | Sí | FK a PARTICIPATION |
| `purpose` | String | Sí | Finalidad para la que se registra el consentimiento |
| `granted` | Boolean | Sí | Resultado del consentimiento |
| `recorded_at` | Timestamp | Sí | Fecha y hora del registro |
| `decision_sequence` | Integer | Sí | Secuencia positiva y creciente por participación y finalidad |

**Restricciones:**
- Cada autorización pertenece a una participación.
- Las autorizaciones se evalúan según la finalidad de uso.
- La entrega individual (`INDIVIDUAL_DELIVERY`) y la publicación pública (`PUBLICATION`) son finalidades independientes.
- `granted` permite registrar decisiones afirmativas y negativas.
- Las decisiones anteriores se conservan como historial.
- Para cada combinación de `participation_id` + `purpose`, `decision_sequence` debe ser estrictamente creciente.
- La combinación `participation_id` + `purpose` + `decision_sequence` es única.
- La asignación de la secuencia y la persistencia de la decisión deben realizarse atómicamente.
- La decisión con mayor `decision_sequence` determina el permiso vigente para esa finalidad.
- Una decisión posterior prevalece sobre cualquier decisión anterior para la misma finalidad.
- Una denegación posterior invalida un otorgamiento anterior para esa finalidad.
- Una decisión sobre una finalidad no modifica las autorizaciones correspondientes a otras finalidades.
- `recorded_at` registra el momento de la decisión, pero no determina su precedencia.

La verificación de una autorización debe considerar exclusivamente la decisión con mayor `decision_sequence` para la participación y finalidad consultadas.

### 2.7 MEDIA_ASSET

Representa un archivo audiovisual físico.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `provenance` | String | Sí | Procedencia del archivo; no vacío |
| `created_at` | Timestamp | Sí | Fecha de incorporación |
| `derived_from` | Collection[UUID] | Sí | Identificadores de los activos de origen; colección vacía por defecto |
| `technical_metadata` | MediaTechnicalMetadata nullable | No | Características técnicas del archivo físico |
| `normalization_profile_id` | String nullable | No | Identificador del perfil utilizado para normalizar el archivo |
| `normalization_profile_version` | String nullable | No | Versión del perfil utilizado para normalizar el archivo |

**MediaTechnicalMetadata**

Describe las características técnicas reales del archivo audiovisual.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `container` | String | Sí | Formato del contenedor; no vacío |
| `duration_seconds` | Number | Sí | Finito y mayor que cero |
| `video` | VideoStreamMetadata | Sí | Información de la pista de video |
| `audio` | AudioStreamMetadata nullable | No | Información de la pista de audio, si existe |

**VideoStreamMetadata**

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `codec` | String | Sí | Códec de video; no vacío |
| `width` | Integer | Sí | Mayor que cero |
| `height` | Integer | Sí | Mayor que cero |
| `frame_rate_numerator` | Integer | Sí | Mayor que cero |
| `frame_rate_denominator` | Integer | Sí | Mayor que cero |
| `pixel_format` | String nullable | No | Formato de píxel detectado, cuando esté disponible |
| `bit_depth` | Integer nullable | No | Profundidad de bits por componente, mayor que cero cuando esté informada |
| `display_rotation_degrees` | Integer | Sí | Rotación residual de presentación: múltiplos de 90 grados equivalentes a 0, 90, 180 o 270 |
| `sample_aspect_ratio_numerator` | Integer nullable | No | Numerador del SAR; mayor que cero cuando está informado |
| `sample_aspect_ratio_denominator` | Integer nullable | No | Denominador del SAR; mayor que cero cuando está informado |

La frecuencia de cuadros se representa mediante la relación entre numerador y denominador, evitando perder precisión en frecuencias fraccionarias.

La ausencia de `pixel_format` o `bit_depth` representa información no disponible, no un valor predeterminado. Los procesos que requieran verificar un perfil de normalización deberán comprobar que esos datos estén presentes.

`display_rotation_degrees` representa la rotación residual de presentación indicada por los metadatos del archivo.

La relación de aspecto de píxel (SAR) se representa mediante `sample_aspect_ratio_numerator` y `sample_aspect_ratio_denominator`. Ambos atributos deben estar informados conjuntamente como enteros positivos o ser nulos conjuntamente cuando la información no esté disponible. El valor `1/1` representa píxeles cuadrados.

La relación de aspecto de presentación (DAR) se calcula mediante:

\[
DAR = \frac{width}{height} \times
\frac{sample\_aspect\_ratio\_numerator}
     {sample\_aspect\_ratio\_denominator}
\]

El cálculo debe utilizar aritmética racional exacta (`Fraction`), evitando conversiones a punto flotante.

SAR y DAR no son intercambiables: el primero describe la proporción de los píxeles y el segundo la proporción de la imagen presentada.

Para evaluar la geometría efectiva de presentación se deben considerar conjuntamente las dimensiones y la orientación indicada por `display_rotation_degrees`.

Cuando la rotación residual equivale a 90 o 270 grados, se intercambian ancho y alto y se invierte la relación SAR para expresar la geometría en la orientación presentada.

La comparación del DAR entre origen y resultado debe realizarse sobre ambas geometrías orientadas.

Si el SAR de origen o el de salida no está disponible, no puede verificarse estrictamente la conservación del DAR.

**AudioStreamMetadata**

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `codec` | String | Sí | Códec de audio; no vacío |
| `sample_rate_hz` | Integer | Sí | Mayor que cero |

**Restricciones:**
- Cada archivo físico tiene identidad propia.
- Las referencias de derivación deben apuntar a activos existentes.
- Un activo no puede derivar de sí mismo.
- `technical_metadata` puede estar ausente o ser nulo cuando todavía no se dispone de información técnica.
- Cuando existe `technical_metadata`, debe contener información de video. La información de audio es opcional.
- `normalization_profile_id` y `normalization_profile_version` deben estar informados conjuntamente o ambos ser nulos.
- Cuando se informa un perfil de normalización, la combinación `normalization_profile_id` + `normalization_profile_version` identifica inequívocamente la configuración aplicada.
- La versión del perfil identifica la configuración de normalización aplicada. Los parámetros completos del perfil no se duplican en cada activo.
- Todo activo que informe una configuración de normalización debe contar con metadatos técnicos y derivar de al menos un activo de origen.
- Las asociaciones con funciones, participaciones y producciones deberán permitir representar sus respectivas cardinalidades sin limitar artificialmente la reutilización de un activo.

**Relaciones:**
- Puede estar asociado a una FUNCTION como medio recibido.
- Puede estar asociado a una PARTICIPATION como medio aportado.
- Puede ser utilizado o generado por una PRODUCTION.
- Puede derivar de uno o varios MEDIA_ASSET.
- La relación recursiva de derivación se representa mediante `derived_from`, una colección de identificadores de otros activos.

### 2.8 PRODUCTION

Representa una producción audiovisual asociada a una función.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `function_id` | UUID | Sí | FK a FUNCTION |
| `created_at` | Timestamp | Sí | Fecha de creación |

**Relaciones:**
- Utiliza uno o varios MEDIA_ASSET como entradas.
- Genera uno o varios MEDIA_ASSET como resultados.

La relación con los medios deberá permitir incorporar posteriormente el rol de cada archivo y los parámetros de composición.

### 2.9 NORMALIZATION_PROFILE

Representa una configuración inmutable y versionada de normalización audiovisual.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `profile_id` | String | Sí | Identificador no vacío |
| `version` | String | Sí | Versión no vacía |
| `container` | String | Sí | Contenedor de salida |
| `video_codec` | String | Sí | Códec de video |
| `pixel_format` | String | Sí | Formato de píxel |
| `bit_depth` | Integer | Sí | Mayor que cero |
| `max_width` | Integer | Sí | Mayor que cero |
| `max_height` | Integer | Sí | Mayor que cero |
| `max_frame_rate` | Fraction | Sí | Mayor que cero |
| `audio_codec` | String nullable | No | Códec de audio requerido, si se configura |
| `audio_sample_rate_hz` | Integer nullable | No | Frecuencia de muestreo, si se configura |
| `orientation_policy` | String | Sí | Política de orientación admitida |
| `scaling_policy` | String | Sí | Política de escalado admitida |

**Restricciones:**
- La combinación `profile_id` + `version` identifica una configuración concreta.
- Los perfiles son inmutables.
- Una modificación de parámetros requiere una nueva versión.
- `audio_codec` y `audio_sample_rate_hz` deben estar presentes conjuntamente o ausentes conjuntamente.
- Si el perfil no configura audio, no establece requisitos sobre códec ni frecuencia de muestreo.
- La presencia o ausencia de una pista de audio debe preservarse durante la normalización, independientemente de los requisitos de códec y frecuencia.
- Si el perfil configura audio y el original contiene una pista de audio, la salida deberá cumplir los parámetros configurados.
- Si el original no contiene audio, no debe generarse una pista artificial.
- La política de orientación determina cómo se aplica la orientación indicada por los metadatos de origen.
- La política de escalado conserva la relación de aspecto y no permite ampliación artificial.
- Los límites de dimensiones y frecuencia de cuadros se verifican sobre la geometría y frecuencia efectivas de salida.

### 2.10 NORMALIZATION_RESULT

Representa el contenido audiovisual transformado y los metadatos técnicos inspeccionados del original y del resultado.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `content` | Bytes | Sí | Contenido transformado no vacío |
| `source_metadata` | MediaTechnicalMetadata | Sí | Metadatos inspeccionados del original |
| `output_metadata` | MediaTechnicalMetadata | Sí | Metadatos inspeccionados del resultado |

**Restricciones:**
- El resultado contiene el contenido transformado y los metadatos técnicos de origen y salida.
- No representa un MEDIA_ASSET ni tiene identidad persistente propia.
- No almacena archivos ni registra asociaciones.
- No determina por sí mismo si la salida cumple el perfil.
- La validación de conformidad corresponde a un servicio de aplicación independiente.
- Un resultado no conforme no debe registrarse como activo normalizado.

### 2.11 NORMALIZATION_EXECUTION_RESULT

Representa el resultado de la ejecución técnica de un proceso de normalización.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `status` | String | Sí | `COMPLETED` o `FAILED` |
| `normalization_result` | NORMALIZATION_RESULT nullable | No | Resultado técnico cuando la ejecución termina correctamente |
| `failure_reason` | String nullable | No | Descripción del fallo cuando la ejecución no se completa |

**Restricciones:**
- `COMPLETED` requiere `normalization_result` y no admite `failure_reason`.
- `FAILED` requiere `failure_reason` no vacío y no admite `normalization_result`.
- El resultado representa exclusivamente el estado de la ejecución técnica.
- Una ejecución completada no implica que el contenido transformado cumpla el perfil.
- Una ejecución fallida no produce un resultado técnico validable.
- La ejecución no registra por sí misma un MEDIA_ASSET ni modifica el activo original.

### 2.12 NORMALIZATION_CHECK

Representa el resultado de verificar un criterio específico del perfil de normalización.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `criterion_id` | String | Sí | Identificador no vacío y único dentro del informe |
| `status` | String | Sí | `PASS`, `FAIL`, `INDETERMINATE` o `NOT_APPLICABLE` |
| `expected` | Any nullable | No | Valor o condición esperada |
| `observed` | Any nullable | No | Valor o condición observada |
| `reason` | String nullable | No | Justificación del resultado o de la imposibilidad de verificarlo |

**Significado de los estados:**
- `PASS`: el criterio fue verificado y se cumple.
- `FAIL`: el criterio fue verificado y no se cumple.
- `INDETERMINATE`: no hay información suficiente para determinar si se cumple.
- `NOT_APPLICABLE`: el criterio no corresponde a las características del medio o a los requisitos del perfil.

**Restricciones:**
- Cada comprobación corresponde a un único criterio.
- `NOT_APPLICABLE` no significa que falten datos; expresa que el criterio no corresponde.
- La falta de información necesaria para verificar un criterio debe producir `INDETERMINATE`, no `PASS` ni `NOT_APPLICABLE`.
- Las comprobaciones conservan los valores esperados, observados y la justificación cuando están disponibles.

### 2.13 NORMALIZATION_VALIDATION_REPORT

Representa el informe de conformidad de un resultado técnico respecto de una versión concreta de un perfil.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `profile_id` | String | Sí | Identificador del perfil |
| `profile_version` | String | Sí | Versión del perfil evaluado |
| `checks` | Collection[NORMALIZATION_CHECK] | Sí | Colección no vacía, sin criterios duplicados |
| `status` | String | Derivado | `COMPLIANT`, `NON_COMPLIANT` o `INDETERMINATE` |

**Reglas para determinar el estado global:**
- Si alguna comprobación tiene estado `FAIL`, el informe es `NON_COMPLIANT`.
- Si no hay comprobaciones `FAIL`, pero existe al menos una `INDETERMINATE`, el informe es `INDETERMINATE`.
- Si todas las comprobaciones aplicables tienen estado `PASS` y las restantes son `NOT_APPLICABLE`, el informe es `COMPLIANT`.

**Restricciones:**
- El informe debe conservar todas las comprobaciones realizadas, incluso cuando existan incumplimientos.
- El estado global se calcula a partir de los estados individuales.
- La presencia de un incumplimiento prevalece sobre cualquier resultado indeterminado.
- El informe identifica inequívocamente la versión del perfil utilizada para la evaluación.

### 2.14 MEDIA_NORMALIZATION_RESULT

Representa el resultado integral de una operación de normalización audiovisual.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `execution` | NORMALIZATION_EXECUTION_RESULT | Sí | Resultado de la ejecución técnica |
| `validation_report` | NORMALIZATION_VALIDATION_REPORT nullable | No | Informe de conformidad, cuando la ejecución se completa |

**Restricciones:**
- Una ejecución `COMPLETED` requiere un informe de validación.
- Una ejecución `FAILED` no puede tener un informe de validación.
- El informe se genera únicamente cuando existe un resultado técnico que pueda evaluarse.
- La conformidad es independiente del éxito técnico de la ejecución.
- El estado `COMPLETED` representa la finalización de la ejecución técnica y no determina la conformidad del resultado.
- La conformidad se establece independientemente mediante el informe de validación.
- La implementación actual permite persistir un `MEDIA_ASSET` derivado junto con su informe, incluso cuando el resultado es `NON_COMPLIANT` o `INDETERMINATE`.
- La existencia de un activo derivado no implica que esté habilitado para su consumo. La política general de habilitación según el estado de conformidad está pendiente de definición.
- El activo original permanece inmutable, independientemente del resultado de la normalización.

### 2.15 Criterios de validación de normalización

El informe de conformidad contempla los siguientes criterios:

| Identificador | Criterio | Regla general |
|---|---|---|
| `container` | Contenedor | Verifica que el contenedor de salida coincida con el perfil. |
| `video_codec` | Códec de video | Verifica que el códec de salida coincida con el perfil. |
| `pixel_format` | Formato de píxel | Verifica el formato de píxel requerido. |
| `bit_depth` | Profundidad de bits | Verifica la profundidad de bits requerida. |
| `maximum_dimensions` | Dimensiones máximas | Verifica los límites sobre las dimensiones efectivas de presentación. |
| `frame_rate` | Frecuencia de cuadros | Verifica que la frecuencia de salida no supere el máximo del perfil. |
| `orientation_applied` | Orientación | Verifica que la salida no conserve una rotación residual pendiente de aplicar. |
| `display_aspect_ratio` | Relación de aspecto de presentación | Verifica la conservación del DAR entre origen y salida. |
| `no_upscaling` | Ausencia de ampliación artificial | Verifica que el proceso no amplíe artificialmente las dimensiones del original. |
| `audio_presence` | Presencia de audio | Verifica que se preserve la presencia o ausencia de una pista de audio. |
| `audio_codec` | Códec de audio | Verifica el códec requerido cuando el perfil lo especifica y el origen contiene audio. |
| `audio_sample_rate` | Frecuencia de muestreo | Verifica la frecuencia requerida cuando el perfil la especifica y el origen contiene audio. |

**Reglas complementarias:**
- Las dimensiones se evalúan considerando la orientación efectiva de presentación.
- Para rotaciones de 90 o 270 grados se intercambian ancho y alto. La geometría y el SAR deben interpretarse de acuerdo con esa orientación.
- La comparación de frecuencias de cuadros utiliza aritmética racional exacta.
- El DAR se calcula a partir de las dimensiones y del SAR, utilizando aritmética racional exacta.
- Si el SAR de origen o de salida es desconocido, la conservación del DAR es `INDETERMINATE`.
- La ausencia de audio en el original debe preservarse en la salida.
- Los requisitos de códec y frecuencia de muestreo de audio no se aplican cuando el original no contiene audio.
- La falta de información necesaria para comprobar un requisito produce `INDETERMINATE`.
- Los incumplimientos comprobados producen `FAIL`, aunque existan otros criterios indeterminados.

### 2.16 DELIVERY_DESTINATION

Representa un destino asociado a una participación para una eventual entrega individual futura.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `participation_id` | UUID | Sí | FK a PARTICIPATION |
| `channel` | Enum | Sí | EMAIL, INSTAGRAM, X o WHATSAPP |
| `value` | String | Sí | No vacío |
| `created_at` | Timestamp with timezone | Sí | Fecha de creación |
| `updated_at` | Timestamp with timezone | Sí | Fecha de última actualización |

**Restricciones:**
- Cada destino pertenece a una única participación.
- Una participación puede tener varios destinos, incluso varios del mismo canal.
- No existe una restricción de unicidad sobre `participation_id`.
- La clave foránea hacia `PARTICIPATION` establece eliminación en cascada.
- `updated_at` no puede ser anterior a `created_at`.
- El servicio de aplicación exige que la participación exista y esté vigente para crear, consultar o actualizar destinos.
- La actualización conserva `id`, `participation_id` y `created_at`.
- El destino no concede autorizaciones ni implica que se haya realizado una entrega o enviado una comunicación.

## 3. Relaciones principales

| Origen | Destino | Cardinalidad |
|---|---|---|
| SHOW_SCRIPT | SHOW_SCRIPT_SEGMENT | 1:N |
| SHOW_SCRIPT | FUNCTION | 1:N |
| FUNCTION | FUNCTION_TABLE | 1:N |
| FUNCTION_TABLE | PARTICIPATION | 1:N |
| FUNCTION | FUNCTION_SEGMENT | 1:N |
| SHOW_SCRIPT_SEGMENT | FUNCTION_SEGMENT | 1:N |
| FUNCTION | PARTICIPATION | 1:N |
| PARTICIPATION | AUTHORIZATION | 1:N |
| PARTICIPATION | DELIVERY_DESTINATION | 1:N |
| FUNCTION | MEDIA_ASSET | N:M |
| PARTICIPATION | MEDIA_ASSET | N:M |
| FUNCTION | PRODUCTION | 1:N |
| PRODUCTION | MEDIA_ASSET (entrada) | N:M |
| PRODUCTION | MEDIA_ASSET (resultado) | 1:N |
| MEDIA_ASSET | MEDIA_ASSET (derivación) | N:M |

## 4. Aspectos pendientes

No se definen todavía:

- Definición y documentación integral del modelo físico de almacenamiento. Existen implementaciones de persistencia SQLite para distintos componentes del dominio; este documento no especifica exhaustivamente sus esquemas, índices, restricciones físicas ni estrategias de almacenamiento.
- Entidades asociativas para representar las relaciones entre medios y producciones, funciones o participaciones cuando sean necesarias.
- Catálogos definitivos de tipos y finalidades.
- No se modela una identidad personal verificada de las personas participantes. El nombre descriptivo opcional se encuentra en evaluación y no constituye un requisito definido.
- Detalles de sincronización audiovisual.
- Persistencia de perfiles de normalización.
- Política de habilitación de activos derivados para su consumo según el resultado de conformidad.
- Ejecución automatizada de los jobs de normalización.

Los contratos de dominio y aplicación para la ejecución técnica de normalización y la validación de conformidad están definidos. FFprobe está integrado en la ingesta para la inspección técnica del contenido, y el adaptador FFmpeg para la normalización está implementado y probado. La persistencia SQLite de jobs de normalización, leases, informes de conformidad y activos derivados está implementada. Sigue pendiente la persistencia independiente de perfiles y versiones de normalización, así como un worker que coordine automáticamente la ejecución completa de los jobs. Los workers constituyen infraestructura de procesamiento que conecta la ingesta de la primera etapa con el procesamiento audiovisual posterior. Los resultados NON_COMPLIANT e INDETERMINATE se conservan para diagnóstico y no deben confundirse con resultados conformes. La existencia de un activo derivado no implica que esté habilitado para su consumo; la política general de habilitación según el estado de conformidad sigue pendiente de definición. El correo electrónico se modela como destino de entrega y no como identidad personal.
