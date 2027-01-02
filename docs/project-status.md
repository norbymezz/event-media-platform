# Estado del proyecto

**Fecha de actualización:** 2027-01-02\
**Rama:** `main`\
**Último commit remoto:** `16ac20f` — Refactor media normalization to use streams

Este documento es la fuente de referencia para el estado vigente del proyecto: funcionalidades implementadas, integraciones pendientes y verificaciones realizadas. Los detalles del dominio, los contratos y las decisiones técnicas se mantienen en sus documentos especializados.

## 1. Estado general

La plataforma dispone de un circuito funcional para registrar participaciones de espectadores, gestionar autorizaciones, recibir y almacenar archivos audiovisuales originales y permitir su entrega individual bajo autorización.

La normalización audiovisual cuenta con componentes de dominio, evaluación, ejecución mediante FFmpeg, persistencia de perfiles, trabajos e intentos, y un worker de aplicación capaz de ejecutar trabajos identificados mediante reclamación transaccional y leases. El circuito de ingesta crea transaccionalmente un trabajo de normalización asociado al archivo original y al perfil versionado correspondiente. El worker puede ejecutar esos trabajos de forma explícita; todavía no existe un mecanismo de despacho automático.

## 2. Funcionalidades implementadas

- Gestión de funciones, participaciones y estado de vigencia.
- Registro de autorizaciones independientes para entrega individual y publicación, conservando el historial de decisiones.
- Ingesta de archivos originales con reservas, validaciones, persistencia y compensación ante fallos, incluyendo la creación transaccional del trabajo de normalización asociado.
- Almacenamiento de activos audiovisuales y sus metadatos técnicos.
- Asociación entre participaciones y activos, con soporte para activos compartidos.
- Entrega individual de originales, condicionada a la vigencia de la participación, la autorización correspondiente y la asociación del activo.
- Persistencia SQLite de activos, asociaciones, perfiles versionados, trabajos e intentos de normalización.
- Herramienta controlada para restablecer participaciones de prueba, con protecciones para recursos compartidos y trabajos en procesamiento.
- Suite automatizada y workflow de integración continua mediante GitHub Actions.

## 3. Normalización audiovisual

Están implementados:

- Perfiles de normalización identificados por perfil y versión, con persistencia independiente e inmutabilidad.
- Evaluación de conformidad mediante criterios técnicos y un informe de validación.
- Adaptador de normalización basado en FFmpeg y FFprobe.
- Servicio de aplicación para ejecutar la normalización y evaluar el resultado.
- Worker de aplicación para ejecutar un trabajo identificado, gestionar su intento y coordinar la persistencia del resultado.
- Procesamiento mediante streams, con almacenamiento aislado de las salidas de cada intento.
- Persistencia de trabajos con identidad por activo original y versión del perfil.
- Integración con la ingesta: los trabajos de normalización se crean y persisten junto con el registro del archivo original y su asociación con la participación.
- Estados de trabajo `PENDING`, `PROCESSING`, `FAILED` y `COMPLETED`.
- Reclamación transaccional de trabajos mediante leases y tokens de ejecución.
- Registro persistente e inmutable de intentos, con estados `PROCESSING`, `COMPLETED`, `FAILED` y `LEASE_EXPIRED`.
- Persistencia del resultado, los metadatos del derivado y el informe de validación.

La persistencia permite coordinar el ciclo de vida de los trabajos. El worker ejecuta explícitamente los trabajos identificados, pero todavía no existe un mecanismo autónomo de selección y despacho de trabajos pendientes.

## 4. Integraciones pendientes

- Incorporar un mecanismo de despacho automático que seleccione y entregue trabajos pendientes al worker.
- Definir e implementar la operación de renovación de leases si la duración de las ejecuciones lo requiere.
- Integrar los activos derivados en el circuito de entrega.
- Aplicar una política efectiva de disponibilidad de derivados según su conformidad. La evaluación y persistencia de resultados `COMPLIANT`, `NON_COMPLIANT` e `INDETERMINATE` no equivalen por sí mismas a una autorización de consumo.
- Implementar la sincronización del material aportado por espectadores con el audio de referencia de la función y la composición audiovisual correspondiente.
- Completar las verificaciones de captura móvil en dispositivos reales.

## 5. Interfaz móvil y verificaciones manuales

Los flujos de autorización, ingesta y reemplazo de archivos cuentan con documentación de verificaciones manuales anteriores. Esas evidencias describen las condiciones y los resultados de las pruebas realizadas en sus respectivas fechas; no deben interpretarse como una nueva verificación de cada cambio posterior.

Se incorporó localmente un mecanismo de diagnóstico de cámara activable mediante `?camera-diagnostics=1`. Su validación en Chrome para Android y Safari para iPhone está pendiente.

## 6. Verificación automatizada

Última ejecución informada:

```text
python -m pytest -q

542 passed, 1 skipped, 40 subtests passed in 34.41s
```

La ejecución terminó correctamente. El resultado corresponde al estado local probado el 2027-01-02 e incluye la integración de la ingesta con el worker de normalización, verificada mediante una prueba end-to-end con persistencia SQLite y almacenamiento local reales. No implica que esos cambios locales estén incluidos en el último commit remoto.

## 7. Documentación de referencia

| Documento | Fuente de referencia |
|---|---|
| Modelo conceptual y reglas del dominio | `docs/domain-model.md` |
| Modelo lógico independiente de tecnología | `docs/logical-model.md` |
| Arquitectura general y operación | `docs/system-overview.md` |
| Persistencia SQLite | `docs/sqlite-persistence.md` |
| Pruebas locales | `docs/operations/local-testing.md` |
| Restablecimiento de participaciones de prueba | `docs/operations/reset-test-participations.md` |
| Verificación de autorizaciones móviles | `docs/verification/mobile-authorization-flow.md` |
| Verificación de ingesta móvil | `docs/verification/mobile-ingestion-flow.md` |
| Decisiones arquitectónicas | `docs/decisions/` |

## 8. Evolución reciente

| Fecha | Hito |
|---|---|
| 2026-12-30 | Ingesta transaccional de archivos originales (`e4ceff4`). |
| 2026-12-31 | Autorización individual obligatoria para finalizar la entrega (`889396d`). |
| 2026-12-31 | Herramienta controlada para restablecer participaciones de prueba (`cd8c848`). |
| 2026-12-31 | Workflow de pruebas automatizadas (`a76b2d9`). |
| 2026-12-31 | Persistencia de perfiles de normalización versionados (`9f97a75`). |
| 2027-01-01 | Registro de intentos de normalización (`d4a131b`). |
| 2027-01-01 | Persistencia de intentos de normalización (`ecc40d0`). |
| 2027-01-02 | Integración transaccional de la ingesta con el worker de normalización y verificación end-to-end. |

Este registro contiene hitos representativos, no un duplicado del historial completo de Git.