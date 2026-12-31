# Descripción general del sistema y requisitos de operación

## 1. Propósito

Event Media Platform es una plataforma destinada a incorporar la participación audiovisual de los espectadores en eventos presenciales.

El objetivo es que una persona pueda utilizar su propio teléfono para participar en la experiencia del espectáculo, registrar un video y autorizar su utilización. El sistema recibe y conserva ese material, lo relaciona con la función correspondiente y contempla su posterior procesamiento para generar contenido audiovisual individual y, cuando exista autorización, material destinado a difusión pública.

En el caso de El Querandí, la propuesta consiste en integrar esta experiencia a las funciones del espectáculo de tango, utilizando códigos QR asociados a las mesas para facilitar el acceso desde los teléfonos de los espectadores.

El sistema está pensado para funcionar durante una función con múltiples participantes, sin que cada espectador necesite instalar una aplicación. El acceso se realiza desde el navegador del teléfono.

## 2. Funcionamiento general

El funcionamiento previsto comprende distintas etapas. Algunas ya están implementadas y verificadas; otras forman parte de las siguientes etapas de desarrollo.

### 2.1. Preparación de la función

Antes del espectáculo se configura la función que recibirá las participaciones.

La información necesaria incluye la identificación de la función, su programación y las mesas disponibles. La plataforma permite asociar las participaciones con una función concreta y distinguirlas por mesa.

El criterio previsto para los códigos QR es que cada uno identifique una mesa, no una función determinada. De ese modo, los mismos códigos podrían reutilizarse en distintas funciones, mientras que el sistema determina cuál es la función activa.

**Estado actual:** la configuración de funciones y mesas está implementada. El criterio de reutilización de los QR está definido, pero la generación, administración e impresión de los códigos todavía están pendientes.

### 2.2. Acceso del espectador

El espectador escanea el código QR de su mesa con la cámara del teléfono. El código lo dirige a una página web desde la que puede iniciar su participación.

La experiencia se realiza desde el navegador, sin necesidad de instalar una aplicación.

Al iniciar el proceso, el sistema identifica la participación correspondiente al dispositivo y a la mesa. Si ya existe una participación vigente para ese mismo origen, se informa el conflicto y se solicita una confirmación explícita antes de reemplazarla.

El reemplazo genera una nueva participación y conserva el registro histórico de la anterior. Las autorizaciones y los archivos de la participación anterior no se transfieren a la nueva.

**Estado actual:** el acceso web, la creación de participaciones, la detección de conflictos y el reemplazo están implementados. El funcionamiento se verificó desde teléfonos. Los QR físicos todavía no fueron probados.

### 2.3. Autorizaciones del espectador

Antes de utilizar el material audiovisual, el sistema registra las decisiones del participante.

Se contemplan dos finalidades independientes:

- **Entrega individual:** autoriza el procesamiento y la futura entrega del video a la persona participante.
- **Publicación:** autoriza la utilización del material en contenido destinado a difusión pública.

Una autorización no implica la otra. Por ejemplo, una persona puede aceptar recibir su video individual y no autorizar que su imagen se utilice en publicaciones del establecimiento.

El sistema distingue entre no haber tomado una decisión y haber denegado expresamente una autorización. También conserva el historial de decisiones: para cada finalidad, la última decisión registrada es la que determina el estado vigente.

**Estado actual:** el registro de ambas decisiones, su independencia, la conservación del historial y su aplicación en el flujo web están implementados y verificados.

### 2.4. Captura y recepción del video

Una vez concedida la autorización para la entrega individual, el espectador puede continuar con la captura audiovisual desde su teléfono.

El objetivo de la interfaz es priorizar la captura directa desde la cámara del dispositivo, evitando que el participante tenga que gestionar archivos o realizar operaciones técnicas.

El video se envía al servidor del establecimiento o al servicio de alojamiento donde se encuentre funcionando la plataforma. El servidor verifica que la participación siga vigente y que exista autorización para la operación.

Una vez recibida y almacenada correctamente la grabación, el sistema registra el material y lo asocia con la participación correspondiente. La confirmación de recepción se presenta después de completar esa operación.

Se conserva el archivo original para que pueda utilizarse en etapas posteriores de procesamiento.

**Estado actual:** la recepción, validación y almacenamiento del video, su asociación con la participación y la conservación del original están implementados. El flujo se verificó desde un teléfono mediante acceso HTTPS a través de un Cloudflare Quick Tunnel temporal. La prueba incluyó la captura directa desde la cámara del teléfono, el envío mediante datos móviles, la ingesta y persistencia del video y su recuperación posterior mediante el endpoint HTTP y MediaDeliveryService. La infraestructura de recepción admite archivos de video y contempla su validación técnica.

### 2.5. Finalización de la participación

Después de recibir el video, el participante puede completar el proceso y registrar el destino al que desea recibir su entrega individual, actualmente contemplando el correo electrónico.

La información del destino queda asociada a la participación correspondiente.

La finalización también contempla la decisión sobre la autorización de publicación, que permanece independiente de la autorización para la entrega individual.

**Estado actual:** el registro del destino de entrega y la finalización de la participación están implementados. Esto no significa que el correo ya se envíe ni que exista un video final disponible para descargar. La generación del resultado audiovisual y su entrega efectiva son etapas posteriores.

## 3. Procesamiento audiovisual posterior

La recepción del video original es el comienzo del procesamiento, no su resultado final.

El objetivo es transformar las grabaciones de los espectadores en videos individuales que puedan combinarse con el audio general del espectáculo y con los criterios de producción definidos para cada función.

### 3.1. Validación y normalización

Los videos recibidos deben poder utilizarse en un proceso de producción común, aunque provengan de teléfonos diferentes y tengan distintas características técnicas.

La plataforma contempla una etapa de validación y normalización audiovisual. Esta permite inspeccionar el contenido recibido y transformarlo para adecuarlo a los requisitos de procesamiento posteriores.

Actualmente se utilizan herramientas de FFmpeg y FFprobe para estas tareas. La validación técnica permite detectar, entre otras cuestiones, archivos que no contienen una pista de video válida o cuyo contenido no puede ser inspeccionado correctamente.

**Estado actual:** la validación técnica durante la ingesta, el adaptador de normalización y la persistencia de los trabajos de normalización y sus resultados están implementados y probados. También está implementada la persistencia de leases, informes de conformidad y activos derivados. Sigue pendiente la persistencia independiente de los perfiles y sus versiones de normalización, así como el desarrollo de workers que coordinen automáticamente la ejecución de los trabajos. Los resultados no conformes o indeterminados se conservan para diagnóstico y no deben confundirse con resultados conformes.

### 3.2. Sincronización con el audio del espectáculo

Para obtener un video individual integrado al espectáculo, se pretende utilizar una grabación de referencia del audio general de la función.

El material de cada espectador deberá sincronizarse con esa referencia. Esto permitirá que el video individual conserve el contexto sonoro del espectáculo y pueda integrarse en una producción audiovisual.

La referencia de audio deberá estar disponible para cada función y conservarse durante el procesamiento posterior.

**Estado actual:** la sincronización con el audio de consola está prevista, pero todavía no está implementada. Tampoco se ha verificado la correspondencia temporal entre las grabaciones de los espectadores y los segmentos del espectáculo.

### 3.3. Composición del video individual

Una vez normalizado y sincronizado el material, el sistema deberá poder generar una producción individual.

Esta etapa comprende la selección y combinación del material audiovisual, la incorporación del audio de referencia y la generación de un archivo final que pueda entregarse al participante.

La composición deberá respetar las autorizaciones registradas y las condiciones de utilización del material.

**Estado actual:** la composición audiovisual y la generación de producciones individuales están previstas, pero todavía no están implementadas.

## 4. Entrega individual y publicación pública

El sistema contempla dos circuitos de utilización del material, que deben mantenerse separados.

### 4.1. Entrega individual

La finalidad es que cada participante pueda recibir un enlace para acceder a su video individual una vez que el procesamiento haya concluido.

El destino registrado durante la participación permitirá realizar esa entrega, por ejemplo mediante correo electrónico.

El enlace deberá permitir acceder al resultado correspondiente sin que sea necesario que el espectador vuelva al establecimiento.

**Estado actual:** están implementados el registro del destino de entrega y la recuperación del archivo original mediante el endpoint HTTP y MediaDeliveryService. Todavía no está implementada la generación del video individual compuesto ni el envío automático del enlace por correo electrónico.

Por lo tanto, la descarga del original disponible actualmente no debe confundirse con la entrega final prevista para el espectador.

### 4.2. Publicación y difusión

El segundo circuito consiste en utilizar los videos autorizados para generar contenido destinado a la difusión pública del espectáculo y del establecimiento.

Esto podría comprender publicaciones en Instagram y otros canales de comunicación, utilizando material seleccionado y procesado.

La autorización individual de publicación es un requisito independiente de la entrega privada. El sistema deberá asegurar que el material utilizado en publicaciones cuente con la autorización correspondiente.

**Estado actual:** el registro de la autorización de publicación está implementado. La selección editorial, la generación de publicaciones y su distribución automatizada todavía no están implementadas.

La eventual integración con Instagram y otros servicios de Meta requerirá evaluar las posibilidades actuales de sus APIs, los requisitos de las cuentas, los permisos necesarios, las condiciones de uso, los límites de publicación y los posibles costos asociados. No se presupone que esas integraciones estén disponibles ni que su utilización sea gratuita o tenga un costo determinado.

## 5. Infraestructura necesaria para operar

La plataforma necesita un entorno que pueda recibir las conexiones de los teléfonos, ejecutar la aplicación, almacenar los datos y conservar los archivos audiovisuales.

Para una instalación en un establecimiento existen dos alternativas generales: utilizar un equipo propio como servidor o contratar un servicio de alojamiento externo.

### 5.1. Aplicación web y servidor

La aplicación web está desarrollada en Python y utiliza Flask.

Flask permite ejecutar el servicio al que acceden los teléfonos y coordinar las operaciones de participación, autorizaciones, recepción de archivos y consulta de información.

En las pruebas actuales, la aplicación se ejecuta en un equipo Windows dentro del entorno de desarrollo.

Para una operación permanente se deberá disponer de un equipo o servicio de alojamiento que mantenga la aplicación disponible durante las funciones y permita conservar los datos y archivos entre reinicios.

La elección entre un servidor propio y un servicio contratado dependerá del volumen de participantes, la cantidad y duración de los videos, la conectividad disponible y el nivel de disponibilidad que se requiera.

### 5.2. Base de datos y almacenamiento audiovisual

La información de la plataforma se guarda actualmente en una base de datos SQLite. Allí se conserva la información necesaria para administrar las funciones, las participaciones, las autorizaciones, los archivos registrados y los procesos de procesamiento audiovisual.

Los videos se almacenan como archivos en el sistema de archivos del equipo donde funciona la aplicación.

Esta separación permite que la base de datos conserve la información de gestión mientras que los archivos audiovisuales se mantienen en un almacenamiento adecuado para su tamaño.

Para una instalación real será necesario prever:

- Capacidad suficiente para almacenar los videos originales y los resultados procesados.
- Espacio adicional para archivos temporales durante el procesamiento.
- Copias de seguridad de la información y de los archivos.
- Una política de conservación y eliminación del material.
- Posibilidad de ampliar el almacenamiento a medida que aumente la cantidad de funciones.

SQLite y el almacenamiento local son adecuados para la etapa actual del proyecto. Si el volumen de operación o la necesidad de distribuir los servicios lo justifican, se deberá evaluar una infraestructura de persistencia y almacenamiento diferente.

### 5.3. Conectividad del establecimiento

Los teléfonos necesitan conectarse al servidor para acceder a la interfaz y enviar los videos.

La instalación deberá considerar:

- Cobertura Wi-Fi suficiente en las mesas y sectores donde se encuentren los espectadores.
- Conectividad a Internet cuando el servidor no esté disponible directamente dentro de la red local o cuando se requieran servicios externos.
- Capacidad de transferencia suficiente para recibir varios videos durante una misma función.
- Disponibilidad de una conexión estable durante el espectáculo.

El volumen de transferencia dependerá principalmente de la cantidad de participantes que envíen material, la duración de los videos y la calidad de grabación de los teléfonos.

En una función con muchos participantes, la capacidad de recepción de archivos puede ser más importante que la capacidad de procesamiento de la aplicación web.

### 5.4. Acceso HTTPS y Cloudflare

Durante las pruebas se utilizó Cloudflare Quick Tunnel para acceder desde teléfonos externos a la aplicación Flask que se ejecutaba en el equipo local.

Este mecanismo proporcionó una dirección HTTPS temporal sin necesidad de contratar un servidor público ni configurar directamente el acceso desde Internet al equipo de pruebas.

El acceso HTTPS permitió verificar desde un teléfono conectado mediante datos móviles el flujo de captura directa desde la cámara, envío e ingesta del video.

Cloudflare se utilizó como solución provisoria de acceso remoto para pruebas. El túnel temporal no constituye un despliegue permanente ni reemplaza la infraestructura necesaria para una operación estable.

Para una instalación definitiva deberá definirse cómo se ofrecerá el acceso HTTPS: mediante un dominio propio y un servicio de alojamiento público, mediante un servidor del establecimiento con conectividad adecuada o mediante otra solución equivalente.

### 5.5. Herramientas de procesamiento

El procesamiento audiovisual utiliza herramientas externas de FFmpeg y FFprobe.

Estas herramientas deben estar instaladas y disponibles en el entorno donde se ejecuten las tareas de validación y normalización.

Para una operación permanente también deberá considerarse la capacidad de procesamiento del equipo o servidor, especialmente si se pretende procesar varias grabaciones de una misma función.

## 6. Alternativas de instalación

### 6.1. Servidor propio en el establecimiento

La aplicación puede ejecutarse en un equipo dedicado dentro del establecimiento.

Esta alternativa permite mantener los datos y archivos localmente y aprovechar la red interna para la comunicación con los teléfonos.

Será necesario contar con:

- Un equipo que permanezca encendido durante la operación.
- Almacenamiento suficiente para los archivos audiovisuales.
- Red local y Wi-Fi con cobertura adecuada.
- Conectividad a Internet para los servicios que la requieran.
- Configuración de acceso HTTPS si se necesita acceder desde redes externas.
- Mantenimiento, actualizaciones y copias de seguridad.

El costo inicial dependerá del equipo disponible y de la capacidad que sea necesario incorporar. También deberán contemplarse electricidad, conectividad, mantenimiento y eventual reemplazo de componentes.

### 6.2. Servidor o alojamiento contratado

Otra alternativa es contratar un servicio de alojamiento que permita ejecutar la aplicación Flask.

En ese caso, los teléfonos enviarían los videos directamente al servicio externo. El almacenamiento y el procesamiento también podrían realizarse allí, según las características del servicio contratado.

La elección del proveedor deberá contemplar:

- Compatibilidad con aplicaciones Python y Flask.
- Posibilidad de ejecutar procesos de procesamiento audiovisual.
- Almacenamiento persistente para archivos de gran tamaño.
- Capacidad de transferencia de datos.
- Recursos suficientes para recibir varias cargas simultáneas.
- Copias de seguridad y recuperación.
- Dominio y acceso HTTPS.
- Posibilidad de ampliar los recursos cuando aumente la demanda.

No todos los servicios de alojamiento de aplicaciones web son adecuados para almacenar y procesar archivos audiovisuales. En particular, será necesario comprobar que el almacenamiento sea persistente y que el servicio permita ejecutar las tareas de procesamiento previstas.

### 6.3. Esquema combinado

También puede utilizarse una combinación de recursos propios y externos.

Por ejemplo, el establecimiento podría conservar localmente el material original y utilizar un servicio externo para la entrega de videos, o alojar la aplicación y el almacenamiento en la nube.

La decisión dependerá de los costos de transferencia, la capacidad de almacenamiento, la disponibilidad requerida y la conveniencia operativa.

## 7. Componentes para estimar los costos

Los costos de una instalación dependerán de la cantidad de funciones, participantes y material audiovisual que se genere.

Para preparar un presupuesto deberán evaluarse, como mínimo, los siguientes componentes:

| Componente | Qué se debe presupuestar |
|---|---|
| Servidor o equipo local | Compra, alquiler, mantenimiento y consumo eléctrico. |
| Alojamiento de la aplicación | Servicio compatible con Python y Flask, si se utiliza infraestructura externa. |
| Dominio y HTTPS | Dominio propio y servicios necesarios para ofrecer acceso seguro y estable. |
| Conectividad | Internet, red local y Wi-Fi con cobertura suficiente. |
| Almacenamiento | Espacio para originales, archivos procesados, temporales y copias de seguridad. |
| Transferencia de datos | Volumen de videos recibidos y entregados, especialmente si se utiliza alojamiento externo. |
| Procesamiento audiovisual | Recursos necesarios para normalizar, sincronizar y componer los videos. |
| Servicios de correo | Envío de enlaces y notificaciones a los participantes. |
| Integraciones con redes sociales | Requisitos de cuentas, APIs, permisos, servicios intermedios y posibles cargos. |
| Operación y mantenimiento | Supervisión, soporte, actualizaciones, gestión de datos y resolución de incidentes. |

### 7.1. Variables que determinan el consumo

Para dimensionar la infraestructura conviene estimar:

- Cantidad de funciones por mes.
- Cantidad promedio y máxima de participantes por función.
- Porcentaje de participantes que enviará videos.
- Duración promedio de cada grabación.
- Calidad y tamaño promedio de los archivos.
- Tiempo durante el cual se conservarán los originales.
- Cantidad de videos individuales que se generarán.
- Tiempo de conservación de los resultados finales.
- Cantidad de publicaciones y entregas previstas.

El almacenamiento necesario no depende solamente de la cantidad de participantes: también debe contemplar que durante el procesamiento pueden coexistir el original, los archivos intermedios y el resultado final.

La transferencia de datos dependerá de cuántos videos se reciban y de cuántas veces se descarguen o entreguen los resultados.

### 7.2. Integración con Instagram y Meta

La difusión automatizada es una posibilidad de evolución del sistema, no una funcionalidad actualmente disponible.

Antes de presupuestarla será necesario definir qué operaciones se pretenden automatizar: publicación de videos, imágenes, historias u otros formatos; administración de cuentas; selección del material; programación de publicaciones; y seguimiento de resultados.

También habrá que verificar las condiciones vigentes de las APIs de Meta, los tipos de cuenta admitidos, los permisos, los procesos de autorización o revisión y las restricciones aplicables.

El presupuesto deberá distinguir los posibles costos directos de los servicios externos de los costos de desarrollo, mantenimiento y operación de la integración.

No se asignan importes en este documento porque dependen de la escala de uso, del proveedor elegido y de las condiciones vigentes al momento de implementar cada servicio.

## 8. Operación durante una función

Una vez instalada la plataforma, el flujo operativo previsto para una función sería:

1. El responsable prepara la función y verifica que las mesas estén disponibles.
2. Los códigos QR se encuentran visibles en las mesas.
3. Los espectadores acceden desde sus teléfonos.
4. Cada participante inicia su participación y registra sus decisiones de autorización.
5. Los participantes realizan sus grabaciones y envían los videos.
6. El sistema recibe y conserva los originales.
7. Al finalizar la función, el material queda disponible para los procesos posteriores.
8. Se ejecutan las tareas de normalización, sincronización y composición.
9. Se generan los videos individuales que correspondan.
10. Se entregan los resultados a los participantes que hayan autorizado esa finalidad.
11. Se selecciona el material autorizado para las publicaciones públicas.

En la etapa actual, los primeros seis pasos cuentan con distintos grados de implementación y verificación. Se verificaron desde dispositivos móviles el acceso, la participación, las autorizaciones, la captura directa desde la cámara, el envío y la recuperación del archivo original. Estas pruebas técnicas no equivalen todavía a una operación integral durante una función real. Los procesos posteriores de producción, entrega final y publicación todavía requieren desarrollo.

La operación real también deberá contemplar la supervisión de las cargas, la disponibilidad de espacio, los problemas de conectividad y la posibilidad de que algunos participantes no completen el proceso.

## 9. Estado general del proyecto

La siguiente tabla resume el estado funcional de la plataforma.

| Área | Estado |
|---|---|
| Configuración de funciones y mesas | Implementada |
| Acceso web desde teléfonos | Implementado y verificado |
| Creación y reemplazo de participaciones | Implementado y verificado |
| Registro de autorizaciones independientes | Implementado y verificado |
| Captura y recepción de videos desde dispositivos móviles | Implementada y verificada mediante pruebas técnicas desde teléfonos |
| Validación técnica de los videos | Implementada y probada |
| Persistencia de trabajos de normalización y leases | Implementada |
| Persistencia de informes de conformidad y activos derivados | Implementada |
| Gestión persistente de perfiles y versiones de normalización | Pendiente |
| Almacenamiento de originales y asociación con participaciones | Implementado y verificado |
| Registro del destino de entrega | Implementado |
| Recuperación del archivo original | Implementada |
| Generación y administración de QR físicos | Pendiente |
| Procesamiento automático mediante workers | Pendiente |
| Gestión persistente de perfiles de normalización | Pendiente |
| Sincronización con audio de consola | Pendiente |
| Composición de videos individuales | Pendiente |
| Generación del enlace de entrega final | Pendiente |
| Envío automático por correo electrónico | Pendiente |
| Integración con Instagram y Meta | Pendiente |
| Publicación automatizada de contenido | Pendiente |
| Operación permanente en un establecimiento | Pendiente de definir e implementar |

## 10. Consideraciones para una primera instalación

Para poner en funcionamiento una primera versión operativa en el establecimiento no es necesario implementar de inmediato todas las funcionalidades previstas.

Una primera etapa podría concentrarse en:

- Disponer de un servidor o equipo que ejecute la aplicación.
- Configurar las funciones y mesas.
- Generar e instalar los códigos QR.
- Garantizar la conectividad de los teléfonos.
- Recibir y conservar los videos originales.
- Registrar correctamente las autorizaciones.
- Contar con almacenamiento suficiente y copias de seguridad.

Esta instalación permitiría probar la participación de los espectadores y la recepción del material durante funciones reales. Las pruebas técnicas realizadas hasta ahora verifican componentes del circuito desde dispositivos móviles, pero no sustituyen esa validación operativa en el establecimiento.

La segunda etapa podría incorporar el procesamiento automático, la sincronización con el audio del espectáculo, la composición de los videos individuales y su entrega.

Finalmente, las integraciones con redes sociales permitirían ampliar el uso del material autorizado para la difusión del establecimiento.

La infraestructura definitiva deberá dimensionarse de acuerdo con la cantidad de funciones y participantes esperados. Es posible comenzar con una instalación acotada y ampliar los recursos a medida que se incorporen las etapas de procesamiento y distribución.

---

**Documentos relacionados**

- [README del proyecto](../README.md): estado de implementación y dependencias.
- [Modelo conceptual del dominio](domain-model.md): conceptos y relaciones principales.
- [Modelo lógico](logical-model.md): representación lógica de la información.
- [Verificación del flujo móvil de ingesta](verification/mobile-ingestion-flow.md): evidencia de las pruebas funcionales.
- [Pruebas locales y verificación operativa](operations/local-testing.md): procedimiento de ejecución y pruebas.