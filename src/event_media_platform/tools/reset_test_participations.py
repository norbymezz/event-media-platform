"""Reset manual de participaciones de prueba de una función.

Esta herramienta es exclusivamente operativa y debe ejecutarse desde
PowerShell por personal autorizado durante las pruebas.

No expone endpoints ni modifica el esquema de la base de datos.

Protecciones:
- Requiere EVENT_MEDIA_ALLOW_TEST_RESET=1.
- Requiere EVENT_MEDIA_FUNCTION_ID con un UUID válido.
- Exige confirmación literal del UUID antes de ejecutar.
- No crea ni inicializa bases de datos.
- Recalcula el alcance dentro de una transacción BEGIN IMMEDIATE.
- Aborta si encuentra activos compartidos o dependencias externas.
- No elimina archivos físicos antes del commit.

Se eliminan las participaciones de la función indicada, incluidas las
sustituidas, sus autorizaciones y sus datos dependientes. También se
eliminan los activos vinculados exclusivamente a esas participaciones
y sus dependencias derivadas.

Se conservan la función, sus mesas, la configuración, los activos
compartidos y todos los datos de otras funciones.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from event_media_platform.infrastructure.persistence.sqlite_database import (
    SQLiteDatabase,
)
from event_media_platform.infrastructure.storage.local_file_media_storage import (
    LocalFileMediaStorage,
)


_REQUIRED_TABLES = {
    "functions",
    "function_tables",
    "participations",
    "delivery_destinations",
    "authorizations",
    "media_ingestion_reservations",
    "media_assets",
    "media_asset_derivations",
    "participation_media_assets",
    "media_normalization_jobs",
}


class ResetSafetyError(RuntimeError):
    """La operación no puede realizarse de forma segura."""


@dataclass(frozen=True, slots=True)
class ResetPlan:
    participation_ids: tuple[str, ...]
    asset_ids: tuple[str, ...]
    job_ids: tuple[str, ...]
    storage_keys: tuple[str, ...]

    @property
    def participation_count(self) -> int:
        return len(self.participation_ids)

    @property
    def asset_count(self) -> int:
        return len(self.asset_ids)

    @property
    def job_count(self) -> int:
        return len(self.job_ids)

    @property
    def file_count(self) -> int:
        return len(self.storage_keys)


def _placeholders(values: set[str]) -> str:
    return ", ".join("?" for _ in values)


def _require_database_schema(connection: sqlite3.Connection) -> None:
    rows = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        """
    ).fetchall()

    existing = {row["name"] for row in rows}
    missing = _REQUIRED_TABLES - existing

    if missing:
        names = ", ".join(sorted(missing))
        raise ResetSafetyError(
            f"La base de datos no contiene las tablas esperadas: {names}"
        )


def _build_plan(
    connection: sqlite3.Connection,
    function_id: str,
) -> ResetPlan:
    """Calcula el conjunto completo que se eliminaría.

    La búsqueda incluye las participaciones sustituidas y recorre las
    dependencias de activos derivados. No se permite cruzar hacia
    participaciones externas ni eliminar trabajos ajenos.
    """

    participation_rows = connection.execute(
        """
        SELECT id
        FROM participations
        WHERE function_id = ?
        """,
        (function_id,),
    ).fetchall()

    participation_ids = {
        row["id"] for row in participation_rows
    }

    if not participation_ids:
        return ResetPlan((), (), (), ())

    asset_rows = connection.execute(
        f"""
        SELECT DISTINCT media_asset_id
        FROM participation_media_assets
        WHERE participation_id IN (
            {_placeholders(participation_ids)}
        )
        """,
        tuple(participation_ids),
    ).fetchall()

    asset_ids = {
        row["media_asset_id"] for row in asset_rows
    }

    job_ids: set[str] = set()

    # Cierre transitivo: activos derivados y resultados de trabajos
    # de normalización cuyo original pertenece al conjunto objetivo.
    while True:
        previous_assets = set(asset_ids)

        if asset_ids:
            placeholders = _placeholders(asset_ids)
            parameters = tuple(asset_ids)

            derived_rows = connection.execute(
                f"""
                SELECT media_asset_id
                FROM media_asset_derivations
                WHERE source_media_asset_id IN ({placeholders})
                """,
                parameters,
            ).fetchall()

            asset_ids.update(
                row["media_asset_id"] for row in derived_rows
            )

            job_rows = connection.execute(
                f"""
                SELECT id, original_media_asset_id,
                       derived_media_asset_id, status
                FROM media_normalization_jobs
                WHERE original_media_asset_id IN ({placeholders})
                """,
                parameters,
            ).fetchall()

            for row in job_rows:
                if row["status"] == "PROCESSING":
                    raise ResetSafetyError(
                        "Hay un trabajo de normalización en estado "
                        "PROCESSING. Detenga el trabajador y vuelva "
                        "a ejecutar el comando."
                    )

                job_ids.add(row["id"])
                asset_ids.add(row["derived_media_asset_id"])

        if asset_ids == previous_assets:
            break

    if asset_ids:
        placeholders = _placeholders(asset_ids)

        # Ningún activo del conjunto puede estar asociado a una
        # participación que se conservará.
        external_rows = connection.execute(
            f"""
            SELECT DISTINCT participation_id, media_asset_id
            FROM participation_media_assets
            WHERE media_asset_id IN ({placeholders})
            """,
            tuple(asset_ids),
        ).fetchall()

        external_links = [
            row
            for row in external_rows
            if row["participation_id"] not in participation_ids
        ]

        if external_links:
            raise ResetSafetyError(
                "Se encontraron activos compartidos con participaciones "
                "ajenas a la función. No se modificó la base de datos."
            )

        # Si un trabajo produce un activo incluido, pero su original
        # queda fuera del conjunto, no se elimina ese trabajo externo.
        cross_jobs = connection.execute(
            f"""
            SELECT id
            FROM media_normalization_jobs
            WHERE derived_media_asset_id IN ({placeholders})
            """,
            tuple(asset_ids),
        ).fetchall()

        for row in cross_jobs:
            job_id = row["id"]

            if job_id not in job_ids:
                raise ResetSafetyError(
                    "Un activo objetivo es resultado de un trabajo "
                    "de normalización externo. No se modificó la "
                    "base de datos."
                )

        actual_asset_rows = connection.execute(
            f"""
            SELECT id, storage_key
            FROM media_assets
            WHERE id IN ({placeholders})
            """,
            tuple(asset_ids),
        ).fetchall()

    else:
        actual_asset_rows = []

    storage_keys: set[str] = set()

    for row in actual_asset_rows:
        storage_key = row["storage_key"]

        if storage_key is None:
            continue

        try:
            parsed_key = UUID(storage_key)
        except (ValueError, TypeError, AttributeError):
            raise ResetSafetyError(
                "Se encontró un storage_key que no es un UUID válido. "
                "No se modificó la base de datos."
            ) from None

        if str(parsed_key) != storage_key:
            raise ResetSafetyError(
                "Se encontró un storage_key que no tiene formato "
                "UUID canónico. No se modificó la base de datos."
            )

        storage_keys.add(storage_key)

    return ResetPlan(
        participation_ids=tuple(sorted(participation_ids)),
        asset_ids=tuple(sorted(asset_ids)),
        job_ids=tuple(sorted(job_ids)),
        storage_keys=tuple(sorted(storage_keys)),
    )


def build_reset_plan(
    database: SQLiteDatabase,
    function_id: UUID,
) -> ResetPlan:
    """Genera una vista previa sin modificar datos."""

    with closing(database.connect()) as connection:
        _require_database_schema(connection)

        function = connection.execute(
            "SELECT id FROM functions WHERE id = ?",
            (str(function_id),),
        ).fetchone()

        if function is None:
            raise ResetSafetyError(
                "La función indicada no existe en la base de datos."
            )

        return _build_plan(connection, str(function_id))


def execute_reset(
    database: SQLiteDatabase,
    storage: LocalFileMediaStorage,
    function_id: UUID,
) -> tuple[ResetPlan, tuple[str, ...]]:
    """Ejecuta el reset y elimina archivos únicamente después del commit.

    El alcance se vuelve a calcular bajo BEGIN IMMEDIATE para evitar
    que cambios concurrentes invaliden la vista previa.

    Si falla la transacción, SQLite revierte todos los cambios.
    Si falla la eliminación física posterior, se devuelve la lista
    de claves pendientes para informar al operador.
    """

    connection = database.connect()
    plan: ResetPlan | None = None

    try:
        connection.execute("BEGIN IMMEDIATE")
        _require_database_schema(connection)

        function = connection.execute(
            "SELECT id FROM functions WHERE id = ?",
            (str(function_id),),
        ).fetchone()

        if function is None:
            raise ResetSafetyError(
                "La función indicada ya no existe."
            )

        plan = _build_plan(connection, str(function_id))

        if plan.job_ids:
            connection.executemany(
                """
                DELETE FROM media_normalization_jobs
                WHERE id = ?
                """,
                [(job_id,) for job_id in plan.job_ids],
            )

        if plan.participation_ids:
            connection.execute(
                """
                DELETE FROM authorizations
                WHERE participation_id IN (
                    SELECT id
                    FROM participations
                    WHERE function_id = ?
                )
                """,
                (str(function_id),),
            )

            connection.execute(
                """
                DELETE FROM participations
                WHERE function_id = ?
                """,
                (str(function_id),),
            )

        if plan.asset_ids:
            connection.executemany(
                """
                DELETE FROM media_assets
                WHERE id = ?
                """,
                [(asset_id,) for asset_id in plan.asset_ids],
            )

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise ResetSafetyError(
                "La verificación de integridad referencial falló. "
                "La transacción será revertida."
            )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    assert plan is not None

    pending_files: list[str] = []

    for storage_key in plan.storage_keys:
        try:
            storage.delete_by_key(storage_key)
        except OSError:
            pending_files.append(storage_key)

    return plan, tuple(pending_files)


def _load_configuration() -> tuple[UUID, Path, Path]:
    if os.environ.get("EVENT_MEDIA_ALLOW_TEST_RESET") != "1":
        raise ResetSafetyError(
            "Operación bloqueada. Para habilitarla explícitamente, "
            "establezca EVENT_MEDIA_ALLOW_TEST_RESET=1."
        )

    function_value = os.environ.get("EVENT_MEDIA_FUNCTION_ID", "").strip()

    try:
        function_id = UUID(function_value)
    except ValueError:
        raise ResetSafetyError(
            "EVENT_MEDIA_FUNCTION_ID debe contener un UUID válido."
        ) from None

    database_path = Path(
        os.environ.get(
            "EVENT_MEDIA_DATABASE_PATH",
            "instance/event-media.sqlite3",
        )
    ).expanduser().resolve()

    storage_value = os.environ.get(
        "EVENT_MEDIA_STORAGE_PATH",
        "instance/media",
    ).strip()

    if not storage_value:
        raise ResetSafetyError(
            "EVENT_MEDIA_STORAGE_PATH no puede estar vacío."
        )

    storage_path = Path(storage_value).expanduser().resolve()

    if not database_path.is_file():
        raise ResetSafetyError(
            f"No existe la base de datos configurada: {database_path}"
        )

    return function_id, database_path, storage_path


def _print_plan(plan: ResetPlan) -> None:
    print()
    print("Vista previa del reset")
    print("----------------------")
    print(f"Participaciones: {plan.participation_count}")
    print(f"Activos:         {plan.asset_count}")
    print(f"Trabajos:        {plan.job_count}")
    print(f"Archivos:        {plan.file_count}")
    print()
    print("La función, sus mesas y los datos de otras funciones")
    print("se conservarán.")
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Elimina participaciones y archivos de prueba de una "
            "función configurada."
        ),
        epilog=(
            "Requiere EVENT_MEDIA_ALLOW_TEST_RESET=1 y "
            "EVENT_MEDIA_FUNCTION_ID. No usar contra datos reales. "
            "La confirmación interactiva exige escribir RESET seguido "
            "del UUID completo de la función."
        ),
    )
    parser.parse_args(argv)

    try:
        function_id, database_path, storage_path = (
            _load_configuration()
        )

        database = SQLiteDatabase(database_path)
        storage = LocalFileMediaStorage(storage_path)

        preview = build_reset_plan(database, function_id)
        _print_plan(preview)

        expected_confirmation = f"RESET {function_id}"
        print(f"Para confirmar, escriba exactamente: {expected_confirmation}")

        confirmation = input("> ").strip()

        if confirmation != expected_confirmation:
            print("Confirmación incorrecta. No se realizaron cambios.")
            return 1

        result, pending_files = execute_reset(
            database,
            storage,
            function_id,
        )

        print()
        print("Reset completado.")
        print(f"Participaciones eliminadas: {result.participation_count}")
        print(f"Activos eliminados:         {result.asset_count}")
        print(f"Trabajos eliminados:        {result.job_count}")

        if pending_files:
            print()
            print("Archivos físicos pendientes de eliminación:")

            for storage_key in pending_files:
                print(f"- {storage_key}")

            return 2

        print(f"Archivos eliminados:        {result.file_count}")
        return 0

    except (ResetSafetyError, sqlite3.Error, OSError, ValueError) as error:
        print(f"Reset abortado: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
