import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


SCHEMA_DIR = Path(__file__).resolve().parent.parent / "contracts" / "json-schema"

UUID1 = "11111111-1111-4111-8111-111111111111"
UUID2 = "22222222-2222-4222-8222-222222222222"

EXAMPLES = {
    "show-script.schema.json": {
        "id": UUID1,
        "name": "El Querandí",
        "version": "1.0",
        "created_at": "2026-12-25T18:00:00Z"
    },
    "show-script-segment.schema.json": {
        "id": UUID1,
        "show_script_id": UUID2,
        "name": "Canción inicial",
        "segment_type": "SONG",
        "sequence_order": 1,
        "estimated_duration_seconds": 180
    },
    "function.schema.json": {
        "id": UUID1,
        "show_script_id": UUID2,
        "scheduled_at": "2026-12-25T20:00:00Z",
        "started_at": "2026-12-25T20:05:00Z",
        "ended_at": None,
        "created_at": "2026-12-25T18:00:00Z"
    },
    "function-segment.schema.json": {
        "id": UUID1,
        "function_id": UUID2,
        "show_script_segment_id": UUID1,
        "is_completed": True,
        "completed_at": "2026-12-25T20:10:00Z"
    },
    "participation.schema.json": {
        "id": UUID1,
        "function_id": UUID2,
        "table_reference": "MESA-01",
        "created_at": "2026-12-25T20:00:00Z"
    },
    "authorization.schema.json": {
        "id": UUID1,
        "participation_id": UUID2,
        "purpose": "INDIVIDUAL_DELIVERY",
        "granted": True,
        "recorded_at": "2026-12-25T20:01:00Z"
    },
    "media-asset.schema.json": {
        "id": UUID1,
        "provenance": "SPECTATOR_UPLOAD",
        "created_at": "2026-12-25T20:00:00Z",
        "derived_from": []
    },
    "production.schema.json": {
        "id": UUID1,
        "function_id": UUID2,
        "created_at": "2026-12-25T21:00:00Z"
    }
}


def main():
    format_checker = FormatChecker()

    for filename, example in EXAMPLES.items():
        schema_path = SCHEMA_DIR / filename
        schema = json.loads(schema_path.read_text(encoding="utf-8"))

        Draft202012Validator.check_schema(schema)

        validator = Draft202012Validator(
            schema,
            format_checker=format_checker
        )

        errors = list(validator.iter_errors(example))

        if errors:
            raise AssertionError(
                f"{filename}: instancia válida rechazada: "
                + "; ".join(error.message for error in errors)
            )

        print(f"OK: {filename}")

    function_segment_schema = json.loads(
        (SCHEMA_DIR / "function-segment.schema.json").read_text(
            encoding="utf-8"
        )
    )

    validator = Draft202012Validator(
        function_segment_schema,
        format_checker=format_checker
    )

    valid_incomplete = {
        "id": UUID1,
        "function_id": UUID2,
        "show_script_segment_id": UUID1,
        "is_completed": False,
        "completed_at": None
    }

    invalid_completed = {
        "id": UUID1,
        "function_id": UUID2,
        "show_script_segment_id": UUID1,
        "is_completed": True
    }

    invalid_uncompleted = {
        "id": UUID1,
        "function_id": UUID2,
        "show_script_segment_id": UUID1,
        "is_completed": False,
        "completed_at": "2026-12-25T20:10:00Z"
    }

    invalid_uncompleted_missing_timestamp = {
        "id": UUID1,
        "function_id": UUID2,
        "show_script_segment_id": UUID1,
        "is_completed": False
    }

    invalid_completed_timestamp = {
        "id": UUID1,
        "function_id": UUID2,
        "show_script_segment_id": UUID1,
        "is_completed": True,
        "completed_at": "fecha-invalida"
    }

    assert validator.is_valid(valid_incomplete)
    assert not validator.is_valid(invalid_completed)
    assert not validator.is_valid(invalid_uncompleted)
    assert not validator.is_valid(invalid_uncompleted_missing_timestamp)
    assert not validator.is_valid(invalid_completed_timestamp)

    show_script_segment_schema = json.loads(
        (SCHEMA_DIR / "show-script-segment.schema.json").read_text(
            encoding="utf-8"
        )
    )

    segment_validator = Draft202012Validator(
        show_script_segment_schema,
        format_checker=format_checker
    )

    valid_segment = EXAMPLES["show-script-segment.schema.json"]

    missing_duration = {
        key: value
        for key, value in valid_segment.items()
        if key != "estimated_duration_seconds"
    }

    invalid_duration = {
        **valid_segment,
        "estimated_duration_seconds": 0
    }

    assert segment_validator.is_valid(valid_segment)
    assert not segment_validator.is_valid(missing_duration)
    assert not segment_validator.is_valid(invalid_duration)

    print("OK: FUNCTION_SEGMENT respeta las restricciones temporales.")
    print("OK: SHOW_SCRIPT_SEGMENT exige una duración positiva.")

    print("OK: FUNCTION_SEGMENT acepta y rechaza los estados esperados.")
    print("Todas las validaciones finalizaron correctamente.")


if __name__ == "__main__":
    main()
