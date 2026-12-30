from dataclasses import dataclass

from django.db import transaction

from ..models import Drone, Flight, FlightSession
from .import_service import ImportPreview


class ImportSaveError(ValueError):
    """Raised when an import preview cannot be saved."""


@dataclass(frozen=True)
class SavedImportResult:
    session_ids: tuple[int, ...]
    session_count: int
    flight_count: int


@transaction.atomic
def persist_import_preview(
    preview: ImportPreview,
) -> SavedImportResult:
    if not preview.is_valid:
        raise ImportSaveError(
            "Only a valid import preview can be saved."
        )

    created_sessions = []
    created_flight_count = 0

    for session_preview in preview.sessions:
        session = FlightSession.objects.create(
            drone=Drone.from_log(session_preview.model),
            aircraft_name=session_preview.model,
            cell_count=session_preview.cell_count,
            chemistry=session_preview.chemistry,
            voltage_threshold=session_preview.voltage_threshold,
        )

        created_sessions.append(session)

        for flight_preview in session_preview.flights:
            Flight.objects.create(
                session=session,
                start_datetime=flight_preview.start_datetime,
                end_datetime=flight_preview.end_datetime,
                flight_time=flight_preview.flight_time,
                start_voltage=flight_preview.start_voltage,
                end_voltage=flight_preview.end_voltage,
                filename=flight_preview.filename,
                max_altitude_m=flight_preview.max_altitude_m,
                max_distance_m=flight_preview.max_distance_m,
                distance_flown_m=flight_preview.distance_flown_m,
                max_speed_kmh=flight_preview.max_speed_kmh,
                average_speed_kmh=flight_preview.average_speed_kmh,
                max_satellites=flight_preview.max_satellites,
            )

            created_flight_count += 1

    return SavedImportResult(
        session_ids=tuple(
            session.pk
            for session in created_sessions
        ),
        session_count=len(created_sessions),
        flight_count=created_flight_count,
    )
