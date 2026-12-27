"""Flask application for spectator participation."""

import hmac
import secrets
from uuid import UUID

from flask import (
    Flask,
    abort,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from event_media_platform.application.participation_service import (
    ParticipationConflict,
    ParticipationService,
)
from event_media_platform.application.ports import (
    FunctionReader,
    ParticipationRepository,
)


def create_app(
    *,
    functions: FunctionReader,
    participations: ParticipationRepository,
    active_function_id: UUID,
    secret_key: str,
    secure_cookie: bool = False,
) -> Flask:
    """Create the web application with explicitly supplied dependencies.

    The active function is server configuration. QR URLs identify physical
    tables only, allowing the same QR code to be reused across functions.
    """

    if not isinstance(active_function_id, UUID):
        raise TypeError("active_function_id must be UUID")

    if not isinstance(secret_key, str) or not secret_key:
        raise ValueError("secret_key must be a non-empty string")

    participation_service = ParticipationService(
        functions,
        participations,
    )

    app = Flask(__name__, template_folder="templates")
    app.config.update(
        SECRET_KEY=secret_key,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookie,
    )

    @app.before_request
    def ensure_browser_session() -> None:
        """Assign stable browser and CSRF references to the signed session."""

        if "browser_reference" not in session:
            session["browser_reference"] = str(UUID(int=secrets.randbits(128)))

        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)

    def validate_csrf() -> None:
        """Reject POST requests without the session's CSRF token."""

        submitted_token = request.form.get("csrf_token", "")
        expected_token = session.get("csrf_token", "")

        if (
            not submitted_token
            or not expected_token
            or not hmac.compare_digest(submitted_token, expected_token)
        ):
            abort(400, description="Invalid CSRF token")

    def get_browser_reference() -> str:
        """Return the browser reference established for this session."""

        return session["browser_reference"]

    def validate_table(table_reference: str) -> None:
        """Ensure the requested table is enabled for the active function."""

        enabled_tables = functions.list_enabled_tables(active_function_id)

        if table_reference not in enabled_tables:
            abort(404)

    @app.get("/mesa/<table_reference>")
    def show_table(table_reference: str):
        """Display the participation page for a physical table."""

        validate_table(table_reference)

        current = participations.find_current(
            get_browser_reference(),
            active_function_id,
            table_reference,
        )

        return render_template(
            "mesa.html",
            table_reference=table_reference,
            current=current,
            csrf_token=session["csrf_token"],
        )

    @app.post("/mesa/<table_reference>/participar")
    def create_participation(table_reference: str):
        """Create a participation or present an existing one for confirmation."""

        validate_csrf()
        validate_table(table_reference)

        result = participation_service.create(
            active_function_id,
            get_browser_reference(),
            table_reference,
        )

        if isinstance(result, ParticipationConflict):
            return render_template(
                "conflict.html",
                participation=result.participation,
                table_reference=table_reference,
                csrf_token=session["csrf_token"],
            ), 409

        return render_template(
            "result.html",
            participation=result,
            message="Participación creada.",
        )

    @app.post("/participaciones/<participation_id>/reemplazar")
    def replace_participation(participation_id: str):
        """Replace a current participation after an explicit user action."""

        validate_csrf()

        try:
            parsed_id = UUID(participation_id)
        except (ValueError, TypeError):
            abort(404)

        previous = participations.get(parsed_id)

        # A browser may replace only its own participation in the active
        # function. This check belongs at the web boundary, not in the service.
        if (
            previous is None
            or previous.browser_reference != get_browser_reference()
            or previous.function_id != active_function_id
        ):
            abort(404)

        result = participation_service.replace(parsed_id)

        if isinstance(result, ParticipationConflict):
            return render_template(
                "conflict.html",
                participation=result.participation,
                table_reference=previous.table_reference,
                csrf_token=session["csrf_token"],
            ), 409

        return render_template(
            "result.html",
            participation=result,
            message="Participación reemplazada.",
        )

    return app