"""Exact per-lag evidence for a shared, physical interval."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class LagScore:
    lag: int
    squared: int
    signed: int
    pairs: int
    observed: tuple[int, ...]

    def as_dict(self):
        mean = Fraction(self.squared, self.pairs) if self.pairs else None
        return {
            'lag': self.lag,
            'squared_error': self.squared,
            'signed_error': self.signed,
            'mean_squared_error': str(mean) if mean is not None else None,
            'pairs': self.pairs,
            'minutes': list(self.observed),
        }


@dataclass(frozen=True)
class Comparison:
    survey: str
    first: int
    last: int
    series: tuple[LagScore, ...]
    omitted: tuple[int, ...]

    @property
    def winners(self):
        if not self.series or not self.series[0].pairs:
            return ()
        best = min(score.squared for score in self.series)
        return tuple(score.lag for score in self.series if score.squared == best)

    def evidence(self):
        return {
            'survey': self.survey,
            'compare': [self.first, self.last],
            'scores': [record.as_dict() for record in self.series],
            'winners': list(self.winners),
            'omitted_minutes': list(self.omitted),
        }
