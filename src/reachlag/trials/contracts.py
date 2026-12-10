"""Experiment sizes match available station worksheet bounds."""
from dataclasses import dataclass

from ..gauges.contracts import number


@dataclass(frozen=True)
class Settings:
    size: int
    cut: int
    seed: int
    repeat: int

    def verify(self):
        number(self.size, 'minutes', 1, 20_000)
        number(self.cut, 'chunk width', 1, 30_000)
        number(self.seed, 'seed', 0, 2**32 - 1)
        number(self.repeat, 'repeat', 1, 1000)
        return self


@dataclass(frozen=True)
class ProbeCase:
    upstream: tuple
    downstream: tuple
    size: int

    def sheet(self, upper, lower):
        return {'survey': 'trial', 'compare': [10, self.size + 9], 'upstream': list(upper), 'downstream': list(lower)}
