
from __future__ import annotations

import argparse
import difflib
import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

EXPECTED = {
    "README.md": {
        "sha256": "cd9580e4e56fdb006db163c9134820be8764a16b165a4ae88034436e3e302864",
        "bom": True,
        "eol": b"\r\n",
        "eol_count": 292,
    },
    "docs/domain-model.md": {
        "sha256": "a271781c29bb06cb370fe13f1e403982f0a53576d2310bab55a54510acb97940",
        "bom": False,
        "eol": b"\n",
        "eol_count": 630,
    },
    "docs/logical-model.md": {
        "sha256": "65d897f407e9bb54235a49ede49e6bc913053db51b56106e7c9e76ffec184a6f",
        "bom": False,
        "eol": b"\n",
        "eol_count": 495,
    },
    "docs/verification/mobile-ingestion-flow.md": {
        "sha256": "938f7781084b2178181acedd084bb2d88cb89fa30c12557e413e94a648bb1f4c",
        "bom": False,
        "eol": b"\n",
        "eol_count": 142,
    },
    "docs/operations/local-testing.md": {
        "sha256": "727563e455003d047c0d6f31fcfde5fc50377be9a3bc216c213dc033325ab41a",
        "bom": False,
        "eol": b"\n",
        "eol_count": 241,
    },
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_bytes(path: Path, expected: dict) -> tuple[bytes, str, bool]:
    raw = path.read_bytes()

    if sha256(raw) != expected["sha256"]:
        raise ValueError(
            f"{path}: SHA-256 distinto del esperado. No se modifica."
        )

    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom != expected["bom"]:
        raise ValueError(f"{path}: BOM distinto del esperado.")

    payload = raw[3:] if bom else raw

    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: UTF-8 inválido: {exc}") from exc

    if b"\r\n" in payload:
        without_crlf = payload.replace(b"\r\n", b"")
        if b"\r" in without_crlf or b"\n" in without_crlf:
            raise ValueError(f"{path}: finales de línea mixtos.")
        detected_eol = b"\r\n"
    elif b"\r" in payload:
        raise ValueError(f"{path}: finales de línea CR aislados.")
    else:
        detected_eol = b"\n"

    if detected_eol != expected["eol"]:
        raise ValueError(f"{path}: tipo de final de línea inesperado.")

    eol_count = payload.count(detected_eol)
    if eol_count != expected["eol_count"]:
        raise ValueError(
            f"{path}: cantidad de finales de línea inesperada: "
            f"{eol_count}."
        )

    # El texto interno usa LF. El archivo original permanece intacto
    # hasta que se serializa la versión preparada.
    return raw, text.replace("\r\n", "\n"), bom


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(
            f"{label}: el ancla debía aparecer una vez; aparece {count}."
        )
    return text.replace(old, new, 1)


def replace_between(
    text: str,
    start: str,
    end: str,
    replacement: str,
    label: str,
) -> str:
    if text.count(start) != 1:
        raise ValueError(f"{label}: ancla inicial no única.")
    if text.count(end) != 1:
        raise ValueError(f"{label}: ancla final no única.")

    start_index = text.index(start)
    end_index = text.index(end)

    if end_index <= start_index:
        raise ValueError(f"{label}: orden de anclas inválido.")

    return text[:start_index] + replacement + text[end_index:]


def replace_tail(text: str, start: str, replacement: str, label: str) -> str:
    if text.count(start) != 1:
        raise ValueError(f"{label}: ancla no única.")
    return text[:text.index(start)] + replacement


def apply_edits(path: str, text: str) -> str:
    if path == "README.md":
        text = replace_once(
            text,
            """Se realizaron pruebas funcionales desde dos teléfonos y dos mesas diferentes, conectados a la misma red local.

La captura directa desde la cámara se verificó desde un teléfono mediante HTTPS proporcionado por un túnel público de Cloudflare. No se confirmó si se utilizaron datos móviles.""",
            """Se realizaron pruebas funcionales desde dos teléfonos y dos mesas diferentes. Se verificó el acceso tanto desde la misma red Wi-Fi local como mediante datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal.

Se verificó la captura directa desde la cámara del teléfono. También se utilizó un video previamente grabado como recurso adicional de prueba de ingesta. El uso de un archivo pregrabado durante las pruebas no implica que deba ofrecerse esa opción en la interfaz del espectador.""",
            "README: pruebas móviles",
        )
        text = replace_once(
            text,
            "Última ejecución de la suite automatizada: **430 pruebas aprobadas**.",
            "Última ejecución informada de la suite automatizada: **472 pruebas aprobadas y 40 subtests aprobados**.",
            "README: resultado de suite",
        )
        text = replace_tail(
            text,
            "## Próximas tareas\n",
            """## Próximas tareas

### Operación

1. Definir e implementar una operación controlada de limpieza y reinicio de datos de prueba. Su alcance debe contemplar participaciones, autorizaciones y revocaciones, activos audiovisuales, trabajos de normalización y archivos físicos asociados. También debe definirse qué configuración se conserva.
2. Implementar la generación, administración e impresión de códigos QR físicos.

### Interfaz móvil

3. Revisar la experiencia de captura en teléfonos: centrar la vista previa, ajustar su tamaño y posición a la pantalla y mejorar la accesibilidad de los botones.
4. Ocultar o deshabilitar en la interfaz del espectador la selección de videos pregrabados, priorizando la captura directa desde la cámara. Se conserva el soporte interno de ingesta de archivos para pruebas e integraciones.

### Ingesta y entrega

5. Incorporar validación de formato de correo electrónico en el servidor y cobertura HTTP para el camino exitoso de finalización y el rechazo de direcciones inválidas.
6. Implementar el envío efectivo del enlace individual por correo electrónico.

### Infraestructura de procesamiento audiovisual

7. Implementar la persistencia de perfiles de normalización y sus versiones.
8. Implementar la infraestructura de workers que coordine la ejecución automática de los trabajos de normalización.

### Producción audiovisual

9. Definir la política que habilita los activos derivados para entrega, composición y publicación.
10. Implementar la sincronización audiovisual y la composición de producciones individuales.
""",
            "README: próximas tareas",
        )

    elif path == "docs/domain-model.md":
        text = replace_once(
            text,
            """### 4.5 PARTICIPATION

Representa la participación individual de una persona en una función.

En el alcance inicial:
- Una persona inicia la participación mediante el QR de una mesa.
- La persona autoriza el uso de su propia imagen y voz.
- Puede grabar desde el navegador o cargar un archivo previamente grabado.

La participación se identifica mediante la combinación de una referencia anónima y opaca del navegador, la función y la mesa.""",
            """### 4.5 PARTICIPATION

Representa la participación individual de una persona en una función.

En el alcance inicial:
- Una persona inicia la participación mediante el QR de una mesa.
- La persona registra las decisiones de autorización correspondientes al uso de su imagen y voz.
- Puede grabar directamente desde el navegador mediante la cámara del dispositivo.

La interfaz del espectador prioriza la captura directa y no ofrece la selección de archivos previamente grabados. El soporte interno de ingesta de archivos se conserva para pruebas e integraciones.

La participación se identifica mediante la combinación de una referencia anónima y opaca del navegador, la función y la mesa.""",
            "domain-model: PARTICIPATION",
        )
        text = replace_once(
            text,
            """El registro de un destino no concede autorizaciones ni implica que se haya realizado una entrega o enviado una comunicación. La disponibilidad de un destino es independiente de las decisiones registradas en `AUTHORIZATION`.""",
            """El registro de un destino no concede autorizaciones ni implica que se haya realizado una entrega o enviado una comunicación. La disponibilidad de un destino es independiente de las decisiones registradas en `AUTHORIZATION`.

Que `value` no esté vacío no implica que se haya validado la sintaxis de una dirección de correo electrónico. Esa validación debe realizarse en la capa de aplicación. El registro tampoco implica que se haya enviado un correo, generado un enlace o completado una entrega.""",
            "domain-model: DELIVERY_DESTINATION",
        )
        text = replace_between(
            text,
            "## 6. Alcance inicial del sistema\n",
            "## 7. Principios arquitectónicos\n",
            """## 6. Alcance inicial del sistema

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

""",
            "domain-model: alcance inicial",
        )
        text = replace_once(
            text,
            "El circuito integral de captura y carga de videos se verificó desde un dispositivo móvil mediante HTTPS a través de un túnel de Cloudflare; no se verificó el acceso mediante datos móviles.",
            "El circuito integral de captura e ingesta se verificó desde dispositivos móviles tanto en la red Wi-Fi local como mediante datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal.",
            "domain-model: verificación de ingesta",
        )
        text = replace_once(
            text,
            "La persistencia de trabajos de normalización está implementada en SQLite, incluyendo estados, leases de ejecución, recuperación de trabajos cuyo lease venció e informes de conformidad. La finalización persiste transaccionalmente el estado del trabajo, el informe, el activo derivado, las relaciones de derivación y su `storage_key`. El adaptador concreto de FFmpeg está implementado y probado. Siguen pendientes el worker que coordine la ejecución automática de los trabajos y la persistencia de perfiles y sus versiones como entidades independientes.",
            "La persistencia de trabajos de normalización está implementada en SQLite, incluyendo estados, leases de ejecución, recuperación de trabajos cuyo lease venció e informes de conformidad. La finalización persiste transaccionalmente el estado del trabajo, el informe, el activo derivado, las relaciones de derivación y su `storage_key`. El adaptador concreto de FFmpeg está implementado y probado. La ejecución automática de los trabajos mediante workers y la persistencia de perfiles y sus versiones como entidades independientes siguen pendientes.",
            "domain-model: normalización",
        )
        text = replace_once(
            text,
            "El punto de entrada ejecutable y la interfaz web Flask están implementados. El circuito integral de captura y carga de videos se verificó desde un dispositivo móvil mediante HTTPS a través de un túnel de Cloudflare. La prueba no verificó el acceso mediante datos móviles.",
            "El punto de entrada ejecutable y la interfaz web Flask están implementados. El circuito integral de captura e ingesta se verificó desde dispositivos móviles mediante Wi-Fi local y datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal. Este túnel permitió las pruebas de acceso externo, pero no constituye un despliegue permanente.",
            "domain-model: infraestructura",
        )
        text = replace_once(
            text,
            "La interfaz web permite finalizar una participación después de recibir el video, siempre que exista una decisión explícita para `PUBLICATION` y se registre un destino de correo electrónico. La decisión puede ser de concesión o de denegación y permanece independiente de `INDIVIDUAL_DELIVERY`. El correo se crea o actualiza como destino de entrega individual futura. Esta operación no envía correos ni genera enlaces o producciones. El flujo está cubierto por pruebas automatizadas; también fue verificado manualmente desde un teléfono móvil.",
            "La interfaz web permite finalizar una participación después de recibir el video, siempre que exista una decisión explícita para `PUBLICATION` y se registre un destino de correo electrónico. La decisión puede ser de concesión o de denegación y permanece independiente de `INDIVIDUAL_DELIVERY`. El correo se crea o actualiza como destino de entrega individual futura. Esta operación no envía correos ni genera enlaces o producciones. El flujo fue verificado manualmente desde un teléfono móvil. La cobertura HTTP automatizada del camino exitoso de finalización y de la validación de direcciones de correo electrónico está pendiente.",
            "domain-model: finalización",
        )
        text = replace_tail(
            text,
            "Continúan pendientes:\n",
            """Continúan pendientes:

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
""",
            "domain-model: pendientes",
        )

    elif path == "docs/logical-model.md":
        text = replace_once(
            text,
            "- Gestión de identidad de las personas participantes.",
            "- No se modela una identidad personal verificada de las personas participantes. El nombre descriptivo opcional se encuentra en evaluación y no constituye un requisito definido.",
            "logical-model: identidad",
        )
        text = replace_once(
            text,
            "Los contratos de dominio y aplicación para la ejecución técnica de normalización y la validación de conformidad están definidos. La validación de contenido mediante FFprobe está integrada en el proceso de ingesta. La persistencia de jobs de normalización, informes de conformidad y activos derivados está implementada. Todavía están pendientes la persistencia específica de perfiles de normalización y un worker que coordine la ejecución completa de los jobs. La política general de habilitación de activos derivados para su consumo también está pendiente de definición.",
            "Los contratos de dominio y aplicación para la ejecución técnica de normalización y la validación de conformidad están definidos. La validación de contenido mediante FFprobe está integrada en el proceso de ingesta. La persistencia de jobs de normalización, informes de conformidad y activos derivados está implementada. Todavía están pendientes la persistencia específica de perfiles de normalización y un worker que coordine la ejecución completa de los jobs. Los workers constituyen infraestructura de procesamiento que conecta la ingesta de la primera etapa con el procesamiento audiovisual posterior. La política general de habilitación de activos derivados para su consumo también está pendiente de definición. El correo electrónico se modela como destino de entrega y no como identidad personal.",
            "logical-model: estado de normalización",
        )

    elif path == "docs/verification/mobile-ingestion-flow.md":
        text = replace_once(
            text,
            "- Acceso a la interfaz desde un teléfono conectado a la misma red local.\n- Captura directa desde la cámara del teléfono mediante HTTPS, utilizando un túnel público de Cloudflare.",
            "- Acceso a la interfaz desde teléfonos conectados a la misma red Wi-Fi local.\n- Acceso desde un teléfono mediante datos móviles, utilizando HTTPS a través de un Cloudflare Quick Tunnel temporal.\n- Captura directa desde la cámara del teléfono mediante el navegador.",
            "mobile-ingestion: alcance",
        )
        text = replace_once(
            text,
            "No se verificaron los códigos QR físicos ni el uso específico de datos móviles.",
            "No se verificaron los códigos QR físicos. El acceso mediante datos móviles sí fue probado utilizando un Cloudflare Quick Tunnel temporal.",
            "mobile-ingestion: limitaciones de alcance",
        )
        text = replace_once(
            text,
            "6. Se seleccionó y envió un video previamente grabado.",
            "6. Se realizó una captura directa desde la cámara del teléfono y se envió el video. Además, se utilizó un archivo de video previamente grabado como recurso adicional de prueba de ingesta.",
            "mobile-ingestion: procedimiento",
        )
        text = replace_once(
            text,
            "| Acceso desde teléfono en red local | Correcto |",
            "| Acceso desde teléfono por Wi-Fi local y datos móviles mediante Quick Tunnel | Correcto |",
            "mobile-ingestion: resultados",
        )
        text = replace_once(
            text,
            "La prueba integral confirma el funcionamiento del flujo de captura e ingesta desde un dispositivo móvil mediante HTTPS, utilizando un túnel público de Cloudflare.",
            "La prueba integral confirma el funcionamiento del flujo de captura e ingesta desde dispositivos móviles tanto en la red Wi-Fi local como mediante datos móviles. Para el acceso externo se utilizó HTTPS a través de un Cloudflare Quick Tunnel temporal.",
            "mobile-ingestion: conclusión",
        )
        text = replace_once(
            text,
            "La prueba valida la captura directa desde la cámara del teléfono mediante el navegador móvil, así como la recepción y persistencia del archivo original. No valida la correspondencia temporal del video con los segmentos de la función.",
            "La prueba valida la captura directa desde la cámara del teléfono mediante el navegador móvil, así como la recepción y persistencia del archivo original. También se utilizó un video previamente grabado como recurso adicional de prueba. No se verificó la correspondencia temporal del video con los segmentos de la función.",
            "mobile-ingestion: captura",
        )
        text = replace_once(
            text,
            "- La prueba de captura utilizó HTTPS mediante el túnel público de Cloudflare. No se confirmó si el teléfono utilizó específicamente datos móviles.\n- No se probaron códigos QR físicos.\n- La normalización, sincronización con el audio de consola y composición audiovisual pertenecen a etapas posteriores.",
            "- El acceso mediante datos móviles se realizó con un Cloudflare Quick Tunnel temporal; no representa un hosting ni un despliegue permanente.\n- No se probaron códigos QR físicos.\n- La normalización técnica está parcialmente implementada: el adaptador FFmpeg está implementado y probado; también están implementadas la validación de conformidad y la persistencia de trabajos. La ejecución automática mediante workers, la persistencia independiente de perfiles y versiones, la sincronización con el audio de consola y la composición audiovisual quedan pendientes.\n- La sincronización con el audio de consola y la composición audiovisual pertenecen a la segunda etapa.",
            "mobile-ingestion: limitaciones",
        )

    elif path == "docs/operations/local-testing.md":
        text = replace_once(
            text,
            "La URL temporal cambia cuando se inicia un nuevo túnel. No reutilizar una URL de una ejecución anterior.",
            "La URL temporal cambia cuando se inicia un nuevo túnel. No reutilizar una URL de una ejecución anterior.\n\nEl acceso desde un teléfono conectado a la misma red Wi-Fi puede realizarse mediante la dirección IP local del servidor, sin necesidad de Cloudflare Tunnel. Para las pruebas desde datos móviles o desde otra red se utilizó Quick Tunnel. Este mecanismo es temporal y no equivale a un hosting o despliegue permanente.",
            "local-testing: acceso",
        )
        text = replace_once(
            text,
            "En la prueba de captura móvil del 29/12/2026 se verificaron:",
            "En las pruebas móviles se verificaron el acceso desde la red Wi-Fi local y el acceso mediante datos móviles a través de un Cloudflare Quick Tunnel temporal. En la prueba integral del 29/12/2026 se verificaron:",
            "local-testing: observaciones",
        )
        text = replace_once(
            text,
            "- Captura directa desde la cámara del teléfono.\n- Recepción y persistencia del archivo.",
            "- Captura directa desde la cámara del teléfono.\n- Uso adicional de un video previamente grabado como recurso de prueba de ingesta.\n- Recepción y persistencia de los archivos.",
            "local-testing: recursos de prueba",
        )

    return text


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Actualización documental incremental y validada."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Escribe los cambios después de validar todos los archivos.",
    )
    args = parser.parse_args()

    originals: dict[str, bytes] = {}
    prepared: dict[str, bytes] = {}
    diffs: dict[str, str] = {}

    try:
        # Primera fase: inspección y validación de todos los archivos.
        for relative, expected in EXPECTED.items():
            path = ROOT / relative
            raw, original_text, bom = inspect_bytes(path, expected)
            originals[relative] = raw

            updated_text = apply_edits(relative, original_text)

            # El texto interno debe contener exclusivamente LF.
            if "\r" in updated_text:
                raise ValueError(
                    f"{relative}: apareció un CR aislado en el texto preparado."
                )

            eol = expected["eol"].decode("ascii")
            serialized_text = updated_text.replace("\n", eol)

            payload = serialized_text.encode("utf-8")
            updated_raw = (b"\xef\xbb\xbf" if bom else b"") + payload

            # Verificar codificación y uniformidad de finales de línea.
            check_payload = updated_raw[3:] if bom else updated_raw
            check_payload.decode("utf-8", errors="strict")

            if expected["eol"] == b"\n":
                if b"\r" in check_payload:
                    raise ValueError(
                        f"{relative}: apareció un CR inesperado."
                    )
            else:
                without_crlf = check_payload.replace(b"\r\n", b"")
                if b"\r" in without_crlf or b"\n" in without_crlf:
                    raise ValueError(
                        f"{relative}: EOL mixtos después del cambio."
                    )

            prepared[relative] = updated_raw

            before = original_text.splitlines(keepends=True)
            after = updated_text.splitlines(keepends=True)
            diff = "".join(
                difflib.unified_diff(
                    before,
                    after,
                    fromfile=relative,
                    tofile=relative + " (propuesto)",
                )
            )
            diffs[relative] = diff

        # No se escribe nada hasta completar todas las validaciones.
    except Exception as exc:
        print(f"ABORTADO: {exc}", file=sys.stderr)
        return 1

    changed = [name for name in prepared if prepared[name] != originals[name]]

    if not changed:
        print("No hay cambios.")
        return 0

    print("Archivos validados:")
    for name in EXPECTED:
        print(f"  OK  {name}")

    print("\nDiff propuesto:")
    for name in changed:
        print(diffs[name])

    if not args.apply:
        print(
            "\nModo --check: no se modificó ningún archivo.\n"
            "Revisá el diff. Para aplicar, ejecutá nuevamente con --apply."
        )
        return 0

    # Segunda fase: escritura. Si algo falla, se restauran los bytes originales.
    written: list[str] = []
    try:
        for name in changed:
            path = ROOT / name
            written.append(name)
            path.write_bytes(prepared[name])

        # Verificación posterior de cada archivo escrito.
        for name in changed:
            path = ROOT / name
            actual = path.read_bytes()
            if actual != prepared[name]:
                raise IOError(f"{name}: los bytes escritos no coinciden.")

            expected = EXPECTED[name]
            bom = actual.startswith(b"\xef\xbb\xbf")
            if bom != expected["bom"]:
                raise IOError(f"{name}: cambió el BOM.")

            payload = actual[3:] if bom else actual
            payload.decode("utf-8", errors="strict")

            if expected["eol"] == b"\n":
                if b"\r" in payload:
                    raise IOError(f"{name}: aparecieron finales CR.")
            else:
                without_crlf = payload.replace(b"\r\n", b"")
                if b"\r" in without_crlf or b"\n" in without_crlf:
                    raise IOError(f"{name}: aparecieron EOL mixtos.")

            print(
                f"VERIFICADO {name}: "
                f"SHA-256 {sha256(actual)}"
            )

    except Exception as exc:
        print(
            f"ERROR durante la escritura: {exc}\n"
            "Se intentará restaurar el contenido original.",
            file=sys.stderr,
        )
        for name in reversed(written):
            try:
                (ROOT / name).write_bytes(originals[name])
                if (ROOT / name).read_bytes() != originals[name]:
                    raise IOError("la restauración no coincide")
                print(f"RESTAURADO {name}")
            except Exception as restore_exc:
                print(
                    f"ERROR CRÍTICO al restaurar {name}: {restore_exc}",
                    file=sys.stderr,
                )
        return 1

    print("\nAplicación y verificación de bytes completadas.")
    print("Revisá ahora el diff de Git antes de dar por terminada la edición.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
