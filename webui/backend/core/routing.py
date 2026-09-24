"""Immutable route descriptions; no HTTP, database or feature imports."""
from dataclasses import dataclass
import re
from typing import Callable


@dataclass(frozen=True)
class Response:
    body: object
    status: int = 200
    mime: str = 'application/json; charset=utf-8'
    media: object = None
    shutdown: bool = False


@dataclass(frozen=True)
class Route:
    method: str
    pattern: str
    handler: Callable
    body_limit: int = 100_000

    def __post_init__(self):
        if self.method not in ('GET', 'POST') or not self.pattern.startswith(('/', '(/')):
            raise ValueError('Invalid route')
        re.compile(self.pattern)
        if not 0 <= self.body_limit <= 35_000_000:
            raise ValueError('Invalid body limit')

    def match(self, method, path):
        return re.fullmatch(self.pattern, path) if method == self.method else None


class RouteTable:
    def __init__(self):
        self._routes = []

    def register(self, owner, routes):
        routes = tuple(routes)
        existing = {(r.method, r.pattern) for _, r in self._routes}
        incoming = [(r.method, r.pattern) for r in routes]
        if len(set(incoming)) != len(incoming) or existing.intersection(incoming):
            raise ValueError('Duplicate backend route')
        self._routes.extend((owner, r) for r in routes)

    def freeze(self):
        self._routes = tuple(self._routes)

    def resolve(self, method, path):
        for owner, route in self._routes:
            match = route.match(method, path)
            if match:
                return owner, route, match.groups()
        return None
