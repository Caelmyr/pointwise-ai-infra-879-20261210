"""Operator handover documents are pinned to a reservation and a gate."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Assignment:
    key: str
    reservation: str
    gate: str
    forecast_key: str
    instructions: tuple[tuple[int, str], ...]

    def document(self):
        return {
            'assignment': self.key,
            'gate': self.gate,
            'reservation': self.reservation,
            'basis': self.forecast_key,
            'instructions': [{'minute': at, 'action': action} for at, action in self.instructions],
        }


@dataclass(frozen=True)
class Acceptance:
    operator: str
    observed: int
    digest: str

    def as_dict(self):
        return {'operator': self.operator, 'observed_minute': self.observed, 'digest': self.digest}
