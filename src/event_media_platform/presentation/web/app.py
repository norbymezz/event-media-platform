"""Flask application for spectator participation, authorization and uploads."""

import hmac
import logging
import secrets
from io import BytesIO
from uuid import UUID

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    send_file,
    url_for,
)
from werkzeug.exceptions import RequestEntityTooLarge

from event_media_platform.domain.entities import DeliveryChannel

from event_media_platform.application.authorization_service import (
    AuthorizationService,
)
from event_media_platform.application.media_ingestion_service import (
    MediaIngestionError,
)
from event_media_platform.application.media_delivery_service import (
    MediaDeliveryNotFound,
)
from event_media_platform.application.participation_service import (
    ParticipationConflict,
    ParticipationService,
)
from event_media_platform.application.ports import (
    AuthorizationRepository,
    FunctionReader,
    ParticipationRepository,
    ParticipationMediaRepository,
)
from event_media_platform.infrastructure.media.ffprobe_media_content_validator import (
    MediaContentValidationError,
)


AUTHORIZATION_PURPOSES = {
    "INDIVIDUAL_DELIVERY": "Entrega individual del video",
    "PUBLICATION": "Publicación pública del contenido",
}

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
MULTIPART_OVERHEAD_BYTES = 1024 * 1024


def _get_seekable_stream_size(source) -> int:
    """Return a binary stream's size without reading its content.

    Werkzeug's multipart parser provides a seekable temporary stream for
    uploaded files. The stream is restored to its beginning before it is
    passed to the application service.
    """
    try:
        source.seek(0, 2)
        size = source.tell()
        source.seek(0)
    except (AttributeError, OSError, ValueError) as error:
        raise ValueError("Uploaded file must be seekable") from error

    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ValueError("Uploaded file size could not be determined")

    return size


def create_app(
    *,
    functions: FunctionReader,
    participations: ParticipationRepository,
    authorizations: AuthorizationRepository,
    active_function_id: UUID,
    secret_key: str,
    secure_cookie: bool = False,
    media_ingestion_service=None,
    media_delivery_service=None,
    delivery_destination_service=None,
    participation_media: ParticipationMediaRepository | None = None,
) -> Flask:
    """Create the web application with explicitly supplied dependencies.

    The media ingestion service is optional to preserve compatibility with
    deployments and tests that only provide participation and authorization.
    Upload requests receive HTTP 503 until that service is configured.
    Individual downloads receive HTTP 503 until the delivery service is configured.
    The delivery destination service is optional until its web workflow is enabled.
    """

    if not isinstance(active_function_id, UUID):
        raise TypeError("active_function_id must be UUID")

    if not isinstance(secret_key, str) or not secret_key:
        raise ValueError("secret_key must be a non-empty string")

    participation_service = ParticipationService(
        functions,
        participations,
    )
    authorization_service = AuthorizationService(
        participations,
        authorizations,
    )

    app = Flask(__name__, template_folder="templates")
    app.extensions["delivery_destination_service"] = delivery_destination_service
    app.config.update(
        SECRET_KEY=secret_key,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookie,
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD_BYTES,
    )

    @app.before_request
    def ensure_browser_session() -> None:
        """Assign stable browser and CSRF references to the signed session."""
        if "browser_reference" not in session:
            session["browser_reference"] = str(UUID(int=secrets.randbits(128)))

        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_request_too_large(error):
        """Return a controlled response when the multipart request is too large."""
        return "La solicitud supera el tamaño máximo permitido.", 413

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

    def get_authorization_status(
        participation_id: UUID,
    ) -> dict[str, bool | None]:
        """Return the latest explicit decision for each supported purpose.

        None means that no decision has been recorded. False is an explicit
        denial and must not be confused with the absence of a decision.
        """
        return {
            purpose: authorization_service.get_decision(
                participation_id,
                purpose,
            )
            for purpose in AUTHORIZATION_PURPOSES
        }

    def render_result(
        participation,
        message: str,
        previous_participation=None,
    ):
        """Render a participation result with its independent consent states."""
        return render_template(
            "result.html",
            participation=participation,
            previous_participation=previous_participation,
            message=message,
            authorization_purposes={
                "INDIVIDUAL_DELIVERY": AUTHORIZATION_PURPOSES["INDIVIDUAL_DELIVERY"]
            },
            authorization_status=get_authorization_status(participation.id),
            csrf_token=session["csrf_token"],
        )

    @app.get("/mesa/<table_reference>")
    def show_table(table_reference: str):
        """Display the participation page for a physical table."""
        validate_table(table_reference)

        current = participations.find_current(
            get_browser_reference(),
            active_function_id,
            table_reference,
        )

        authorization_status = (
            get_authorization_status(current.id)
            if current is not None
            else {}
        )
        # The persisted association, not a flash message, determines whether
        # the participation has completed its upload stage.
        media_asset_ids = (
            participation_media.list_media_asset_ids(current.id)
            if current is not None and participation_media is not None
            else []
        )
        has_received_media = bool(media_asset_ids)
        publication_decided = authorization_status.get("PUBLICATION") is not None
        delivery_destinations = (
            delivery_destination_service.get_by_participation(current.id)
            if current is not None
            and has_received_media
            and delivery_destination_service is not None
            else []
        )
        email_destination = next(
            (
                destination
                for destination in delivery_destinations
                if destination.channel is DeliveryChannel.EMAIL
            ),
            None,
        )
        finalization_complete = (
            has_received_media
            and publication_decided
            and email_destination is not None
        )
        visible_authorization_purposes = (
            {"PUBLICATION": AUTHORIZATION_PURPOSES["PUBLICATION"]}
            if has_received_media
            else {"INDIVIDUAL_DELIVERY": AUTHORIZATION_PURPOSES["INDIVIDUAL_DELIVERY"]}
        )

        return render_template(
            "mesa.html",
            table_reference=table_reference,
            current=current,
            authorization_purposes=visible_authorization_purposes,
            authorization_status=authorization_status,
            has_received_media=has_received_media,
            publication_decided=publication_decided,
            delivery_destinations=delivery_destinations,
            finalization_complete=finalization_complete,
            csrf_token=session["csrf_token"],
            media_ingestion_enabled=media_ingestion_service is not None,
            email_destination=email_destination,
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

        return render_result(result, "Participación creada.")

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

        return render_result(
            result,
            "Participación reemplazada.",
            previous_participation=previous,
        )

    @app.post(
        "/participaciones/<participation_id>/autorizaciones/<purpose>"
    )
    def record_authorization(participation_id: str, purpose: str):
        """Record an explicit grant or denial for one supported purpose."""
        validate_csrf()

        if purpose not in AUTHORIZATION_PURPOSES:
            abort(404)

        try:
            parsed_id = UUID(participation_id)
        except (ValueError, TypeError):
            abort(404)

        participation = participations.get(parsed_id)

        # Consent can only be recorded by the owning browser, for a current
        # participation belonging to the function served by this application.
        if (
            participation is None
            or not participation.is_current
            or participation.browser_reference != get_browser_reference()
            or participation.function_id != active_function_id
        ):
            abort(404)

        decision = request.form.get("decision")

        if decision not in {"grant", "deny"}:
            abort(400, description="Invalid authorization decision")

        # Public publication consent is meaningful only after an
        # original asset has been successfully associated with this entry.
        if purpose == "PUBLICATION":
            if participation_media is None:
                abort(503, description="Participation media repository is not configured")
            if not participation_media.list_media_asset_ids(parsed_id):
                abort(409, description="A video must be received before publication consent")

        try:
            authorization_service.record(
                participation_id=parsed_id,
                purpose=purpose,
                granted=(decision == "grant"),
            )
        except PermissionError:
            # The participation may have been replaced between the ownership
            # check and the service operation.
            abort(409)

        return redirect(
            url_for(
                "show_table",
                table_reference=participation.table_reference,
            )
        )

    @app.get("/participaciones/<participation_id>/media/<media_asset_id>")
    def download_participation_media(
        participation_id: str,
        media_asset_id: str,
    ):
        """Deliver an individual original after checking session ownership."""
        if media_delivery_service is None:
            abort(503)

        try:
            parsed_participation_id = UUID(participation_id)
            parsed_media_asset_id = UUID(media_asset_id)
        except ValueError:
            abort(404)

        participation = participations.get(parsed_participation_id)

        if (
            participation is None
            or participation.browser_reference != session.get("browser_reference")
            or participation.function_id != active_function_id
        ):
            abort(404)

        if not participation.is_current:
            abort(409)

        try:
            content = media_delivery_service.retrieve(
                parsed_participation_id,
                parsed_media_asset_id,
            )
        except MediaDeliveryNotFound:
            abort(404)
        except PermissionError:
            abort(403)
        except Exception:
            app.logger.exception("Individual media delivery failed")
            abort(500)

        return send_file(
            BytesIO(content),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=str(parsed_media_asset_id),
            max_age=0,
        )

    @app.post("/participaciones/<participation_id>/media")
    def upload_participation_media(participation_id: str):
        """Receive a video and delegate its validation and storage to the service.

        The browser ownership and consent checks are repeated here even though
        the application service independently enforces current participation
        and individual-delivery authorization.
        """
        validate_csrf()

        if media_ingestion_service is None or participation_media is None:
            abort(503, description="Media ingestion and participation media repositories are required")

        try:
            parsed_id = UUID(participation_id)
        except (ValueError, TypeError):
            abort(404)

        participation = participations.get(parsed_id)

        if (
            participation is None
            or participation.browser_reference != get_browser_reference()
            or participation.function_id != active_function_id
        ):
            abort(404)

        if not participation.is_current:
            abort(409, description="Participation is no longer current")

        if not authorization_service.is_granted(
            parsed_id,
            "INDIVIDUAL_DELIVERY",
        ):
            abort(403, description="Individual delivery is not authorized")

        # A replacement is a new participation; each participation accepts
        # at most one original media asset and keeps its own history.
        if participation_media.list_media_asset_ids(parsed_id):
            abort(409, description="This participation already has a received video")

        uploaded_file = request.files.get("file")

        if uploaded_file is None or not uploaded_file.filename:
            abort(400, description="Missing video file")

        try:
            uploaded_size = _get_seekable_stream_size(uploaded_file.stream)
        except ValueError:
            abort(400, description="Uploaded file must be seekable")

        if uploaded_size == 0:
            abort(400, description="Uploaded file is empty")

        if uploaded_size > MAX_UPLOAD_BYTES:
            abort(413, description="Video exceeds the 2 GiB limit")

        try:
            media_ingestion_service.ingest_stream(
                parsed_id,
                uploaded_file.stream,
            )
        except MediaContentValidationError:
            abort(400, description="The uploaded file is not a valid video")
        except PermissionError:
            # Distinguish a concurrent replacement from a missing consent.
            latest_participation = participations.get(parsed_id)
            if latest_participation is None or not latest_participation.is_current:
                abort(409, description="Participation is no longer current")
            abort(403, description="Individual delivery is not authorized")
        except ValueError:
            abort(400, description="The uploaded video could not be accepted")
        except MediaIngestionError:
            app.logger.exception(
                "Media ingestion failed for participation %s",
                parsed_id,
            )
            abort(500, description="The video could not be stored")
        except Exception:
            app.logger.exception(
                "Unexpected upload failure for participation %s",
                parsed_id,
            )
            abort(500, description="The video could not be stored")

        flash("El video se recibió y quedó registrado.", "success")
        return redirect(
            url_for(
                "show_table",
                table_reference=participation.table_reference,
            )
        )

    @app.post("/participaciones/<participation_id>/finalizar")
    def finalize_participation(participation_id: str):
        """Register the individual delivery destination after publication consent."""
        validate_csrf()

        if delivery_destination_service is None or participation_media is None:
            abort(503)

        try:
            parsed_id = UUID(participation_id)
        except (ValueError, TypeError):
            abort(404)

        participation = participations.get(parsed_id)

        if (
            participation is None
            or participation.browser_reference != get_browser_reference()
            or participation.function_id != active_function_id
        ):
            abort(404)

        if not participation.is_current:
            abort(409, description="Participation is no longer current")

        if not participation_media.list_media_asset_ids(parsed_id):
            abort(409, description="A video must be received first")

        if get_authorization_status(parsed_id).get("PUBLICATION") is None:
            abort(409, description="Publication decision is required")

        email = request.form.get("email", "").strip()
        if not email:
            abort(400, description="An email address is required")

        try:
            destinations = delivery_destination_service.get_by_participation(
                parsed_id
            )
            existing_email = next(
                (
                    destination
                    for destination in destinations
                    if destination.channel is DeliveryChannel.EMAIL
                ),
                None,
            )

            if existing_email is None:
                delivery_destination_service.create(
                    parsed_id,
                    DeliveryChannel.EMAIL,
                    email,
                )
            else:
                updated = delivery_destination_service.update(
                    parsed_id,
                    existing_email.id,
                    DeliveryChannel.EMAIL,
                    email,
                )
                if updated is None:
                    abort(409, description="The delivery destination could not be updated")
        except PermissionError:
            abort(409, description="Participation is no longer current")
        except ValueError:
            abort(400, description="Invalid delivery destination")

        flash("El destino de entrega qued\u00f3 registrado.", "success")
        return redirect(
            url_for(
                "show_table",
                table_reference=participation.table_reference,
            )
        )


    return app
