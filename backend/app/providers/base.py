"""Market-data provider abstraction.

Adding a provider = implement `DataProvider` and register it in `registry.py`.
Providers MUST return only completed candles and raise instead of returning made-up data.
"""
from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np

from ..engine.models import Candles, Timeframe


class ProviderError(Exception):
    """Transient or remote failure (network, HTTP error, bad payload)."""


class NotConfigured(ProviderError):
    """Credentials missing — provider is skipped, never faked."""


class Unsupported(ProviderError):
    """Instrument/timeframe not offered by this provider."""


@dataclass(frozen=True)
class Quote:
    symbol: str
    bid: float | None
    ask: float | None
    last: float
    time: datetime
    source: str

    @property
    def spread(self) -> float | None:
        return (self.ask - self.bid) if self.bid is not None and self.ask is not None else None


class DataProvider(ABC):
    name: str = "base"

    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    def supports(self, tf: Timeframe) -> bool: ...

    @abstractmethod
    async def candles(self, provider_symbol: str, tf: Timeframe, count: int) -> Candles: ...

    async def quote(self, provider_symbol: str) -> Quote:
        """Default: latest price from the most recent (possibly forming) 1-minute/5-minute bar."""
        raise Unsupported(f"{self.name} has no quote endpoint")

    async def close(self) -> None:  # pragma: no cover
        pass


def drop_incomplete(c: Candles, tf: Timeframe, now: datetime | None = None) -> Candles:
    """Remove the last candle if it has not closed yet (open_time + duration > now)."""
    if not len(c):
        return c
    now = now or datetime.now(timezone.utc)
    last_open = c.last_time()
    if tf is Timeframe.MN:
        nxt = (np.datetime64(int(c.time[-1].astype("int64")), "s").astype("datetime64[M]") + 1)
        end = datetime.fromtimestamp(int(nxt.astype("datetime64[s]").astype("int64")), tz=timezone.utc)
    else:
        end = last_open + tf.duration
    return c.slice(len(c) - 1) if end > now else c


class RateLimiter:
    """Sliding-window limiter: at most `per_minute` calls in any 60 s window."""

    def __init__(self, per_minute: int):
        self.per_minute = max(1, per_minute)
        self._calls: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                self._calls = [t for t in self._calls if now - t < 60]
                if len(self._calls) < self.per_minute:
                    self._calls.append(now)
                    return
                await asyncio.sleep(60 - (now - self._calls[0]) + 0.05)
