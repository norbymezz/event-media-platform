# Descripción general del sistema

## 1. Propósito y contexto

Event Media Platform es una plataforma destinada a incorporar la participación audiovisual de los espectadores en eventos presenciales.

Permite que los participantes accedan desde sus teléfonos, registren material audiovisual y autoricen su utilización. El sistema relaciona ese material con la función correspondiente y proporciona la infraestructura lógica para su procesamiento, entrega individual y eventual utilización en publicaciones públicas.

El proyecto se desarrolla inicialmente para el espectáculo de tango **El Querandí**, con una arquitectura reutilizable para otros eventos.

La experiencia de participación se realiza desde el navegador del dispositivo, sin requerir la instalación de una aplicación.

## 2. Arquitectura general

La plataforma separa las responsabilidades de dominio, aplicación, infraestructura y presentación.

### 2.1. Dominio

El dominio representa los conceptos y reglas propios de la actividad:

- Guiones y segmentos del espectáculo.
- Funciones y sus segmentos efectivos.
- Participaciones de espectadores.
- Autorizaciones por finalidad.
- Activos audiovisuales y sus relaciones.
- Trabajos de normalización y resultados.
- Destinos de entrega y conceptos de producción audiovisual.

El modelo distingue entre la estructura prevista del espectáculo y lo que efectivamente sucede durante una función. Esta separación permite representar variaciones sin modificar el guion original.

Las reglas de autorización y vigencia pertenecen al dominio y no dependen de la interfaz utilizada.

### 2.2. Aplicación

Los servicios de aplicación coordinan los casos de uso y aplican las reglas del dominio.

Entre sus responsabilidades se encuentran:

- Gestionar funciones y participaciones.
- Registrar y consultar autorizaciones.
- Recibir y validar archivos audiovisuales.
- Asociar activos con participaciones.
- Gestionar destinos de entrega.
- Crear y coordinar trabajos de normalización.
- Ejecutar trabajos de normalización mediante un worker invocable para un trabajo identificado.
- Gestionar la reclamación de trabajos, los intentos de ejecución y la finalización condicionada por leases.
- Registrar los resultados del procesamiento.

Los servicios utilizan contratos y repositorios para mantener separadas las reglas funcionales de los mecanismos concretos de persistencia y almacenamiento.

### 2.3. Infraestructura

La infraestructura proporciona los mecanismos externos necesarios para ejecutar los casos de uso:

- Persistencia relacional mediante SQLite.
- Almacenamiento físico de archivos.
- Validación audiovisual mediante FFprobe.
- Normalización mediante FFmpeg.
- Adaptadores para las interfaces externas.

La información estructurada y los archivos audiovisuales tienen responsabilidades de almacenamiento independientes.

### 2.4. Presentación

La interfaz web permite que los espectadores interactúen con la plataforma desde sus dispositivos.

La aplicación está desarrollada con Flask y expone las operaciones necesarias para iniciar participaciones, registrar autorizaciones, recibir archivos y completar los datos de entrega.

La presentación no sustituye las validaciones de dominio ni las verificaciones transaccionales realizadas por los servicios de aplicación.

## 3. Flujo funcional

El circuito funcional comprende las siguientes etapas:

1. **Preparación:** se configura la función y las mesas habilitadas.
2. **Acceso:** el espectador accede desde el navegador mediante un código QR asociado a su mesa.
3. **Participación:** se crea o recupera la participación correspondiente al origen del acceso.
4. **Autorizaciones:** se registran decisiones independientes para entrega individual y publicación.
5. **Captura e ingesta:** se recibe el material audiovisual, se valida y se conserva el original.
6. **Finalización:** se registran los datos necesarios para la futura entrega individual.
7. **Procesamiento:** el material puede someterse a validación, normalización y otras transformaciones.
8. **Producción:** se contempla la sincronización con el audio del espectáculo y la composición de resultados individuales.
9. **Distribución:** se contempla la entrega privada y, cuando corresponda, la utilización del material autorizado en publicaciones.

Las etapas de captura, procesamiento y distribución son responsabilidades diferenciadas. La recepción satisfactoria de un original no implica que exista una producción final ni que el material esté habilitado para su distribución.

## 4. Participaciones y autorizaciones

Una participación identifica la intervención de un espectador dentro de una función y una mesa.

La plataforma conserva el historial de participaciones. Cuando una participación es reemplazada, la anterior permanece registrada y sus autorizaciones y activos no se transfieren a la nueva.

Se contemplan dos finalidades de autorización independientes:

- `INDIVIDUAL_DELIVERY`: permite el procesamiento destinado a la entrega individual.
- `PUBLICATION`: permite utilizar el material en contenido destinado a difusión pública.

La ausencia de una decisión se distingue de una denegación expresa. Para cada finalidad, la última decisión registrada determina el estado vigente.

La autorización para una finalidad no implica autorización para la otra.

Las operaciones de ingesta y las posteriores operaciones de utilización deben respetar tanto las autorizaciones correspondientes como la vigencia de la participación.

## 5. Gestión de activos audiovisuales

Los archivos recibidos se representan mediante activos audiovisuales identificables, con información sobre su procedencia y sus características técnicas.

El archivo original se conserva como referencia de origen. Las transformaciones posteriores generan activos derivados, relacionados explícitamente con sus fuentes.

Las asociaciones entre participaciones y activos permiten representar relaciones de muchos a muchos. Un activo puede estar relacionado con más de una participación sin duplicar necesariamente su identidad física.

La identidad lógica del activo, sus metadatos y la ubicación física del archivo son conceptos separados.

Esta separación permite conservar la trazabilidad de los originales y derivados, independientemente de los mecanismos de almacenamiento utilizados.

## 6. Procesamiento audiovisual

El procesamiento se organiza en etapas desacopladas de la recepción.

### 6.1. Validación técnica

FFprobe permite inspeccionar los archivos recibidos y comprobar sus características audiovisuales.

La inspección técnica permite obtener información sobre las características audiovisuales de los archivos y detectar problemas que impidan su procesamiento posterior.

La aceptación técnica durante la ingesta no garantiza que el material pueda utilizarse directamente en una producción final.

### 6.2. Normalización

La normalización transforma los archivos para adecuarlos a requisitos técnicos comunes.

Los perfiles definen los parámetros de transformación y se identifican mediante versiones. Los trabajos conservan su identidad, estado, intentos e informes de conformidad.

Un worker de aplicación ejecuta un trabajo identificado explícitamente. Reclama el trabajo mediante un lease y un token de ejecución, recupera el original y el perfil correspondiente, invoca el normalizador y persiste el activo derivado junto con sus metadatos y el informe de validación. Cada ejecución queda registrada como un intento independiente.

La reclamación y la finalización se coordinan transaccionalmente mediante SQLite. La finalización requiere que el lease y el token sigan siendo válidos. Si el lease se pierde o vence, el worker no debe completar el trabajo con ese intento.

La invocación actual procesa un trabajo por ejecución. Todavía no existe un mecanismo autónomo de selección y despacho de trabajos pendientes, ni integración con el circuito de ingesta.

La finalización técnica de un trabajo y la conformidad de su resultado son conceptos independientes. Un resultado `NON_COMPLIANT` puede persistirse aunque no cumpla los requisitos esperados.

La disponibilidad de los derivados para entrega, composición o publicación depende de políticas específicas y no se deriva automáticamente de la existencia del archivo.

### 6.3. Sincronización y composición

El objetivo de producción es integrar cada grabación con el audio de referencia de la función.

La sincronización debe considerar la correspondencia temporal entre el material capturado por los espectadores y los segmentos efectivos del espectáculo.

La composición posterior combinará los elementos audiovisuales de acuerdo con los criterios de producción definidos para cada resultado.

Estas responsabilidades deben permanecer separadas de la captura y la persistencia de los originales.

## 7. Entrega individual y publicación

La plataforma contempla dos circuitos de distribución independientes.

### 7.1. Entrega individual

La entrega individual tiene como destinatario al participante.

El sistema conserva el destino asociado a la participación y contempla generar un resultado audiovisual individual y proporcionar un enlace de acceso.

La recuperación de un archivo original no equivale a la entrega de una producción individual terminada.

### 7.2. Publicación pública

La publicación utiliza material destinado a difusión pública del espectáculo o del establecimiento.

Su utilización requiere autorización vigente para `PUBLICATION`, independientemente de cualquier autorización para entrega individual.

La selección editorial, la composición y la distribución deben respetar las autorizaciones registradas.

Las integraciones con plataformas externas, como Instagram, requieren adaptadores específicos y deben ajustarse a las APIs, permisos y condiciones de los proveedores correspondientes.

## 8. Infraestructura y límites operativos

### 8.1. Aplicación y conectividad

La aplicación web recibe las conexiones de los dispositivos y coordina las operaciones funcionales.

Los dispositivos necesitan conectividad con el servidor para acceder a la interfaz y transferir los archivos.

El acceso desde redes externas requiere un mecanismo de publicación HTTPS. Las pruebas con túneles temporales permiten verificar conectividad, pero no constituyen por sí mismas una infraestructura de producción.

### 8.2. Persistencia estructurada

SQLite proporciona persistencia relacional para las entidades y relaciones de la plataforma.

La base de datos conserva información de gestión, autorizaciones, activos y trabajos de procesamiento.

La implementación actual utiliza una base local. La eventual distribución de los servicios o el aumento de la concurrencia pueden justificar una evaluación de otros mecanismos de persistencia.

### 8.3. Almacenamiento físico

Los archivos audiovisuales se conservan en el sistema de archivos mediante un adaptador de almacenamiento.

La base de datos mantiene las referencias necesarias para localizar los archivos, sin incorporar su contenido binario a las tablas.

La persistencia estructurada y el almacenamiento físico no forman una transacción distribuida. Por ello, las operaciones que involucran ambos recursos deben contemplar fallos parciales y mecanismos de recuperación.

### 8.4. Procesamiento externo

FFmpeg y FFprobe son herramientas externas utilizadas para la normalización y validación audiovisual.

Deben estar disponibles en el entorno donde se ejecuten los procesos correspondientes.

La capacidad de procesamiento, el almacenamiento temporal y la concurrencia de las tareas son factores relevantes para dimensionar el entorno de ejecución.

## 9. Despliegue

La arquitectura admite distintas modalidades de instalación:

- **Servidor propio:** aplicación, base de datos y archivos alojados en un equipo del establecimiento.
- **Alojamiento externo:** aplicación y recursos de procesamiento y almacenamiento proporcionados por un servicio externo.
- **Esquema combinado:** distribución de responsabilidades entre recursos locales y externos.

La elección depende de las necesidades de disponibilidad, conectividad, capacidad de almacenamiento, procesamiento y transferencia.

Independientemente de la modalidad, la instalación debe contemplar persistencia de datos, conservación de originales, copias de seguridad, seguridad de acceso y recuperación ante fallos.

La selección de proveedores y servicios externos debe realizarse en función de los requisitos concretos de cada despliegue.

## 10. Documentación relacionada

- [Estado del proyecto](project-status.md): implementación, pendientes y verificaciones vigentes.
- [Modelo de dominio](domain-model.md): conceptos y relaciones.
- [Modelo lógico](logical-model.md): atributos, tipos e invariantes.
- [Persistencia SQLite](sqlite-persistence.md): esquema, repositorios y transacciones.
- [Pruebas y operación local](operations/local-testing.md): ejecución y procedimientos de verificación.
- [Restablecimiento de participaciones de prueba](operations/reset-test-participations.md): operación controlada de limpieza.
- [Verificación móvil de autorizaciones](verification/mobile-authorization-flow.md): evidencia de pruebas.
- [Verificación móvil de ingesta](verification/mobile-ingestion-flow.md): evidencia de recepción y recuperación de archivos.
