"""Bounded, per-process sliding windows for the public endpoints."""

from collections import OrderedDict, deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Request

from .errors import ApiError

WINDOW_SECONDS = 60
MAX_CLIENTS = 4096


class SlidingWindow:
    def __init__(self, maximum: int):
        self.maximum = maximum
        self._lock = Lock()
        self._clients: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        retry = self._admit(client)
        if retry:
            raise ApiError(
                429,
                "RATE_LIMITED",
                "Too many requests. Try again shortly.",
                headers={"Retry-After": str(retry), "Cache-Control": "no-store"},
            )

    def _admit(self, client: str) -> int:
        with self._lock:
            now = monotonic()
            cutoff = now - WINDOW_SECONDS
            while self._clients:
                oldest, hits = next(iter(self._clients.items()))
                if hits[-1] > cutoff:
                    break
                del self._clients[oldest]

            hits = self._clients.get(client)
            if hits is None:
                if len(self._clients) >= MAX_CLIENTS:
                    return WINDOW_SECONDS
                hits = self._clients[client] = deque()
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.maximum:
                return max(1, ceil(hits[0] + WINDOW_SECONDS - now))

            hits.append(now)
            self._clients.move_to_end(client)
            return 0
