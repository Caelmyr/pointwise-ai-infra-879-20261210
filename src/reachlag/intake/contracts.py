"""Shape checks for one independently delivered station fragment."""
from dataclasses import dataclass

from ..gauges.contracts import Sample


@dataclass(frozen=True)
class Fragment:
    station: str
    fragment: str
    readings: tuple[Sample, ...]

    def document(self):
        return {
            'station': self.station,
            'fragment': self.fragment,
            'readings': [sample.pair() for sample in self.readings],
        }
