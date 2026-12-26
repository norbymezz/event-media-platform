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

Representa la participación individual de una persona en una función.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `function_id` | UUID | Sí | FK a FUNCTION |
| `table_reference` | String | No | Identificación de mesa |
| `created_at` | Timestamp | Sí | Inicio de participación |

**Restricciones:**
- Cada participación pertenece a una función.
- En el alcance inicial representa a una persona.

### 2.6 AUTHORIZATION

Registra los permisos otorgados o denegados por una participación.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `participation_id` | UUID | Sí | FK a PARTICIPATION |
| `purpose` | String | Sí | Finalidad para la que se registra el consentimiento |
| `granted` | Boolean | Sí | Resultado del consentimiento |
| `recorded_at` | Timestamp | Sí | Fecha y hora del registro |

**Restricciones:**
- Cada autorización pertenece a una participación.
- Las autorizaciones se evalúan según la finalidad de uso.
- La entrega individual y la publicación pública son finalidades independientes.
- `granted` permite registrar tanto decisiones afirmativas como negativas.

### 2.7 MEDIA_ASSET

Representa un archivo audiovisual físico.

| Atributo | Tipo lógico | Obligatorio | Restricción |
|---|---|---|---|
| `id` | UUID | Sí | Clave primaria |
| `provenance` | String | Sí | Procedencia del archivo; no vacío |
| `created_at` | Timestamp | Sí | Fecha de incorporación |
| `derived_from` | Collection[UUID] | Sí | Identificadores de los activos de origen; colección vacía por defecto |
| `technical_metadata` | MediaTechnicalMetadata nullable | No | Características técnicas del archivo físico |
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
| `display_rotation_degrees` | Integer | Sí | Rotación residual de presentación: 0, 90, 180 o 270 grados, admitiendo valores negativos equivalentes |
| `sample_aspect_ratio_numerator` | Integer nullable | No | Numerador del SAR; mayor que cero cuando está informado |
| `sample_aspect_ratio_denominator` | Integer nullable | No | Denominador del SAR; mayor que cero cuando está informado |

La frecuencia de cuadros se representa mediante la relación entre numerador y denominador, evitando perder precisión en frecuencias fraccionarias.

La ausencia de pixel_format o bit_depth representa información no disponible, no un valor predeterminado. Los procesos que requieran verificar un perfil de normalización deberán comprobar que esos datos estén presentes. display_rotation_degrees representa la rotación residual de presentación indicada por los metadatos del archivo.

La relación de aspecto de píxel (SAR) se representa mediante `sample_aspect_ratio_numerator` y `sample_aspect_ratio_denominator`. Ambos atributos deben estar informados conjuntamente como enteros positivos o ser nulos conjuntamente cuando la información no esté disponible. El valor `1/1` representa píxeles cuadrados.

La relación de aspecto de presentación (DAR) se calcula mediante:

\[
DAR = \frac{width}{height} \times
\frac{sample\_aspect\_ratio\_numerator}
     {sample\_aspect\_ratio\_denominator}
\]

El cálculo debe utilizar aritmética racional exacta (`Fraction`), evitando conversiones a punto flotante.

SAR y DAR no son intercambiables: el primero describe la proporción de los píxeles y el segundo la proporción de la imagen presentada. Para verificar la conservación de la relación de aspecto durante la normalización se comparan los valores DAR del original y del resultado.

Si el SAR de origen no está disponible, no puede verificarse estrictamente esa conservación.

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
- `normalization_profile_version` solo puede informarse cuando existen metadatos técnicos.
- La versión del perfil identifica la configuración de normalización aplicada. Los parámetros completos del perfil no se duplican en cada activo.
- Las asociaciones con funciones, participaciones y producciones deberán permitir representar sus respectivas cardinalidades sin limitar artificialmente la reutilización de un activo.
- Un activo que informa `normalization_profile_version` debe derivar de al menos un activo de origen.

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
- Si el perfil no configura audio, no establece requisitos sobre la pista de audio.
- Si el perfil configura audio y el original contiene una pista de audio, la salida deberá cumplir esos parámetros.
- La política de orientación aplica la orientación indicada por los metadatos de origen.
- La política de escalado conserva la relación de aspecto y no permite ampliación artificial.

### 2.10 NORMALIZATION_RESULT

Representa el resultado técnico de una transformación audiovisual.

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
- La validación de conformidad corresponde al servicio de aplicación.
- Un resultado no conforme no debe registrarse como activo normalizado.

## 3. Relaciones principales

| Origen | Destino | Cardinalidad |
|---|---|---|
| SHOW_SCRIPT | SHOW_SCRIPT_SEGMENT | 1:N |
| SHOW_SCRIPT | FUNCTION | 1:N |
| FUNCTION | FUNCTION_SEGMENT | 1:N |
| SHOW_SCRIPT_SEGMENT | FUNCTION_SEGMENT | 1:N |
| FUNCTION | PARTICIPATION | 1:N |
| PARTICIPATION | AUTHORIZATION | 1:N |
| FUNCTION | MEDIA_ASSET | N:M |
| PARTICIPATION | MEDIA_ASSET | N:M |
| FUNCTION | PRODUCTION | 1:N |
| PRODUCTION | MEDIA_ASSET (entrada) | N:M |
| PRODUCTION | MEDIA_ASSET (resultado) | 1:N |
| MEDIA_ASSET | MEDIA_ASSET (derivación) | N:M |

## 4. Aspectos pendientes

No se definen todavía:

- Modelo físico de almacenamiento.
- Entidades asociativas para representar las relaciones entre medios y producciones, funciones o participaciones cuando sean necesarias.
- Catálogos definitivos de tipos y finalidades.
- Gestión de identidad de las personas participantes.
- Detalles de sincronización audiovisual.
- Historial de modificaciones de autorizaciones.

Estos aspectos se incorporarán cuando sean necesarios para los contratos o la implementación.
