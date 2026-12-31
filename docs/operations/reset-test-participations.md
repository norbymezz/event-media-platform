# Restablecer participaciones de prueba

## Propósito

La herramienta `reset_test_participations` permite limpiar las participaciones de una función para repetir las pruebas del flujo de captura desde un teléfono o navegador.

Es una herramienta operativa interna. Se ejecuta manualmente desde PowerShell y no forma parte de la interfaz web ni expone un endpoint HTTP.

## Alcance de la limpieza

La herramienta elimina exclusivamente los datos correspondientes a las participaciones de la función indicada:

- Participaciones actuales y sustituidas.
- Autorizaciones asociadas.
- Destinos de entrega.
- Reservas de ingesta.
- Asociaciones entre participaciones y activos multimedia.
- Activos multimedia asociados exclusivamente a esas participaciones.
- Archivos físicos correspondientes a los activos eliminados.
- Trabajos de normalización que correspondan a los activos eliminados.
- Relaciones de derivación correspondientes a esos activos.

La identificación de activos contempla las dependencias derivadas y los trabajos de normalización. Antes de borrar, se comprueba que los activos no estén asociados a participaciones ajenas a la función objetivo y que no existan dependencias incompatibles con la limpieza.

Los trabajos de normalización que estén en estado `PROCESSING` impiden ejecutar la operación. Esto evita eliminar recursos mientras un proceso pueda estar utilizándolos.

## Datos que se conservan

La herramienta no elimina ni modifica:

- La base de datos ni su esquema.
- La función seleccionada.
- Las mesas de la función.
- La configuración del servidor.
- Las participaciones de otras funciones.
- Los activos multimedia compartidos o utilizados por participaciones ajenas.
- Los archivos físicos que no correspondan exclusivamente a los activos eliminados.

La operación no inicializa la base de datos, no crea directorios y no provisiona funciones.

## Protecciones

Para ejecutar la herramienta deben cumplirse todas estas condiciones:

1. La variable de entorno `EVENT_MEDIA_ALLOW_TEST_RESET` debe tener exactamente el valor `1`.
2. Debe estar configurado `EVENT_MEDIA_FUNCTION_ID` con el identificador de la función objetivo.
3. La base de datos configurada debe existir.
4. El operador debe confirmar escribiendo literalmente `RESET` seguido del identificador de la función.

La confirmación se solicita después de mostrar una vista previa de los datos que se eliminarán.

Al comenzar la ejecución, la herramienta vuelve a calcular el alcance dentro de una transacción `BEGIN IMMEDIATE`. Esto permite validar las dependencias antes de eliminar y mantiene estable el conjunto de datos durante la operación.

La eliminación de registros se realiza dentro de una transacción SQLite. Si ocurre un error antes del commit, los cambios de base de datos se revierten.

Los archivos físicos se eliminan únicamente después del commit. Si alguno no puede eliminarse, la herramienta informa cuáles quedaron pendientes. En ese caso, los registros ya estarán eliminados de la base de datos y los archivos pendientes requerirán limpieza posterior.

## Configuración

La herramienta utiliza estas variables de entorno:

| Variable | Uso |
|---|---|
| `EVENT_MEDIA_ALLOW_TEST_RESET` | Habilita explícitamente la operación de limpieza. Debe valer `1`. |
| `EVENT_MEDIA_FUNCTION_ID` | Identificador UUID de la función que se va a limpiar. |
| `EVENT_MEDIA_DATABASE_PATH` | Ruta de la base SQLite. Si no se define, utiliza `instance/event-media.sqlite3`. |
| `EVENT_MEDIA_STORAGE_PATH` | Directorio de almacenamiento multimedia. Si no se define, utiliza `instance/media`. |

Las rutas relativas se resuelven desde el directorio de trabajo actual, de acuerdo con la configuración de la aplicación.

La herramienta no debe utilizarse contra una base de datos con información real.

## Ejecución

Desde la raíz del repositorio, con el entorno Python del proyecto activo:

    $env:EVENT_MEDIA_ALLOW_TEST_RESET = "1"
    $env:EVENT_MEDIA_FUNCTION_ID = "UUID-DE-LA-FUNCION"

    python -m event_media_platform.tools.reset_test_participations

Reemplazar `UUID-DE-LA-FUNCION` por el identificador real de la función de pruebas.

La ejecución muestra primero el resumen de la limpieza prevista y solicita la confirmación literal. Si no se confirma, no se realizan modificaciones.

Para consultar la ayuda:

    python -m event_media_platform.tools.reset_test_participations --help

## Consideraciones operativas

- Utilizar exclusivamente con funciones y datos de prueba.
- Revisar el identificador de función antes de confirmar.
- No ejecutar simultáneamente con procesos de ingesta o normalización.
- Si la operación informa archivos físicos pendientes, revisar esos archivos antes de repetir la limpieza.
- La herramienta no elimina la función ni sus mesas: permite reutilizar la misma función para nuevas pruebas.

## Resultado de la prueba local

El 31 de diciembre de 2026 se ejecutó y verificó la limpieza de la función de prueba:

- Función: `50bacabd-751f-44f4-82d4-f43e898ec104`.
- Vista previa: 1 participación, 1 activo, 0 trabajos de normalización y 1 archivo.
- Resultado: 1 participación eliminada, junto con sus 2 autorizaciones, 1 destino de entrega y su asociación multimedia.
- Activo multimedia eliminado: `a0adf44a-1ecb-4ed3-bdbf-7763ca491521`.
- Archivo físico correspondiente eliminado correctamente.
- La función y sus mesas `Mesa 1` y `Mesa 2` permanecieron disponibles.
- La consulta posterior confirmó que la función quedó con 0 participaciones.
- Los otros 8 archivos del almacenamiento permanecieron intactos.

La prueba confirma el funcionamiento de la vista previa, la confirmación interactiva, la eliminación de registros dentro de una transacción y la eliminación posterior del archivo físico.
