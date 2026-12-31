# Persistencia SQLite de perfiles de normalización audiovisual

## Alcance

`SQLiteNormalizationProfileRepository` implementa la persistencia de perfiles de normalización audiovisual mediante SQLite.

El repositorio permite registrar y recuperar versiones inmutables de `NormalizationProfile`.

No crea perfiles, no modifica sus configuraciones y no ejecuta procesos de normalización audiovisual.

## Identidad y restricciones

Cada versión de un perfil se identifica mediante la combinación de:

- Identificador del perfil (`profile_id`).
- Versión (`version`).

La combinación constituye la clave primaria de `normalization_profiles`.

Un mismo perfil puede tener varias versiones registradas. Cada versión conserva su propia configuración y no puede sobrescribirse.

La tabla almacena:

- `profile_id`: identificador del perfil.
- `version`: versión del perfil.
- `profile_json`: configuración completa serializada como JSON.

Los identificadores y las versiones deben contener texto no vacío.

La persistencia no establece una clave foránea desde los trabajos de normalización hacia esta tabla. La aplicación debe verificar la existencia de la versión exacta del perfil antes de crear o procesar nuevos trabajos que la requieran.

## Operaciones del repositorio

### Registro

`create_if_absent(profile)` registra una versión del perfil si su identidad todavía no existe.

La operación se ejecuta dentro de una transacción SQLite iniciada con `BEGIN IMMEDIATE`.

Su comportamiento depende de la identidad y configuración existentes:

- Si la identidad no existe, registra el perfil y devuelve el perfil persistido.
- Si existe con una configuración idéntica, devuelve el perfil persistido sin modificarlo.
- Si existe con una configuración diferente, provoca `ValueError` y conserva la configuración original.

La comparación comprende todos los campos de `NormalizationProfile`.

### Recuperación

`get(profile_id, version)` recupera una versión exacta del perfil.

Devuelve:

- El `NormalizationProfile` correspondiente, si existe.
- `None`, si no existe esa combinación de identificador y versión.

Los argumentos deben ser textos no vacíos.

## Serialización

La configuración completa se almacena en `profile_json`.

La frecuencia máxima de cuadros (`max_frame_rate`) se representa mediante su numerador y denominador, de modo que la recuperación reconstruye una `Fraction` exacta y no depende de aproximaciones de punto flotante.

También se conservan los campos opcionales de audio:

- `audio_codec`.
- `audio_sample_rate_hz`.

Las políticas de orientación y escalado forman parte de la configuración persistida.

## Inmutabilidad y evolución

Una versión registrada no se actualiza ni se reemplaza.

Cuando cambia cualquier parámetro de configuración debe registrarse una nueva versión, manteniendo disponibles las anteriores.

La identidad compuesta permite que los trabajos de normalización hagan referencia a una versión concreta y reproducible del perfil.

## Límites de responsabilidad

El repositorio administra exclusivamente la persistencia y recuperación de perfiles.

No determina si un perfil está habilitado para entrega individual, composición audiovisual o publicación.

Tampoco administra trabajos, workers ni la ejecución de FFmpeg. Esas responsabilidades corresponden a otros componentes de la aplicación.
