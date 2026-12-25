"""Data-quality findings and the report object written to the database."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class FindingCode(StrEnum):
    DUPLICATE_DATE = "duplicate_date"
    NULL_OHLC = "null_ohlc"
    INVALID_OHLC = "invalid_ohlc"
    NEGATIVE_VOLUME = "negative_volume"
    CALENDAR_GAP = "calendar_gap"
    STALE_DATA = "stale_data"
    RANGE_CROSSCHECK_MISMATCH = "range_crosscheck_mismatch"
    EMPTY_WINDOW = "empty_window"


class QualityStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass(frozen=True)
class Finding:
    code: FindingCode
    severity: Severity
    count: int
    message: str
    dates: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code.value,
            "severity": self.severity.value,
            "count": self.count,
            "message": self.message,
            "dates": list(self.dates),
        }


@dataclass
class DataQualityReport:
    status: str = QualityStatus.OK.value
    rows_fetched: int = 0
    rows_stored: int = 0
    rows_dropped: int = 0
    rows_quarantined: int = 0
    duplicates_removed: int = 0
    window_start: date | None = None
    window_end: date | None = None
    findings: list[Finding] = field(default_factory=list)

    def add(
        self,
        code: FindingCode,
        severity: Severity,
        count: int,
        message: str,
        dates: tuple[str, ...] = (),
    ) -> None:
        self.findings.append(
            Finding(
                code=code,
                severity=severity,
                count=count,
                message=message,
                dates=tuple(dates[:5]),
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "rows_fetched": self.rows_fetched,
            "rows_stored": self.rows_stored,
            "rows_dropped": self.rows_dropped,
            "rows_quarantined": self.rows_quarantined,
            "duplicates_removed": self.duplicates_removed,
            "window_start": self.window_start.isoformat() if self.window_start else None,
            "window_end": self.window_end.isoformat() if self.window_end else None,
            "findings": [finding.to_dict() for finding in self.findings],
        }
