# Modelo conceptual del dominio

## 1. Propósito

Este documento define el modelo conceptual de Event Media Platform y registra las entidades, relaciones y criterios de diseño acordados.

El modelo representa tanto la planificación de un espectáculo como su ejecución efectiva y el procesamiento posterior de los medios audiovisuales.

## 2. Entidades

| Entidad | Responsabilidad |
|---|---|
| `SHOW_SCRIPT` | Representa una versión determinada del guion preestablecido del espectáculo. |
| `SHOW_SCRIPT_SEGMENT` | Representa un componente previsto del guion: canción, número artístico o transición. |
| `FUNCTION` | Representa una realización concreta del espectáculo. |
| `FUNCTION_SEGMENT` | Registra la ocurrencia de un segmento durante una función concreta. |
| `PARTICIPATION` | Representa la participación individual de una persona en una función. |
| `AUTHORIZATION` | Registra los permisos otorgados o denegados por una participación. |
| `DELIVERY_DESTINATION` | Registra un destino asociado a una participación para una entrega individual futura. |
| `MEDIA_ASSET` | Representa un archivo audiovisual físico. |
| `PRODUCTION` | Representa una producción audiovisual asociada a una función. |
| `NORMALIZATION_PROFILE` | Define una configuración inmutable y versionada de normalización audiovisual. |
| `NORMALIZATION_RESULT` | Contiene el contenido transformado y los metadatos técnicos de origen y salida. |
| `NORMALIZATION_EXECUTION_RESULT` | Representa el resultado de la ejecución técnica de normalización. |
| `NORMALIZATION_CHECK` | Representa la comprobación individual de un criterio de conformidad. |
| `NORMALIZATION_VALIDATION_REPORT` | Reúne las comprobaciones y determina el estado global de conformidad respecto de un perfil. |
| `MEDIA_NORMALIZATION_RESULT` | Integra el resultado de ejecución técnica y el informe de validación, cuando corresponde. |

`MEDIA_NORMALIZER` es un puerto de aplicación y no una entidad del dominio.

## 3. Relaciones

```mermaid
erDiagram
    SHOW_SCRIPT ||--o{ SHOW_SCRIPT_SEGMENT : defines
    SHOW_SCRIPT ||--o{ FUNCTION : governs

    FUNCTION ||--o{ FUNCTION_SEGMENT : records
    SHOW_SCRIPT_SEGMENT ||--o{ FUNCTION_SEGMENT : originates

    FUNCTION ||--o{ PARTICIPATION : contains
    FUNCTION }o--o{ MEDIA_ASSET : receives

    PARTICIPATION ||--o{ AUTHORIZATION : grants
    PARTICIPATION ||--o{ DELIVERY_DESTINATION : has
    PARTICIPATION }o--o{ MEDIA_ASSET : contributes

    FUNCTION ||--o{ PRODUCTION : generates
    PRODUCTION }o--o{ MEDIA_ASSET : uses
    PRODUCTION ||--o{ MEDIA_ASSET : generates

    MEDIA_ASSET }o--o{ MEDIA_ASSET : derives
```

## 4. Criterios establecidos

### 4.1 SHOW_SCRIPT

Representa una versión determinada del guion preestablecido del espectáculo.

Contiene la estructura prevista, independientemente de las variaciones que puedan producirse durante una función.

Una modificación del espectáculo genera una nueva versión del guion. Las funciones anteriores conservan la referencia a la versión que utilizaron.

El guion puede contener:
- Orden previsto de canciones y números artísticos.
- Transiciones.
- Duraciones estimadas de los segmentos.
- Posiciones temporales relativas, derivadas del orden y las duraciones estimadas.
- Referencias a cambios de sonido e iluminación, cuando estén documentados.

### 4.2 SHOW_SCRIPT_SEGMENT

Representa un componente individual del guion.

Puede corresponder a:
- Una canción.
- Un número artístico.
- Una transición.
- Otro segmento identificable del espectáculo.

Registra su posición en la secuencia y su duración estimada. Su posición temporal relativa dentro del espectáculo se obtiene acumulando las duraciones estimadas de los segmentos anteriores, según el orden previsto.

### 4.3 FUNCTION

Identifica una realización concreta del espectáculo.

Cada función referencia la versión del guion utilizada.

Información temporal prevista:
- `scheduled_at`: fecha y hora programadas de inicio.

Información temporal efectiva:
- `started_at`: fecha y hora reales de inicio.
- `ended_at`: fecha y hora reales de finalización.

Las diferencias entre planificación y ejecución no modifican el guion original.

### 4.4 FUNCTION_SEGMENT

Representa el seguimiento de cada segmento previsto del guion durante una función.

Al crear una función, se generan sus registros de seguimiento a partir de los segmentos del guion utilizado.

Cada registro permite:
- Identificar el segmento previsto.
- Indicar si fue completado.
- Registrar automáticamente la fecha y hora de finalización al marcarlo como completado.

El seguimiento se realiza mediante una lista de control durante el espectáculo.

Las variaciones o irregularidades que puedan producirse se resolverán según las necesidades concretas, sin incorporar mecanismos específicos en esta etapa.

### 4.5 PARTICIPATION

Representa la participación individual de una persona en una función.

En el alcance inicial:
- Una persona inicia la participación mediante el QR de una mesa.
- La persona registra las decisiones de autorización correspondientes al uso de su imagen y voz.
- Puede grabar directamente desde el navegador mediante la cámara del dispositivo.

La interfaz del espectador prioriza la captura directa y no ofrece la selección de archivos previamente grabados. El soporte interno de ingesta de archivos se conserva para pruebas e integraciones.

La participación se identifica mediante la combinación de una referencia anónima y opaca del navegador, la función y la mesa.

Para cada combinación de esos tres elementos puede existir como máximo una participación vigente.

Cuando una persona inicia otra participación desde el mismo origen:
- El sistema detecta la participación vigente.
- La interfaz informa de su existencia y solicita confirmación explícita antes de reemplazarla.
- Si se confirma el reemplazo, la participación anterior se conserva como registro histórico, pero deja de estar vigente.
- La nueva participación pasa a ser la vigente.
- La sustitución de la anterior y la creación de la nueva deben realizarse como una única operación atómica.

Una participación sustituida no puede utilizarse para iniciar nuevas operaciones, registrar autorizaciones ni incorporar nuevos medios.

La referencia del navegador es opaca y no contiene directamente información personal identificable.

La participación constituye el vínculo entre la persona, sus autorizaciones y los medios que aporta.

### 4.6 AUTHORIZATION

Registra las decisiones de autorización otorgadas o denegadas por una participación.

Las autorizaciones deben permitir determinar qué usos están habilitados para los medios asociados.

Las finalidades iniciales son:
- `INDIVIDUAL_DELIVERY`: procesamiento y entrega individual.
- `PUBLICATION`: publicación pública.

Ambas finalidades son independientes. Una decisión para una finalidad no modifica el estado de autorización de la otra.

Cada decisión registra:
- `participation_id`: participación a la que corresponde.
- `purpose`: finalidad de la autorización.
- `granted`: indica si el permiso fue otorgado o denegado.
- `recorded_at`: fecha y hora del registro.
- `decision_sequence`: secuencia que determina el orden de las decisiones.

La secuencia debe ser estrictamente creciente para cada combinación de `participation_id` y `purpose`. Su asignación y la persistencia de la decisión deben constituir una única operación atómica.

La decisión vigente para una finalidad es la que tiene el mayor `decision_sequence` dentro de esa combinación.

Por lo tanto:
- Una denegación posterior prevalece sobre un otorgamiento anterior.
- Un otorgamiento posterior prevalece sobre una denegación anterior.
- Las decisiones de finalidades diferentes mantienen secuencias independientes.
- La fecha y hora de registro no se utiliza para resolver el orden cuando existen decisiones sucesivas.

La autorización para procesamiento y entrega individual es independiente de la autorización para publicación pública.

La publicación debe verificar que los permisos vigentes cubran el destino correspondiente.

### 4.7 MEDIA_ASSET

Representa un único archivo físico audiovisual.

Criterios:
- Cada archivo tiene identidad propia.
- Distintos archivos pueden representar versiones del mismo contenido.
- Registra su procedencia al incorporarse al sistema.
- Puede derivar de uno o varios medios anteriores.
- Puede ser original, intermedio o resultado de una producción.
- Los medios originales y los generados utilizan la misma entidad.
- Puede registrar metadatos técnicos que describen las características reales del archivo.
- Puede registrar la versión del perfil de normalización aplicado.

Los metadatos técnicos comprenden:
- Contenedor.
- Duración.
- Códec, dimensiones, frecuencia de cuadros, formato de píxel, profundidad de bits y rotación residual de presentación del video.
- Códec y frecuencia de muestreo de audio, cuando exista una pista de audio.

Aclaraciones sobre los metadatos de video:
- pixel_format y bit_depth pueden ser nulos cuando la fuente de inspección no proporciona esa información. Su ausencia no implica un valor predeterminado.
- display_rotation_degrees representa la rotación residual indicada por los metadatos de presentación del archivo. Sus valores admitidos son 0, 90, 180, 270, -90, -180 y -270.
- `sample_aspect_ratio_numerator` y `sample_aspect_ratio_denominator` representan conjuntamente la relación de aspecto de los píxeles (SAR). Ambos deben estar informados como enteros positivos o ambos deben ser nulos cuando la información no esté disponible.
- Un SAR de `1/1` representa píxeles cuadrados.
- La relación de aspecto de presentación (DAR) se obtiene combinando las dimensiones del video con su SAR:

  \[
  DAR = \frac{width}{height} \times
  \frac{sample\_aspect\_ratio\_numerator}
       {sample\_aspect\_ratio\_denominator}
  \]

- SAR y DAR representan propiedades diferentes. La conservación de la relación de aspecto de la imagen durante la normalización debe evaluarse comparando el DAR del original con el del resultado, y no únicamente sus dimensiones.
- Cuando el SAR de origen no está disponible, no puede verificarse estrictamente la conservación del DAR.
- Los procesos que deban verificar el cumplimiento de un perfil de normalización tendrán que comprobar que el formato de píxel y la profundidad de bits estén informados.

Todo archivo que tenga metadatos técnicos debe contar con información de video. La información de audio es opcional.

La versión del perfil de normalización identifica la configuración aplicada al generar un archivo derivado. No reemplaza los metadatos técnicos del archivo resultante ni implica almacenar nuevamente todos los parámetros del perfil.

Todo archivo que informe una versión de perfil de normalización debe derivar de al menos un archivo de origen.

La ausencia de metadatos técnicos no impide registrar un archivo cuando todavía no se dispone de esa información.

Procedencias iniciales consideradas:

| Identificador | Procedencia |
|---|---|
| `SPECTATOR_UPLOAD` | Archivo aportado por un espectador. |
| `SHOW_RECORDING` | Grabación del espectáculo. |
| `CONSOLE_AUDIO` | Audio proveniente de la consola. |
| `SYSTEM_GENERATED` | Archivo generado por la plataforma. |

La lista es extensible y no implica un catálogo cerrado.

La relación de derivación permite conservar la trazabilidad entre archivos originales, intermedios y resultados.

### 4.8 PRODUCTION

Representa una producción audiovisual asociada a una función.

Una producción:
- Utiliza uno o varios medios audiovisuales.
- Puede reutilizar medios utilizados en otras producciones.
- Genera uno o varios medios resultantes.
- Mantiene la relación con los archivos utilizados y los resultados generados.

Los archivos de entrada y salida se representan mediante `MEDIA_ASSET`.

La relación entre producción y medios deberá permitir registrar posteriormente el papel de cada medio, su orden y los parámetros de composición utilizados.

### 4.9 Normalización audiovisual

La normalización audiovisual comprende tres responsabilidades diferenciadas:

1. Ejecución técnica de la transformación y obtención de metadatos.
2. Validación de conformidad respecto de un perfil.
3. Registro eventual del archivo resultante como un nuevo `MEDIA_ASSET`.

Estas responsabilidades utilizan los siguientes contratos.

#### NORMALIZATION_PROFILE

Define una configuración inmutable y versionada de normalización audiovisual.

Establece:
- Contenedor de salida.
- Códec y parámetros de video.
- Formato de píxel y profundidad de bits.
- Límites dimensionales y temporales.
- Requisitos de audio, cuando correspondan.
- Políticas de orientación y escalado.

La combinación de `profile_id` y `version` identifica una configuración determinada.

Los requisitos de códec y frecuencia de muestreo de audio deben estar definidos conjuntamente o ambos ausentes.

Cuando el perfil no establece requisitos específicos de audio, no se imponen restricciones sobre el códec ni la frecuencia de muestreo. Sin embargo, debe preservarse la presencia o ausencia de una pista de audio.

Cuando el original no contiene audio, el proceso no debe generar una pista artificial.

#### NORMALIZATION_RESULT

Contiene el resultado técnico de la transformación:

- `content`: bytes del archivo transformado.
- `source_metadata`: metadatos técnicos del archivo original.
- `output_metadata`: metadatos técnicos del archivo resultante.

No representa un `MEDIA_ASSET`, no implica persistencia ni registra relaciones de procedencia.

Tampoco determina la conformidad del resultado. Esta responsabilidad corresponde al servicio de aplicación encargado de validar los metadatos respecto del perfil solicitado.

#### MEDIA_NORMALIZER

Es un puerto de aplicación que define la operación de normalización.

Recibe el contenido original y un `NORMALIZATION_PROFILE`, y devuelve un `NORMALIZATION_EXECUTION_RESULT`.

Su implementación se encarga de realizar la transformación y obtener los metadatos técnicos necesarios. No almacena archivos, registra activos ni determina la conformidad respecto del perfil.

La integración concreta con herramientas de procesamiento e inspección audiovisual constituye una responsabilidad de infraestructura.

#### NORMALIZATION_EXECUTION_RESULT

Representa el resultado de la ejecución técnica de normalización.

Contiene:
- `status`: estado de la ejecución (`COMPLETED` o `FAILED`).
- `normalization_result`: resultado técnico, cuando la ejecución se completa.
- `failure_reason`: motivo del fallo, cuando la ejecución falla.

Se establecen las siguientes invariantes:

- Una ejecución `COMPLETED` debe contener un `NORMALIZATION_RESULT` y no debe contener `failure_reason`.
- Una ejecución `FAILED` debe contener `failure_reason` y no debe contener un `NORMALIZATION_RESULT`.

La finalización de la ejecución técnica no implica que el archivo resultante cumpla el perfil solicitado.

#### NORMALIZATION_CHECK

Representa la comprobación individual de un criterio de conformidad.

Contiene:
- `criterion_id`: identificador del criterio evaluado.
- `status`: estado de la comprobación.
- `expected`: condición o valor esperado.
- `observed`: valor observado.
- `reason`: explicación del resultado, cuando corresponda.

Los estados posibles son:

| Estado | Significado |
|---|---|
| `PASS` | El criterio se cumple. |
| `FAIL` | El criterio no se cumple. |
| `INDETERMINATE` | No hay información suficiente para determinar su cumplimiento. |
| `NOT_APPLICABLE` | El criterio no corresponde al caso evaluado. |

`NOT_APPLICABLE` no debe utilizarse para representar información desconocida o ausente. La falta de información necesaria para evaluar un criterio produce `INDETERMINATE`.

#### NORMALIZATION_VALIDATION_REPORT

Reúne las comprobaciones realizadas sobre el resultado de una ejecución respecto de una versión determinada de un perfil.

Contiene:
- `profile_id`.
- `profile_version`.
- `checks`: conjunto de comprobaciones individuales.
- Estado global de conformidad.

El conjunto de comprobaciones no puede estar vacío y no puede contener identificadores de criterio duplicados.

El estado global se determina mediante las siguientes reglas:

- Si al menos una comprobación tiene estado `FAIL`, el resultado global es `NON_COMPLIANT`.
- Si no hay comprobaciones `FAIL`, pero al menos una tiene estado `INDETERMINATE`, el resultado global es `INDETERMINATE`.
- Si todas las comprobaciones aplicables tienen estado `PASS` y las restantes tienen estado `NOT_APPLICABLE`, el resultado global es `COMPLIANT`.

El informe conserva todas las comprobaciones realizadas, incluso cuando alguna de ellas detecta un incumplimiento.

#### MEDIA_NORMALIZATION_RESULT

Integra el resultado de ejecución técnica y el informe de validación, cuando corresponde.

Contiene:
- `execution`: resultado de la ejecución técnica.
- `validation_report`: informe de conformidad, cuando la ejecución se completó.

Se establecen las siguientes invariantes:

- Una ejecución `COMPLETED` debe contar con un informe de validación.
- Una ejecución `FAILED` no puede contar con un informe de validación.

El resultado global de conformidad se obtiene del informe, no del estado de ejecución técnica.

El estado `COMPLETED` indica que la ejecución técnica finalizó y no determina por sí mismo la conformidad del resultado.

El estado global de conformidad se obtiene del informe de validación. La implementación permite persistir el nuevo `MEDIA_ASSET` derivado junto con su informe, incluso cuando el resultado es `NON_COMPLIANT` o `INDETERMINATE`; en esos casos, se conserva para diagnóstico y no se habilita como material normalizado para la segunda etapa. Solo los resultados `COMPLIANT` cumplen la condición de disponibilidad como material normalizado.

La disponibilidad del activo derivado como material normalizado para la segunda etapa requiere un informe `COMPLIANT`. Esta condición no implica autorización para entrega individual, composición o publicación; las políticas correspondientes permanecen pendientes de definición.

#### Criterios de validación

La aplicación verifica los metadatos de origen y salida mediante los siguientes criterios:

| Criterio | Comprobación |
|---|---|
| Contenedor | El contenedor de salida corresponde al definido por el perfil. |
| Códec de video | El códec de salida cumple el requisito del perfil. |
| Formato de píxel | El formato de píxel de salida cumple el requisito del perfil. |
| Profundidad de bits | La profundidad de bits de salida cumple el requisito del perfil. |
| Dimensiones | Las dimensiones efectivas de salida, considerando la orientación, respetan los límites del perfil. |
| Frecuencia de cuadros | La frecuencia de cuadros de salida cumple los límites establecidos por el perfil. |
| Orientación | La orientación del contenido está aplicada y no quedan metadatos de rotación residual en la salida. |
| Conservación DAR | La relación de aspecto de presentación del contenido se conserva entre origen y salida. |
| No ampliación artificial | El proceso no incrementa artificialmente las dimensiones respecto de la geometría de origen. |
| Presencia de audio | Se preserva la presencia o ausencia de una pista de audio. |
| Códec de audio | Cuando el perfil lo exige y el origen contiene audio, el códec de salida cumple el requisito. |
| Frecuencia de muestreo | Cuando el perfil lo exige y el origen contiene audio, la frecuencia de muestreo de salida cumple el requisito. |

Las comprobaciones deben distinguir entre incumplimientos, información insuficiente y criterios no aplicables.

#### Reglas de geometría y relación de aspecto

La relación de aspecto de presentación (DAR) se calcula a partir de las dimensiones del video y de su relación de aspecto de píxel (SAR):

DAR = (width / height) × SAR

Los cálculos deben conservar la precisión racional mediante `Fraction`, sin conversiones intermedias a punto flotante.

No debe inferirse un SAR de `1/1` cuando la información no está disponible.

La geometría utilizada para calcular el DAR debe considerar la orientación efectiva del contenido. Para rotaciones de 90° o 270°, deben intercambiarse las dimensiones y ajustarse el SAR de acuerdo con la orientación presentada.

Si no se dispone del SAR necesario para alguno de los archivos, la conservación del DAR debe evaluarse como `INDETERMINATE`.

Si ambos DAR pueden calcularse y son diferentes, el criterio resulta `FAIL`. Si son iguales, resulta `PASS`, aunque hayan cambiado las dimensiones y el SAR.

#### Registro del archivo normalizado

El resultado de una normalización puede registrarse como un nuevo `MEDIA_ASSET` derivado, independientemente de que el informe de conformidad resulte `COMPLIANT`, `NON_COMPLIANT` o `INDETERMINATE`.

Al hacerlo:
- Se conserva el archivo original sin modificaciones.
- El nuevo activo tiene identidad propia.
- Se registra su procedencia mediante `derived_from`.
- Se registra la versión del perfil de normalización aplicado.
- Se conservan los metadatos técnicos reales del archivo resultante.
- Se registra la referencia física del archivo derivado mediante `storage_key`.

Cada intento de normalización utiliza un espacio de almacenamiento aislado, identificado por el trabajo y su token de ejecución.

La finalización del trabajo persiste transaccionalmente su estado, el informe de conformidad, el activo derivado, las relaciones de derivación y su referencia física. La disponibilidad del activo derivado como material normalizado para la segunda etapa requiere un informe `COMPLIANT`. Esta condición no implica autorización para entrega individual, composición o publicación; las políticas correspondientes permanecen pendientes de definición.

La normalización no modifica ni reemplaza el activo original. Un fallo de ejecución o un resultado no conforme no invalida ni elimina una ingesta original exitosa.

El adaptador concreto `FFmpegMediaNormalizer` ejecuta FFmpeg para producir archivos normalizados. La ejecución automática y coordinada de los trabajos mediante un worker permanece pendiente.

### 4.10 DELIVERY_DESTINATION

Registra un destino asociado a una participación para una eventual entrega individual futura.

Cada destino contiene:
- `id`: identificador UUID propio.
- `participation_id`: identificador de la participación asociada.
- `channel`: canal de destino.
- `value`: valor del destino, que no puede estar vacío.
- `created_at`: fecha y hora de creación.
- `updated_at`: fecha y hora de la última actualización.

Los canales contemplados son `EMAIL`, `INSTAGRAM`, `X` y `WHATSAPP`.

Una participación puede tener varios destinos, incluso del mismo canal. El modelo no impone unicidad sobre `participation_id`.

El servicio de aplicación exige que la participación exista y continúe vigente para crear, consultar o actualizar sus destinos. Una actualización conserva la identidad del destino, su participación asociada y su fecha de creación.

La persistencia SQLite establece una clave foránea hacia `PARTICIPATION` con eliminación en cascada.

El registro de un destino no concede autorizaciones ni implica que se haya realizado una entrega o enviado una comunicación. La disponibilidad de un destino es independiente de las decisiones registradas en `AUTHORIZATION`.

Que `value` no esté vacío no implica que se haya validado la sintaxis de una dirección de correo electrónico. Esa validación debe realizarse en la capa de aplicación. El registro tampoco implica que se haya enviado un correo, generado un enlace o completado una entrega.

## 5. Modelo temporal

El modelo distingue tres niveles temporales.

### 5.1 Planificación

Información prevista en el guion:
- Orden de los segmentos.
- Duraciones estimadas.
- Posiciones temporales relativas derivadas del orden y las duraciones estimadas.

### 5.2 Ejecución

Información efectiva de cada función:
- Inicio y finalización de la función.
- Seguimiento del cumplimiento de los segmentos previstos.
- Fecha y hora de finalización de cada segmento confirmado.

### 5.3 Marcas temporales adicionales

Se contempla incorporar referencias temporales específicas asociadas a segmentos, medios y acontecimientos del espectáculo.

Estas marcas podrán utilizarse posteriormente para:
- Afinar la sincronización audiovisual.
- Identificar momentos relevantes.
- Comparar ejecuciones.
- Obtener métricas temporales y operativas.

No se define todavía una entidad específica para estas marcas.

## 6. Alcance inicial del sistema

La primera etapa comprende la participación del espectador, las autorizaciones, la captura directa desde el navegador y la ingesta del archivo original.

Incluye:

- Una participación individual por espectador, sin requerir inicialmente una identidad personal verificada.
- Identificación de la mesa mediante QR; el servidor determina la función activa al recibir la solicitud.
- Una participación vigente como máximo para cada combinación de referencia anónima del navegador, función y mesa.
- Detección de una participación vigente cuando se intenta iniciar otra desde el mismo origen.
- Confirmación explícita antes de reemplazar una participación existente.
- Reemplazo atómico: la participación anterior se conserva históricamente, deja de estar vigente y la nueva pasa a ser la vigente.
- Imposibilidad de utilizar participaciones sustituidas para nuevas autorizaciones o ingestas de medios.
- Captura y grabación directa desde el navegador, incluyendo el acceso a la cámara del dispositivo.
- Ingesta y conservación del archivo original aportado por el espectador.
- Asociación del material del espectador con la función correspondiente.
- Registro de destinos para una eventual entrega individual futura.

La interfaz del espectador no ofrece la carga de videos previamente grabados. El soporte interno de ingesta de archivos permanece disponible para pruebas e integraciones.

La segunda etapa comprende el procesamiento audiovisual posterior:

- Normalización de los archivos.
- Asociación del material del espectador con medios del espectáculo.
- Sincronización audiovisual.
- Composición y generación de un recuerdo individual.
- Entrega mediante enlace compartible.
- Publicación individual no listada en YouTube, sujeta a las autorizaciones correspondientes.

La participación múltiple y los usos promocionales colectivos quedan fuera del alcance inicial.

## 7. Principios arquitectónicos

- El dominio no depende de cámaras, OBS ni de una fuente audiovisual específica.
- Los medios se identifican por su naturaleza y procedencia, no por la tecnología que los captura.
- La captura y la producción audiovisual son procesos desacoplados.
- La sincronización debe conservar referencias temporales y niveles de confianza.
- La producción puede realizarse de manera diferida.
- Los medios originales deben conservarse para permitir reprocesamiento.
- Las autorizaciones se verifican según el destino de cada producción.
- Las funciones históricas mantienen la versión del guion que utilizaron.

## 8. Formalización del modelo

El modelo conceptual se complementa con:

- `docs/logical-model.md`: atributos, tipos, identificadores, relaciones y restricciones del modelo lógico.
- `contracts/json-schema/`: contratos JSON Schema para las estructuras de datos formalizadas mediante estos esquemas.
- `scripts/validate-json-schemas.py`: validación estructural de los esquemas y sus instancias de ejemplo.

Las restricciones que involucran varias entidades, como integridad referencial, cardinalidades y pertenencia de segmentos a una versión del guion, deberán validarse en la capa de dominio.

La existencia de una definición conceptual o de un contrato de aplicación no implica necesariamente que exista un JSON Schema correspondiente.

## 9. Estado de implementación

La implementación actual comprende dos áreas funcionales: ingesta de medios aportados por espectadores y contratos de normalización audiovisual con validación de conformidad.

### 9.1 Ingesta de medios

La primera funcionalidad vertical implementada corresponde a la ingesta de videos aportados por espectadores.

El flujo comprende:

1. Verificación de la existencia y vigencia de la participación.
2. Verificación de autorización vigente para `INDIVIDUAL_DELIVERY`.
3. Validación del contenido recibido.
4. Conservación del archivo original sin modificaciones.
5. Registro de un `MEDIA_ASSET` con procedencia `SPECTATOR_UPLOAD`.
6. Asociación del activo con la participación.

Una participación sustituida no puede incorporar nuevos medios, aunque conserve autorizaciones históricas.

La autorización para `PUBLICATION` es independiente y no condiciona la ingesta ni la entrega individual.

La ingesta se implementa mediante un servicio de aplicación que coordina contratos independientes de validación del contenido, almacenamiento y persistencia transaccional de activos y asociaciones con participaciones. El repositorio SQLite reserva la participación mediante una transacción de escritura y establece una vigencia máxima de 60 minutos. Al confirmar, vuelve a comprobar la vigencia de la participación, la última decisión de autorización para `INDIVIDUAL_DELIVERY` y la inexistencia de otro original aportado por espectadores. La inserción del activo, su asociación y la eliminación de la reserva se realizan en una misma transacción SQLite.

El servicio admite `ingest_stream()` para recibir un flujo reposicionable. Comprueba la participación y la autorización vigente, valida el contenido y reposiciona el flujo antes de almacenarlo. La interfaz `ingest()` para contenido recibido como `bytes` se conserva como operación compatible.

La validación audiovisual por streaming utiliza `FFprobeMediaContentValidator`. El adaptador copia el flujo a un archivo temporal por bloques para permitir su inspección mediante FFprobe; elimina ese archivo temporal al finalizar, incluso si se produce un error.

El almacenamiento físico local admite escritura por bloques y devuelve un recibo con el tamaño en bytes y la huella SHA-256 calculados durante la escritura. La operación evita sobrescribir archivos existentes y utiliza archivos temporales antes de publicar el resultado.

Ante fallos, el servicio intenta ejecutar todas las compensaciones necesarias, incluso si alguna falla. Los errores de compensación se acumulan y se conservan junto con el error original.

La persistencia del activo, su asociación con la participación y la liberación de la reserva son atómicas dentro de SQLite. El almacenamiento físico no forma parte de esa transacción: si falla la confirmación, el servicio intenta eliminar el archivo almacenado y liberar la reserva. El endpoint HTTP de carga verifica la sesión, la propiedad del navegador y la vigencia de la participación; la autorización individual y la exclusividad del original se verifican en el repositorio transaccional durante la reserva y la confirmación. El circuito integral de captura e ingesta se verificó desde dispositivos móviles tanto en la red Wi-Fi local como mediante datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal.

### 9.2 Normalización audiovisual

Se encuentran implementados los contratos de dominio y aplicación para:

- Definición de perfiles de normalización.
- Representación del resultado técnico de normalización.
- Representación del estado de ejecución.
- Comprobaciones individuales de conformidad.
- Informes de validación respecto de un perfil.
- Integración del resultado de ejecución y del informe de validación.

El servicio de aplicación realiza las comprobaciones de conformidad sobre los metadatos de origen y salida, incluyendo geometría orientada, conservación de DAR y requisitos de audio.

La validación distingue entre resultados conformes, no conformes e indeterminados.

La validación técnica del contenido durante la ingesta utiliza FFprobe mediante `FFprobeMediaContentValidator`. La normalización efectiva se implementa mediante `FFmpegMediaNormalizer`, que ejecuta FFmpeg y verifica los metadatos de salida respecto del perfil solicitado.

La persistencia de trabajos de normalización está implementada en SQLite, incluyendo estados, leases de ejecución, recuperación de trabajos cuyo lease venció e informes de conformidad. La finalización persiste transaccionalmente el estado del trabajo, el informe, el activo derivado, las relaciones de derivación y su `storage_key`. El adaptador concreto de FFmpeg está implementado y probado. La ejecución automática de los trabajos mediante workers y la persistencia de perfiles y sus versiones como entidades independientes siguen pendientes.

### 9.3 Infraestructura y persistencia

Se encuentra implementada una infraestructura SQLite para:

- Funciones.
- Asociaciones entre funciones y QR (mesas).
- Participaciones.
- Autorizaciones e historial de decisiones.
- Destinos de entrega asociados a participaciones.
- Activos audiovisuales.
- Asociaciones N:M entre participaciones y activos audiovisuales.
- Relaciones ordenadas de derivación entre activos audiovisuales.
- Trabajos persistentes de normalización audiovisual, con estados, leases e informes de conformidad.
- Referencias físicas (`storage_key`) de los activos derivados.

La provisión de funciones y sus QR (mesas) es transaccional e idempotente. La configuración se identifica mediante el guion, el horario programado y el conjunto de referencias QR. Los horarios se normalizan a UTC y las provisiones repetidas conservan el estado de habilitación de los QR existentes.

Cada QR se habilita o deshabilita independientemente para cada función. Un QR deshabilitado no admite nuevas participaciones ni reemplazos en esa función. La deshabilitación no invalida ni modifica las participaciones históricas existentes.

La persistencia de participaciones garantiza la exclusividad de una participación vigente por origen, permite su creación condicional y realiza reemplazos atómicos conservando el historial.

La persistencia de autorizaciones conserva cada decisión asociada a su participación y finalidad. La secuencia de decisiones se asigna de forma creciente e independiente por finalidad, y permite determinar el permiso vigente sin eliminar el historial.

El punto de entrada ejecutable y la interfaz web Flask están implementados. El circuito integral de captura e ingesta se verificó desde dispositivos móviles mediante Wi-Fi local y datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal. Este túnel permitió las pruebas de acceso externo, pero no constituye un despliegue permanente.

Las pruebas automatizadas incluyen verificaciones de concurrencia para el registro de decisiones de autorización.

La interfaz web permite finalizar una participación después de recibir el video, siempre que exista una decisión explícita para `PUBLICATION` y se registre un destino de correo electrónico. La decisión puede ser de concesión o de denegación y permanece independiente de `INDIVIDUAL_DELIVERY`. El correo se crea o actualiza como destino de entrega individual futura. Esta operación no envía correos ni genera enlaces o producciones. El flujo fue verificado manualmente desde un teléfono móvil. La cobertura HTTP automatizada del camino exitoso de finalización y de la validación de direcciones de correo electrónico está pendiente.

Continúan pendientes:

**Operación y acceso**
- La generación, administración e impresión de códigos QR físicos.
- La definición de hosting, dominio, seguridad y despliegue permanente, si se decide realizarlo. El acceso mediante datos móviles ya fue probado con un Quick Tunnel temporal.
- La implementación de un mecanismo controlado para reiniciar los datos de prueba, sin borrar indiscriminadamente la información persistente.

**Experiencia y captura desde dispositivos móviles**
- Centrar la vista previa de captura y ajustar su tamaño y posición a la pantalla.
- Mejorar la accesibilidad de los botones.
- Ocultar o deshabilitar en la interfaz del espectador la selección de videos pregrabados, priorizando la captura directa desde la cámara. El soporte interno de ingesta de archivos se conserva.

**Ingesta y entrega**
- Validar en el servidor la sintaxis de las direcciones de correo electrónico.
- Incorporar pruebas HTTP del camino exitoso de finalización y del rechazo de direcciones inválidas.
- Implementar el envío efectivo del enlace individual por correo electrónico.

**Infraestructura de procesamiento audiovisual**
- Persistir los perfiles de normalización y sus versiones como entidades independientes.

**Política y etapa audiovisual posterior**
- Definir la política de habilitación de activos derivados para entrega individual, composición y publicación.
- Implementar la sincronización audiovisual.
- Implementar la composición y generación de producciones individuales.
