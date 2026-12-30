from dataclasses import dataclass, field
from django.db import transaction
from flightlog.models import BatteryChemistry, Drone, Flight, FlightSession

from .parser import (
    FlightLogParseError,
    ParsedFlightLog,
    parse_flight_logs,
)
from .preview import (
    DuplicateFlight,
    find_duplicate_flights,
)
from .session_builder import (
    FlightSessionPreview,
    build_flight_sessions,
)

@dataclass(frozen=True)
class ImportError:
    filename: str
    message: str


@dataclass(frozen=True)
class ImportPreview:
    flights: tuple[ParsedFlightLog, ...] = field(default_factory=tuple)
    sessions: tuple[FlightSessionPreview, ...] = field(default_factory=tuple)
    duplicates: tuple[DuplicateFlight, ...] = field(default_factory=tuple)
    errors: tuple[ImportError, ...] = field(default_factory=tuple)
    filtered_flight_count: int = 0

    @property
    def is_valid(self) -> bool:
        return not self.errors

    @property
    def flight_count(self) -> int:
        return len(self.flights)

    @property
    def importable_flight_count(self) -> int:
        return sum(
            len(session.flights)
            for session in self.sessions
        )

    @property
    def session_count(self) -> int:
        return len(self.sessions)


def build_import_preview(
    *,
    uploaded_files,
    cell_count: int,
    chemistry: BatteryChemistry,
    minimum_flight_seconds: int = 0,
) -> ImportPreview:
    flights = []
    errors = []

    for uploaded_file in uploaded_files:
        try:
            flights.extend(
                parse_flight_logs(uploaded_file)
            )
        except FlightLogParseError as error:
            errors.append(
                ImportError(
                    filename=uploaded_file.name,
                    message=str(error),
                )
            )

    filtered_flights = [
        flight
        for flight in flights
        if flight.flight_time.total_seconds() >= minimum_flight_seconds
    ]
    filtered_flight_count = len(flights) - len(filtered_flights)
    duplicates = find_duplicate_flights(filtered_flights)

    duplicate_identities = {
        (
            duplicate.filename,
            duplicate.start_datetime,
            duplicate.end_datetime,
        )
        for duplicate in duplicates
    }
    importable_flights = [
        flight
        for flight in filtered_flights
        if (
            flight.filename,
            flight.start_datetime,
            flight.end_datetime,
        ) not in duplicate_identities
    ]

    sessions = []

    if not errors and importable_flights:
        sessions = build_flight_sessions(
            importable_flights,
            cell_count=cell_count,
            chemistry=chemistry,
        )

    return ImportPreview(
        flights=tuple(filtered_flights),
        sessions=tuple(sessions),
        duplicates=tuple(duplicates),
        errors=tuple(errors),
        filtered_flight_count=filtered_flight_count,
    )

@transaction.atomic
def save_import_preview(preview: ImportPreview) -> tuple[FlightSession, ...]:
    if not preview.is_valid:
        raise ValueError("Invalid import preview cannot be saved.")

    created_sessions = []

    for session_preview in preview.sessions:
        session = FlightSession.objects.create(
            drone=Drone.from_log(session_preview.model),
            aircraft_name=session_preview.model,
            cell_count=session_preview.cell_count,
            chemistry=session_preview.chemistry.slug,
            voltage_threshold=session_preview.voltage_threshold,
        )

        Flight.objects.bulk_create(
            [
                Flight(
                    session=session,
                    start_datetime=flight.start_datetime,
                    end_datetime=flight.end_datetime,
                    flight_time=flight.flight_time,
                    start_voltage=flight.start_voltage,
                    end_voltage=flight.end_voltage,
                    filename=flight.filename,
                    max_altitude_m=flight.max_altitude_m,
                    max_distance_m=flight.max_distance_m,
                    distance_flown_m=flight.distance_flown_m,
                    max_speed_kmh=flight.max_speed_kmh,
                    average_speed_kmh=flight.average_speed_kmh,
                    max_satellites=flight.max_satellites,
                )
                for flight in session_preview.flights
            ]
        )

        created_sessions.append(session)

    return tuple(created_sessions)
