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
| `AUTHORIZATION` | Registra los permisos otorgados por una participación. |
| `MEDIA_ASSET` | Representa un archivo audiovisual físico. |
| `PRODUCTION` | Representa una producción audiovisual asociada a una función. |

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
- La persona autoriza el uso de su propia imagen y voz.
- Puede grabar desde el navegador o cargar un archivo previamente grabado.

La participación constituye el vínculo entre la persona, sus autorizaciones y los medios que aporta.

### 4.6 AUTHORIZATION

Registra los permisos otorgados por una participación.

Las autorizaciones deben permitir determinar qué usos están habilitados para los medios asociados.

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

La normalización utiliza dos contratos independientes:

**NORMALIZATION_PROFILE**

Define una configuración inmutable y versionada. Establece el contenedor, los parámetros de video, los límites dimensionales y temporales, los requisitos de audio cuando correspondan y las políticas de orientación y escalado.

**NORMALIZATION_RESULT**

Contiene los bytes transformados y los metadatos técnicos inspeccionados del archivo original y del resultado.

**MEDIA_NORMALIZER**

Es un puerto de aplicación que define la operación de normalización. Recibe el contenido original y un `NORMALIZATION_PROFILE`, y devuelve un `NORMALIZATION_RESULT`.

El normalizador no almacena archivos, registra activos ni determina la conformidad del resultado. La inspección técnica necesaria para producir los metadatos forma parte de su implementación.

La aplicación verifica que los metadatos de salida cumplan el perfil solicitado. Solo después de esa validación podrá crear un nuevo `MEDIA_ASSET`, registrar su procedencia mediante `derived_from` y guardar la versión del perfil aplicado.

La aplicación verifica que los metadatos de salida cumplan el perfil solicitado. Esta verificación incluye la conservación de la relación de aspecto de presentación (DAR), calculada a partir de las dimensiones y del SAR de origen y salida. Los cálculos de estas relaciones deben conservar la precisión racional, sin conversiones intermedias a punto flotante.

Solo después de esa validación podrá crear un nuevo `MEDIA_ASSET`, registrar su procedencia mediante `derived_from` y guardar la versión del perfil aplicado.

El original permanece inmutable. Un error de normalización no invalida ni elimina una ingesta original exitosa.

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

La primera versión contempla:

- Una participación individual por espectador.
- Identificación de la función mediante QR por mesa.
- Carga de un video previamente grabado por el espectador.
- La captura y grabación desde el navegador permanecen dentro del alcance previsto, pero todavía no están implementadas.
- Asociación del material del espectador con medios del espectáculo.
- Sincronización y composición audiovisual.
- Producción de un recuerdo individual.
- Entrega mediante enlace compartible.
- Publicación individual no listada en YouTube, sujeta a autorización.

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

- `docs/logical-model.md`: atributos, tipos, identificadores, relaciones y restricciones.
- `contracts/json-schema/`: contratos de datos por entidad.
- `scripts/validate-json-schemas.py`: validación estructural de los contratos y sus instancias de ejemplo.

Las restricciones que involucran varias entidades, como integridad referencial, cardinalidades y pertenencia de segmentos a una versión del guion, deberán validarse en la capa de dominio.

## 9. Estado de implementación

La primera funcionalidad vertical implementada corresponde a la ingesta de videos aportados por espectadores.

El flujo comprende:

1. Verificación de la participación.
2. Verificación de autorización vigente para `INDIVIDUAL_DELIVERY`.
3. Validación del contenido recibido.
4. Conservación del archivo original sin modificaciones.
5. Registro de un `MEDIA_ASSET` con procedencia `SPECTATOR_UPLOAD`.
6. Asociación del activo con la participación.

La autorización para `PUBLICATION` es independiente y no condiciona la ingesta ni la entrega individual.

La ingesta se implementa mediante un servicio de aplicación que coordina contratos independientes de almacenamiento, registro de activos y asociación con participaciones.

Ante fallos, el servicio intenta compensar las operaciones realizadas en orden inverso. Si una compensación falla, interrumpe las siguientes y conserva el error original junto con los errores de compensación.

La coordinación no implica atomicidad transaccional entre los recursos involucrados.

La interfaz web y la infraestructura concreta de almacenamiento todavía no forman parte de esta implementación.
