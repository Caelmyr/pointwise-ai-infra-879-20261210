"""The shift notebook exposes explicit read and write endpoints."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Endpoint:
    name: str
    method: str
    writable: bool = False
    integers: tuple[str, ...] = ()

    @property
    def path(self):
        return '/api/' + self.name

    def document(self):
        return {'path': self.path, 'method': self.method, 'writes': self.writable}


@dataclass(frozen=True)
class Response:
    status: int
    value: dict

    def json(self):
        return json.dumps(self.value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
