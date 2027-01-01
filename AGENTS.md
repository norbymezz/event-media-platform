# Instrucciones para agentes

## Regla obligatoria: integridad de archivos y ediciones

Este repositorio exige preservar exactamente la codificación y el formato
de los archivos existentes. No se debe improvisar ni inferir el formato
a partir de otros archivos, de GitHub, de conversaciones anteriores o
de valores predeterminados del entorno.

### 1. Inspección previa obligatoria

Antes de modificar cualquier archivo, inspeccionar el archivo local real
en modo binario.

Registrar, como mínimo:

- Ruta y existencia.
- Tamaño exacto en bytes.
- SHA-256 original.
- Validez de la codificación.
- BOM: presencia o ausencia y tipo.
- Cantidad de CRLF.
- Cantidad de LF que no forman parte de CRLF.
- Cantidad de CR aislados.
- Presencia de finales de línea mixtos.
- Estado de Git y cualquier modificación previa del archivo.

No asumir UTF-8, BOM, LF, CRLF ni uniformidad de finales de línea.
No asumir que el contenido remoto coincide con el archivo local.

### 2. Preservación del formato

La edición debe conservar exactamente:

- Codificación original.
- BOM original.
- Finales de línea originales, incluidos los mixtos.
- Acentos, caracteres Unicode y contenido no relacionado con el cambio.
- Orden y formato del documento fuera de las secciones modificadas.

No aplicar normalizaciones automáticas.
No convertir CRLF a LF ni LF a CRLF.
No agregar ni quitar BOM.
No reconstruir un documento completo cuando alcanza con modificar
una sección puntual.

Para archivos Markdown, esta regla es especialmente estricta.
También se debe inspeccionar el formato de los archivos de código,
configuración y pruebas que se vayan a modificar.

### 3. Preparación y validación de cambios

Antes de escribir:

1. Definir los cambios sobre el contenido local efectivamente inspeccionado.
2. Identificar cada ancla o fragmento que se reemplazará.
3. Comprobar que cada ancla coincide exactamente una sola vez.
4. Si una ancla aparece cero veces o más de una vez, abortar.
5. Preparar todos los cambios en memoria.
6. Validar que los cambios preparados preservan codificación,
   BOM y finales de línea.
7. Comprobar que los archivos no cambiaron desde la inspección.

No adaptar un script de reemplazo a ciegas cuando una ancla falla.
No pedir al usuario que corrija manualmente un bloque que el agente
puede volver a inspeccionar y preparar correctamente.
Ante cualquier discrepancia, informar el dato concreto y consultar.

### 4. Escritura controlada

Escribir solamente después de superar todas las validaciones previas.

Preferir reemplazos incrementales en bytes cuando sea viable.
Si se usa una representación textual en memoria, debe demostrarse
que la reconstrucción conserva exactamente los finales de línea
y la codificación originales.

Los scripts deben especificar explícitamente las codificaciones.
Evitar conversiones implícitas de la consola o del entorno.
Si no se puede garantizar la preservación, no escribir.

Si se modifican varios archivos, preparar y validar todos antes
de escribir cualquiera. Ante un error durante la escritura, restaurar
los bytes originales de los archivos ya escritos.

### 5. Verificación posterior obligatoria

Después de escribir:

- Volver a leer los archivos en bytes.
- Verificar codificación y validez Unicode.
- Verificar BOM.
- Volver a contar CRLF, LF y CR aislados.
- Comparar tamaños y SHA-256.
- Revisar el diff completo.
- Ejecutar git diff --check.
- Confirmar que solo cambiaron los contenidos previstos.
- Confirmar que no se alteraron archivos ajenos al trabajo.

No declarar terminada una edición hasta completar estas verificaciones.

### 6. Reglas de interacción

El agente debe solicitar la inspección local que necesite antes de
preparar una modificación. No debe inventar hashes, anclas, rutas,
codificaciones ni finales de línea.

Si falta información, pedirla mediante un comando de solo lectura.
Separar claramente inspección, preparación, escritura y verificación.

No modificar, borrar ni sobrescribir archivos sin seguimiento
o cambios preexistentes que no formen parte del trabajo autorizado.

El usuario ejecuta los comandos localmente. No realizar commits,
pushes ni otras operaciones de publicación sin autorización expresa.

## 7. PowerShell y edición de archivos Markdown

### 7.1. Compatibilidad de PowerShell

- Para calcular hashes, utilizar `Get-FileHash -Algorithm SHA256`.
- No depender de métodos de .NET que pueden no estar disponibles en todas las versiones de PowerShell.
- Trabajar con rutas literales y especificar la codificación al leer o escribir archivos.

### 7.2. Here-strings y bloques de código

- Elegir delimitadores de here-string que no colisionen con el contenido.
- El delimitador de cierre debe estar solo en su línea, sin indentación ni caracteres adicionales.
- Evitar cercos Markdown triples dentro de bloques PowerShell cuando puedan cerrar prematuramente el bloque exterior. Para ejemplos anidados, utilizar bloques indentados u otra delimitación segura.
- Antes de ejecutar un bloque, comprobar que se recibió completo y que sus delimitadores están balanceados. No ejecutar bloques truncados.

### 7.3. Unicode y codificación

- No asumir que la codificación de la consola coincide con la del archivo.
- Cuando exista riesgo de conversión del código fuente, mantener los scripts ASCII e introducir caracteres Unicode mediante escapes o códigos de carácter.
- Verificar el texto resultante en memoria antes de escribirlo.
- No normalizar Unicode, sustituir acentos ni convertir automáticamente la codificación.
- Preservar exactamente los caracteres, el BOM y los finales de línea originales.

### 7.4. Validación previa de anclas

- Antes de cualquier reemplazo o inserción basada en anclas, validar todas las anclas previstas.
- Cada ancla debe coincidir exactamente una sola vez. Cero coincidencias o más de una coincidencia obligan a cancelar toda la operación.
- Validar también el contexto y la posición esperada del ancla, incluidos espacios y finales de línea cuando sean relevantes.
- Preparar todos los cambios en memoria y completar todas las validaciones antes de escribir.
- No realizar escrituras parciales si falla una validación. Ante cualquier discrepancia, abortar y conservar intactos los bytes originales.

### 7.5. Integridad de los procedimientos de edición

- Revisar integralmente cada script antes de entregarlo para ejecución: sintaxis, variables, delimitadores, orden de las operaciones, compatibilidad y condiciones de error.
- No introducir precondiciones que dependan de palabras, fragmentos o estructuras que no existan en el contenido preparado.
- No modificar progresivamente la única copia de un contenido preparado. Aplicar transformaciones sobre una copia de trabajo y descartarla si falla cualquier validación.
- Validar el resultado semántico, no solamente su validez de codificación: comprobar caracteres, acentos, eñes y contenido esperado.
- Si falla una preparación, reconstruirla desde la fuente original. No encadenar correcciones sobre un estado parcial o incierto.
- No trasladar al usuario la depuración evitable de scripts que pueden revisarse antes de entregarlos.
- Separar inspección, preparación, escritura y verificación. No habilitar la escritura hasta que el procedimiento completo haya superado las validaciones previas.

### 7.6. Creación de archivos Markdown

- Antes de crear un archivo, comprobar si el destino existe y si contiene datos. No sobrescribir archivos existentes sin autorización.
- Definir explícitamente la codificación y los finales de línea del archivo nuevo.
- UTF-8 sin BOM y LF pueden utilizarse para archivos nuevos cuando no exista otro formato acordado.
- Preparar el contenido completo en memoria y revisar los delimitadores, caracteres especiales y marcadores temporales antes de escribir.

### 7.7. Verificación posterior

- Comprobar que los acentos y la letra eñe se conservaron correctamente.
- Buscar caracteres de reemplazo Unicode, marcadores temporales sin resolver y delimitadores Markdown desbalanceados.
- Verificar el salto de línea final, la codificación, el BOM y los finales de línea.
- Comparar el resultado con el original y revisar que el diff contenga exclusivamente los cambios previstos.
- Ejecutar `git diff --check` y no considerar terminada la edición hasta revisar el diff.

## 8. Protocolo operativo de trabajo

Este protocolo establece el orden obligatorio para ejecutar tareas de
desarrollo. Complementa las reglas anteriores y evita que la preparacion
de cambios se mezcle con su escritura.

### 8.1. Inicio y delimitacion de cada tarea

1. Leer estas instrucciones completas antes de trabajar.
2. Identificar la rama, el commit base y el estado de Git.
3. Identificar los archivos involucrados y los archivos ajenos que deben
   permanecer intactos.
4. Determinar el objetivo concreto y el alcance de la tarea.
5. No repetir inspecciones que sigan vigentes y cuya informacion no haya
   cambiado.

### 8.2. Analisis funcional y tecnico

Antes de preparar modificaciones:

1. Inspeccionar la implementacion actual y sus dependencias relevantes.
2. Revisar los contratos, interfaces, llamadas y pruebas afectadas.
3. Definir el comportamiento esperado, incluidos los casos limite.
4. Identificar compatibilidad, invariantes y posibles efectos secundarios.
5. Definir las pruebas que demostraran que el cambio es correcto.
6. Enumerar los archivos que se modificaran y justificar cada uno.

No escribir codigo mientras el comportamiento esperado o el alcance
del cambio sigan siendo ambiguos.

### 8.3. Preparacion inmutable del parche

1. Capturar los bytes originales de todos los archivos afectados.
2. Preparar todos los cambios sobre copias de trabajo independientes.
3. Calcular todas las anclas, posiciones y limites sobre el contenido
   original, nunca sobre una version que ya haya recibido modificaciones.
4. Exigir una coincidencia exacta por cada ancla.
5. Comprobar que los intervalos de reemplazo no se solapan.
6. Cuando se utilicen offsets, aplicar los reemplazos en orden inverso
   de posicion sobre una copia del original.
7. Para archivos nuevos, comprobar que el destino no existe.
8. Validar referencias, imports, firmas, variables, argumentos, indices,
   delimitadores, consultas SQL y dependencias introducidas.
9. Descartar por completo la preparacion si falla cualquier validacion.
   Reconstruirla desde los bytes originales, nunca desde un estado parcial.

### 8.4. Simulacion y revision previa

Antes de habilitar la escritura:

1. Generar el diff completo de todos los archivos afectados.
2. Comprobar que cada diferencia corresponde al objetivo definido.
3. Revisar el resultado semantico, no solamente su sintaxis.
4. Verificar que no se hayan desplazado posiciones, perdido bloques,
   duplicado imports ni alterado contenido ajeno.
5. Revisar integralmente los comandos y scripts que se entregaran.
6. Confirmar que todas las validaciones previas finalizaron correctamente.

Si no se puede explicar y justificar cada cambio del diff, no escribir.

### 8.5. Escritura controlada

1. Escribir solamente despues de superar todas las etapas anteriores.
2. Si hay varios archivos, preparar y validar todos antes de escribir
   cualquiera.
3. No mezclar descubrimiento, preparacion y escritura en un mismo proceso
   que pueda continuar despues de una validacion fallida.
4. Si ocurre un error durante la escritura, restaurar los bytes originales
   de los archivos afectados por esa operacion.
5. No encadenar correcciones sobre un estado parcial o incierto.

### 8.6. Verificacion y pruebas

Despues de escribir:

1. Volver a inspeccionar los archivos en modo binario.
2. Verificar codificacion, BOM, finales de linea, tamanos y hashes.
3. Revisar el diff completo y ejecutar git diff --check.
4. Ejecutar primero las pruebas directamente afectadas.
5. Si pasan, ejecutar la suite correspondiente al alcance del cambio.
6. Confirmar que no se modificaron archivos ajenos al trabajo.
7. No declarar terminado el cambio mientras exista una verificacion
   pendiente o un resultado sin explicar.

Si una prueba falla, identificar si el origen es la implementacion,
el contrato, el entorno o la propia prueba. Preparar la correccion desde
una fuente verificada y repetir los controles correspondientes.

### 8.7. Registro y evaluacion del procedimiento

Al finalizar cada tarea, informar:

- Cantidad de comandos o parches ejecutados.
- Cantidad de ejecuciones fallidas que requirieron correccion.
- Cantidad maxima de errores consecutivos antes de completar la tarea.
- Causa de cada error y etapa en la que se produjo.
- Resultado final de las verificaciones y pruebas.

No ocultar ni contabilizar como exitoso un intento que haya requerido
correcciones para poder completarse.

Evaluar periodicamente si disminuyen los errores consecutivos y las
intervenciones necesarias. Si el procedimiento no mejora esos resultados,
reconsiderar la modalidad de edicion y volver a la modificacion manual
guiada, archivo por archivo.
