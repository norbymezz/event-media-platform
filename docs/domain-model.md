# Modelo conceptual del dominio

## 1. Propósito

Este documento define el modelo conceptual de Event Media Platform y registra las entidades, relaciones y reglas fundamentales del dominio.

El modelo representa la planificación de un espectáculo, su ejecución efectiva, la participación de espectadores y el procesamiento posterior de los medios audiovisuales.

## 2. Entidades

| Entidad | Responsabilidad |
|---|---|
| `SHOW_SCRIPT` | Representa una versión determinada del guion preestablecido del espectáculo. |
| `SHOW_SCRIPT_SEGMENT` | Representa un componente previsto del guion: canción, número artístico o transición. |
| `FUNCTION` | Representa una realización concreta del espectáculo. |
| `FUNCTION_TABLE` | Representa una mesa habilitada para participar en una función. |
| `FUNCTION_SEGMENT` | Registra la ocurrencia de un segmento durante una función concreta. |
| `PARTICIPATION` | Representa la participación individual de una persona en una función. |
| `AUTHORIZATION` | Registra las decisiones de autorización de una participación. |
| `DELIVERY_DESTINATION` | Registra un destino asociado a una participación para una eventual entrega individual. |
| `MEDIA_ASSET` | Representa un archivo audiovisual identificado dentro del sistema. |
| `PRODUCTION` | Representa una producción audiovisual asociada a una función. |
| `NORMALIZATION_PROFILE` | Define una configuración inmutable y versionada de normalización audiovisual. |
| `MEDIA_NORMALIZATION_JOB` | Representa un trabajo de normalización de un activo respecto de una versión determinada de un perfil. |
| `MEDIA_NORMALIZATION_ATTEMPT` | Registra una ejecución individual de un trabajo de normalización. |

## 3. Relaciones

```mermaid
erDiagram
    SHOW_SCRIPT ||--o{ SHOW_SCRIPT_SEGMENT : defines
    SHOW_SCRIPT ||--o{ FUNCTION : governs

    FUNCTION ||--o{ FUNCTION_TABLE : enables
    FUNCTION_TABLE ||--o{ PARTICIPATION : originates
    FUNCTION ||--o{ PARTICIPATION : contains

    FUNCTION ||--o{ FUNCTION_SEGMENT : records
    SHOW_SCRIPT_SEGMENT ||--o{ FUNCTION_SEGMENT : originates

    FUNCTION }o--o{ MEDIA_ASSET : receives
    PARTICIPATION ||--o{ AUTHORIZATION : has
    PARTICIPATION ||--o{ DELIVERY_DESTINATION : has
    PARTICIPATION }o--o{ MEDIA_ASSET : contributes

    FUNCTION ||--o{ PRODUCTION : generates
    PRODUCTION }o--o{ MEDIA_ASSET : uses
    PRODUCTION ||--o{ MEDIA_ASSET : generates

    MEDIA_ASSET }o--o{ MEDIA_ASSET : derives

    NORMALIZATION_PROFILE ||--o{ MEDIA_NORMALIZATION_JOB : configures
    MEDIA_ASSET ||--o{ MEDIA_NORMALIZATION_JOB : is_source_of
    MEDIA_NORMALIZATION_JOB ||--o{ MEDIA_NORMALIZATION_ATTEMPT : has
    MEDIA_NORMALIZATION_JOB |o--o| MEDIA_ASSET : produces
```

Las relaciones representan asociaciones conceptuales. Las cardinalidades y restricciones detalladas se especifican en `docs/logical-model.md`.

## 4. Criterios establecidos

### 4.1 SHOW_SCRIPT

Representa una versión determinada del guion preestablecido del espectáculo.

Contiene la estructura prevista, independientemente de las variaciones que puedan producirse durante una función.

Una modificación estructural del espectáculo genera una nueva versión del guion. Las funciones anteriores conservan la referencia a la versión que utilizaron.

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

Se distinguen la planificación y la ejecución efectiva. Las diferencias entre ambas no modifican el guion original.

### 4.4 FUNCTION_TABLE

Representa una mesa habilitada para participar en una función.

La asociación entre función y mesa permite identificar el origen de una participación mediante el código QR correspondiente.

La habilitación de una mesa es independiente para cada función. Deshabilitarla impide iniciar nuevas participaciones desde esa mesa en esa función, pero no modifica las participaciones históricas existentes.

### 4.5 FUNCTION_SEGMENT

Representa el seguimiento de cada segmento previsto del guion durante una función.

Al crear una función, se generan sus registros de seguimiento a partir de los segmentos del guion utilizado.

Cada registro permite:

- Identificar el segmento previsto.
- Indicar si fue completado.
- Registrar la fecha y hora de finalización al marcarlo como completado.

Las variaciones o irregularidades que puedan producirse durante la ejecución se resolverán según las necesidades concretas, sin incorporar mecanismos específicos en esta etapa.

### 4.6 PARTICIPATION

Representa la participación individual de una persona en una función.

La participación se origina en una mesa habilitada y constituye el vínculo entre la persona, sus autorizaciones y los medios que aporta.

En el alcance inicial, una persona inicia su participación mediante el QR de una mesa. Puede registrar las decisiones de autorización correspondientes al uso de su imagen y voz y aportar medios mediante captura directa desde el navegador.

La participación se identifica mediante una referencia anónima y opaca del navegador, la función y la mesa.

Para cada combinación de esos tres elementos puede existir como máximo una participación vigente.

Cuando se inicia otra participación desde el mismo origen, la anterior puede conservarse como registro histórico y dejar de estar vigente. La nueva participación pasa a ser la vigente.

Una participación sustituida no puede utilizarse para iniciar nuevas operaciones, registrar autorizaciones ni incorporar nuevos medios.

La referencia del navegador no contiene directamente información personal identificable.

### 4.7 AUTHORIZATION

Registra las decisiones de autorización otorgadas o denegadas por una participación.

Las autorizaciones permiten determinar qué usos están habilitados para los medios asociados.

Las finalidades iniciales son:

- `INDIVIDUAL_DELIVERY`: procesamiento y entrega individual.
- `PUBLICATION`: publicación pública.

Ambas finalidades son independientes. Una decisión para una finalidad no modifica el estado de autorización de la otra.

Cada nueva decisión sustituye, a efectos de determinar el permiso vigente, a la decisión anterior de la misma finalidad.

Por lo tanto:

- Una denegación posterior prevalece sobre un otorgamiento anterior.
- Un otorgamiento posterior prevalece sobre una denegación anterior.
- Las decisiones de finalidades diferentes mantienen vigencias independientes.

El historial de decisiones se conserva. El orden de las decisiones no se determina exclusivamente por sus marcas temporales.

La autorización para procesamiento y entrega individual es independiente de la autorización para publicación pública. La publicación debe verificar que los permisos vigentes cubran el destino correspondiente.

### 4.8 MEDIA_ASSET

Representa un archivo audiovisual identificado dentro del sistema.

Criterios:

- Cada archivo tiene identidad propia.
- Distintos archivos pueden representar versiones del mismo contenido.
- Registra su procedencia al incorporarse al sistema.
- Puede derivar de uno o varios medios anteriores.
- Puede ser original, intermedio o resultado de una producción.
- Los medios originales y los generados utilizan la misma entidad.
- Puede registrar metadatos técnicos que describen las características reales del archivo.
- Puede registrar la versión del perfil de normalización aplicado.

Los metadatos técnicos describen las características audiovisuales del archivo, incluyendo contenedor, duración, video y audio cuando corresponda. Su detalle y las reglas de representación se especifican en el modelo lógico.

La ausencia de metadatos técnicos no impide registrar un archivo cuando todavía no se dispone de esa información.

La versión del perfil de normalización identifica la configuración aplicada al generar un archivo derivado. No reemplaza los metadatos técnicos reales del archivo resultante.

Todo archivo que informe una versión de perfil de normalización debe derivar de al menos un archivo de origen.

Procedencias iniciales consideradas:

| Identificador | Procedencia |
|---|---|
| `SPECTATOR_UPLOAD` | Archivo aportado por un espectador. |
| `SHOW_RECORDING` | Grabación del espectáculo. |
| `CONSOLE_AUDIO` | Audio proveniente de la consola. |
| `SYSTEM_GENERATED` | Archivo generado por la plataforma. |

La lista es extensible y no implica un catálogo cerrado.

La relación de derivación permite conservar la trazabilidad entre archivos originales, intermedios y resultados.

### 4.9 PRODUCTION

Representa una producción audiovisual asociada a una función.

Una producción:

- Utiliza uno o varios medios audiovisuales.
- Puede reutilizar medios utilizados en otras producciones.
- Genera uno o varios medios resultantes.
- Mantiene la relación con los archivos utilizados y los resultados generados.

Los archivos de entrada y salida se representan mediante `MEDIA_ASSET`.

La relación entre producción y medios deberá permitir identificar posteriormente el papel de cada medio, su orden y los parámetros de composición utilizados.

### 4.10 NORMALIZATION_PROFILE

Define una configuración inmutable y versionada de normalización audiovisual.

Establece las características técnicas esperadas para los archivos resultantes, incluyendo contenedor, parámetros de video, límites dimensionales y temporales, requisitos de audio y políticas de orientación y escalado.

La combinación de identificador y versión representa una configuración determinada. Una modificación de la configuración genera una nueva versión, sin alterar las anteriores.

### 4.11 MEDIA_NORMALIZATION_JOB

Representa un trabajo de normalización de un activo original respecto de una versión determinada de un perfil.

El trabajo vincula:

- El activo original que se procesará.
- El perfil y su versión.
- El activo derivado reservado como resultado.
- El ciclo de vida de la operación.
- El resultado de conformidad cuando la ejecución técnica finaliza.

La identidad funcional del trabajo está determinada por el activo original y la versión del perfil. Los reintentos pertenecen al mismo trabajo y conservan la identidad del activo derivado reservado.

El trabajo distingue la finalización técnica de la conformidad del resultado. Un trabajo completado puede producir un resultado `COMPLIANT`, `NON_COMPLIANT` o `INDETERMINATE`.

La existencia de un trabajo completado no implica por sí misma que el activo derivado esté habilitado para su consumo.

### 4.12 MEDIA_NORMALIZATION_ATTEMPT

Representa una ejecución individual de un trabajo de normalización.

Cada intento pertenece a un único trabajo y conserva su propia identidad e historial.

Un trabajo puede tener varios intentos. Cada uno registra su ejecución y su resultado, permitiendo distinguir ejecuciones completadas, fallidas o interrumpidas por vencimiento de la reclamación.

Los intentos permiten conservar la trazabilidad de los reintentos sin confundirlos con trabajos diferentes.

### 4.13 Normalización audiovisual

La normalización audiovisual comprende tres responsabilidades diferenciadas:

1. Ejecución técnica de la transformación y obtención de metadatos.
2. Validación de conformidad respecto de una versión de perfil.
3. Registro del archivo resultante como un nuevo `MEDIA_ASSET`, junto con su procedencia y el resultado de conformidad.

La validación determina si el resultado cumple el perfil, si lo incumple o si no existe información suficiente para determinarlo.

Se distinguen tres estados globales de conformidad:

- `COMPLIANT`: se cumplen los criterios aplicables.
- `NON_COMPLIANT`: al menos un criterio no se cumple.
- `INDETERMINATE`: no hay información suficiente para determinar el cumplimiento de todos los criterios.

Un resultado no conforme o indeterminado puede conservarse como activo derivado para diagnóstico y trazabilidad. Sin embargo, no queda habilitado como material normalizado para las etapas posteriores.

La condición de conformidad técnica no implica autorización para entrega individual, composición o publicación. Esos usos dependen de sus propias reglas y autorizaciones.

La normalización no modifica ni reemplaza el activo original. Un fallo de ejecución o un resultado no conforme no invalida ni elimina una ingesta original exitosa.

### 4.14 DELIVERY_DESTINATION

Registra un destino asociado a una participación para una eventual entrega individual.

El destino identifica un canal y su valor de contacto. Su registro no concede autorizaciones ni implica que se haya realizado una entrega o enviado una comunicación. La disponibilidad del destino es independiente de las decisiones registradas en `AUTHORIZATION`.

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

## 6. Principios del dominio

- La identidad de un medio es independiente de su tecnología de captura o procesamiento.
- Los medios originales deben conservarse para permitir reprocesamientos.
- La captura, la normalización y la producción audiovisual son procesos diferenciados.
- Una producción puede reutilizar medios sin alterar su identidad ni su procedencia.
- La sincronización audiovisual debe conservar referencias temporales y niveles de confianza.
- La producción puede realizarse de manera diferida.
- Las autorizaciones se verifican según la finalidad y el destino del uso.
- La conformidad técnica de un medio no sustituye las autorizaciones necesarias para utilizarlo.
- Las funciones históricas mantienen la versión del guion que utilizaron.

## 7. Formalización del modelo

El modelo conceptual se complementa con:

- `docs/logical-model.md`: atributos, tipos, identificadores, relaciones y restricciones del modelo lógico.
- `docs/sqlite-persistence.md`: persistencia física, tablas, repositorios, transacciones y concurrencia.

Las restricciones que involucran varias entidades, como integridad referencial, cardinalidades y pertenencia de segmentos a una versión del guion, se especifican en el modelo lógico y en la documentación de persistencia cuando corresponda.
