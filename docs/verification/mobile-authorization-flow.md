# Verificación funcional: autorizaciones desde dispositivo móvil

- **Fecha:** 2026-12-27
- **Proyecto:** Event Media Platform
- **Área:** interfaz web, autorizaciones y persistencia SQLite
- **Tipo:** prueba funcional manual

## 1. Propósito

Registrar los resultados de la prueba funcional del flujo de autorizaciones desde un dispositivo móvil conectado a la misma red local que el servidor Flask.

La prueba se concentró en el registro de decisiones, la independencia entre finalidades, la conservación del historial y la recuperación del estado persistido después de recargar la interfaz.

## 2. Alcance

Se verificaron:

- Acceso a la interfaz web desde un teléfono.
- Detección de una participación vigente.
- Registro de decisiones de autorización y denegación.
- Independencia entre las finalidades de entrega individual y publicación pública.
- Conservación de decisiones anteriores.
- Precedencia de la última decisión para una misma finalidad.
- Persistencia y recuperación del estado desde SQLite.

No se consideró parte de esta prueba:

- La generación o lectura de códigos QR físicos.
- La validación jurídica del mecanismo de consentimiento.
- La certificación de la experiencia de usuario del reemplazo de participaciones.
- La ingesta, sincronización o producción audiovisual.

## 3. Entorno

- Servidor Flask ejecutado en un equipo de la red local.
- Acceso desde un teléfono conectado a la misma red Wi-Fi.
- Base de datos SQLite local.
- Dos referencias de mesa configuradas para las pruebas.
- Función de prueba aprovisionada mediante la configuración de la aplicación.

La dirección IP y los identificadores concretos utilizados durante la prueba se omiten porque son datos propios del entorno local y no son necesarios para reproducir el procedimiento.

La URL se construye con la dirección del equipo que ejecuta Flask, el puerto configurado y la referencia de mesa:

`http://<direccion-del-servidor>:5000/mesa/<referencia-de-mesa>`

El servidor debe escuchar en una interfaz accesible desde la red local.

## 4. Procedimiento realizado

1. Se inició la aplicación web Flask con persistencia SQLite.
2. Se accedió desde el teléfono a la página correspondiente a Mesa 1.
3. Se observó la detección de una participación vigente y la presentación de un conflicto de participación.
4. Se interactuó con las opciones de autorización disponibles en la interfaz.
5. Se registró una autorización para `INDIVIDUAL_DELIVERY`.
6. Se registró una denegación para `PUBLICATION`.
7. Se cambió la decisión de `INDIVIDUAL_DELIVERY` a denegada.
8. Se volvió a conceder `INDIVIDUAL_DELIVERY`.
9. Se recargó la página desde el teléfono.
10. Se comprobó que la interfaz recuperó los estados persistidos.

La presentación del conflicto y las opciones de autorización coexistieron durante la interacción observada. Esta prueba no permite certificar que el orden de presentación del flujo de reemplazo sea el definitivo.

## 5. Evidencia de persistencia

Se inspeccionó la base SQLite mediante consultas de solo lectura.

La tabla `authorizations` contiene, entre otros, los siguientes campos:

- `id`
- `participation_id`
- `purpose`
- `granted`
- `recorded_at`
- `decision_sequence`

La tabla `participations` contiene, entre otros:

- `id`
- `function_id`
- `browser_reference`
- `table_reference`
- `created_at`
- `is_current`
- `superseded_by`

La inspección permitió identificar una participación vigente de Mesa 1 y una participación anterior conservada como histórica y vinculada a la vigente mediante el mecanismo de reemplazo.

No se incluyen identificadores internos de la base de prueba.

### 5.1 Decisiones observadas

Para la participación vigente de Mesa 1 se encontraron los siguientes registros:

| Finalidad | Decisión | Secuencia |
|---|---|---:|
| `INDIVIDUAL_DELIVERY` | Concedida | 1 |
| `PUBLICATION` | Denegada | 1 |
| `INDIVIDUAL_DELIVERY` | Denegada | 2 |
| `INDIVIDUAL_DELIVERY` | Concedida | 3 |

Los registros confirman que:

- La entrega individual y la publicación pública mantienen historiales independientes.
- Las decisiones anteriores no se sobrescriben.
- La secuencia aumenta independientemente para cada finalidad.
- La última decisión de `INDIVIDUAL_DELIVERY` es la que determina su estado vigente.
- La denegación de `PUBLICATION` no modifica el estado de `INDIVIDUAL_DELIVERY`.

## 6. Resultados

| Comprobación | Resultado |
|---|---|
| Acceso desde dispositivo móvil | Correcto |
| Registro de autorización para entrega individual | Correcto |
| Registro de denegación para publicación | Correcto |
| Cambio posterior de autorización a denegación | Correcto |
| Nueva concesión posterior | Correcto |
| Conservación del historial de decisiones | Correcto |
| Secuencia independiente por finalidad | Correcto |
| Persistencia en SQLite | Correcto |
| Recuperación del estado después de recargar | Correcto |
| Asociación de las decisiones con la participación vigente | Confirmada mediante inspección de SQLite |

## 7. Conclusiones

La prueba confirma el funcionamiento del flujo de registro de autorizaciones desde un teléfono y su persistencia en SQLite.

Las finalidades `INDIVIDUAL_DELIVERY` y `PUBLICATION` son independientes. El historial conserva todas las decisiones y la secuencia determina cuál es la vigente para cada finalidad.

La recarga de la página recupera los estados persistidos y los presenta nuevamente en la interfaz.

La inspección de SQLite también permitió comprobar que las decisiones observadas pertenecen a la participación vigente de Mesa 1, mientras que la participación anterior permanece como registro histórico.

## 8. Limitaciones y tareas pendientes

- No se probaron códigos QR físicos.
- No se certificó el flujo completo de reemplazo desde la perspectiva de la experiencia de usuario.
- Debe revisarse la presentación y el orden del conflicto de participación y las opciones de autorización.
- No se evaluó la validez jurídica ni la suficiencia legal del mecanismo de consentimiento.
- La prueba no cubrió ingesta, sincronización ni producción audiovisual.
- La operación local para reiniciar los datos de demostración y comenzar nuevas pruebas todavía está pendiente.

Este documento registra el comportamiento observado en una prueba funcional concreta. No implica que las funcionalidades no incluidas en el alcance estén implementadas o verificadas.
