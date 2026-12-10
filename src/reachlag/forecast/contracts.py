"""An intake window starts at the predicted arrival and ends before release."""
from dataclasses import dataclass


UNIQUE = 'unique'
COVER = 'cover'
CONDITIONAL = 'conditional'
POLICIES = (UNIQUE, COVER, CONDITIONAL)

COMMITTED = 'committed'
PENDING = 'pending'


@dataclass(frozen=True)
class CandidateWindow:
    lag: int
    periods: tuple[tuple[int, int], ...]
    arrivals: tuple[int, ...]

    def document(self):
        return {
            'lag': self.lag,
            'periods': [list(period) for period in self.periods],
            'arrivals': list(self.arrivals),
        }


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
    policy: str = UNIQUE
    status: str = COMMITTED
    candidates: tuple[CandidateWindow, ...] = ()
    resolution: object = None

    def document(self):
        body = {
            'reservation': self.key,
            'run': self.comparison,
            'basis': self.fingerprint,
            'survey': self.survey,
            'lag': self.lag,
            'threshold': self.threshold,
            'hold_minutes': self.hold,
            'peaks': [list(row) for row in self.observations],
            'periods': [list(row) for row in self.periods],
            'policy': self.policy,
            'status': self.status,
            'candidate_windows': [candidate.document() for candidate in self.candidates],
        }
        if self.resolution is not None:
            body['resolution'] = self.resolution
        return body
