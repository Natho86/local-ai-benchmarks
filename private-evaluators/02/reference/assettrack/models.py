from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import ip_address


@dataclass(frozen=True)
class Observation:
    ip: str
    hostname: str
    observed_at: str

    @classmethod
    def from_row(cls, row: dict) -> "Observation":
        timestamp = datetime.fromisoformat(row["observed_at"])
        if timestamp.utcoffset() is None or not isinstance(row["hostname"], str):
            raise ValueError("Expected an offset timestamp and a hostname")
        return cls(
            str(ip_address(row["ip"])),
            row["hostname"],
            timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        )
