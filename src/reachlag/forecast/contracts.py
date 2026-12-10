"""An intake window starts at the predicted arrival and ends before release."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Reservation:
    key: str
    comparison: str
    fingerprint: str
    survey: str
    lag: int
    threshold: int
    hold: int
    observations: tuple[tuple[int, int], ...]
    periods: tuple[tuple[int, int], ...]

    def document(self):
        return {
            'reservation': self.key,
            'run': self.comparison,
            'basis': self.fingerprint,
            'survey': self.survey,
            'lag': self.lag,
            'threshold': self.threshold,
            'hold_minutes': self.hold,
            'peaks': [list(row) for row in self.observations],
            'periods': [list(row) for row in self.periods],
        }
