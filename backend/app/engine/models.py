"""Core value types for the analysis engine.

The engine is deliberately free of I/O: it receives candles, returns results.
Everything here is plain Python + numpy so it can be unit-tested in isolation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional, Sequence

import numpy as np


class Timeframe(str, Enum):
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"
    W1 = "W1"
    MN = "MN"

    @property
    def minutes(self) -> int:
        return {
            "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240,
            "D1": 1440, "W1": 10080, "MN": 43200,
        }[self.value]

    @property
    def duration(self) -> timedelta:
        return timedelta(minutes=self.minutes)

    @classmethod
    def ordered(cls) -> list["Timeframe"]:
        """Highest to lowest."""
        return [cls.MN, cls.W1, cls.D1, cls.H4, cls.H1, cls.M30, cls.M15, cls.M5]


class Direction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"

    @property
    def sign(self) -> int:
        return 1 if self is Direction.BUY else -1

    @property
    def opposite(self) -> "Direction":
        return Direction.SELL if self is Direction.BUY else Direction.BUY


class Trend(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    RANGE = "RANGE"

    def agrees(self, d: Direction) -> bool:
        return (self is Trend.UP and d is Direction.BUY) or (self is Trend.DOWN and d is Direction.SELL)


class SignalStatus(str, Enum):
    CONFIRMED = "CONFIRMED"      # فرصة مؤكدة بشروطها
    PENDING = "PENDING"          # تنتظر تأكيد/وصول السعر للمنطقة
    WATCH = "WATCH"              # مراقبة فقط
    CANCELLED = "CANCELLED"      # ملغاة
    ACTIVE = "ACTIVE"            # تم الدخول (تتبع)
    CLOSED = "CLOSED"            # أُغلقت (هدف/وقف)
    EXPIRED = "EXPIRED"          # انتهت صلاحيتها دون دخول


class Grade(str, Enum):
    A_PLUS = "A+"
    A = "A"
    B = "B"
    C = "C"

    @classmethod
    def from_score(cls, score: float) -> "Grade":
        if score >= 85:
            return cls.A_PLUS
        if score >= 75:
            return cls.A
        if score >= 60:
            return cls.B
        return cls.C


@dataclass(frozen=True)
class Candles:
    """Column-oriented OHLCV series. Only COMPLETED candles should be passed in."""
    time: np.ndarray    # datetime64[s] (UTC)
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray

    def __post_init__(self):
        n = len(self.time)
        for name in ("open", "high", "low", "close", "volume"):
            if len(getattr(self, name)) != n:
                raise ValueError(f"column {name} length mismatch")
        if n > 1 and np.any(np.diff(self.time.astype("int64")) <= 0):
            raise ValueError("candle times must be strictly increasing")
        if n and np.any(self.high < self.low):
            raise ValueError("high < low in candle data")

    def __len__(self) -> int:
        return len(self.time)

    @classmethod
    def from_rows(cls, rows: Sequence[tuple]) -> "Candles":
        """rows: (datetime|epoch_seconds, o, h, l, c[, v])"""
        if not rows:
            e = np.array([], dtype=float)
            return cls(np.array([], dtype="datetime64[s]"), e, e, e, e, e)
        t, o, h, l, c, v = [], [], [], [], [], []
        for r in rows:
            ts = r[0]
            if isinstance(ts, datetime):
                ts = int(ts.replace(tzinfo=ts.tzinfo or timezone.utc).timestamp())
            t.append(int(ts)); o.append(r[1]); h.append(r[2]); l.append(r[3]); c.append(r[4])
            v.append(r[5] if len(r) > 5 and r[5] is not None else 0.0)
        return cls(np.array(t, dtype="datetime64[s]"), np.array(o, float), np.array(h, float),
                   np.array(l, float), np.array(c, float), np.array(v, float))

    def slice(self, end: int, start: int = 0) -> "Candles":
        """Prefix/segment [start, end). Used by backtests to guarantee no look-ahead."""
        return Candles(self.time[start:end], self.open[start:end], self.high[start:end],
                       self.low[start:end], self.close[start:end], self.volume[start:end])

    @property
    def has_volume(self) -> bool:
        return len(self.volume) > 0 and float(np.nansum(self.volume)) > 0

    def last_time(self) -> Optional[datetime]:
        if not len(self):
            return None
        return datetime.fromtimestamp(int(self.time[-1].astype("int64")), tz=timezone.utc)


@dataclass(frozen=True)
class InstrumentSpec:
    """Broker contract specification. Values differ between brokers — never hard-code."""
    symbol: str                  # canonical symbol e.g. XAUUSD
    contract_size: float         # units per 1.0 lot (EURUSD 100000, XAUUSD 100, NAS100 broker-specific)
    tick_size: float             # minimum price increment
    pip_size: float              # display "point/pip" size used for pip counts
    quote_currency: str          # currency P&L is denominated in (USD, JPY, CAD...)
    min_lot: float = 0.01
    lot_step: float = 0.01
    max_lot: float = 100.0
    commission_per_lot: float = 0.0   # round-turn, account currency
    asset_class: str = "fx"           # fx | metal | index | crypto | energy


@dataclass
class ScoreBreakdown:
    mtf_alignment: float = 0.0      # /25
    structure: float = 0.0          # /20
    liquidity_zones: float = 0.0    # /20
    indicators: float = 0.0         # /15
    fundamentals: float = 0.0       # /10
    risk_reward: float = 0.0        # /10
    ai_adjustment: float = 0.0      # bounded AI analyst verdict, -20..+5 (0 when AI is off)
    notes: list[str] = field(default_factory=list)

    MAX = {"mtf_alignment": 25, "structure": 20, "liquidity_zones": 20,
           "indicators": 15, "fundamentals": 10, "risk_reward": 10}

    @property
    def engine_total(self) -> float:
        return round(self.mtf_alignment + self.structure + self.liquidity_zones
                     + self.indicators + self.fundamentals + self.risk_reward, 1)

    @property
    def total(self) -> float:
        return round(min(100.0, max(0.0, self.engine_total + self.ai_adjustment)), 1)

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "grade": Grade.from_score(self.total).value,
            "parts": {k: {"score": round(getattr(self, k), 1), "max": m} for k, m in self.MAX.items()},
            "engine_total": self.engine_total,
            "ai_adjustment": self.ai_adjustment,
            "notes": list(self.notes),
        }


@dataclass
class Opportunity:
    symbol: str
    direction: Direction
    timeframe: Timeframe
    status: SignalStatus
    market_price: float
    entry: float
    stop_loss: float
    take_profits: list[float]
    tp_sources: list[str]            # why each target was chosen
    risk_reward: list[float]         # R multiple for each TP
    score: ScoreBreakdown
    reasons: list[str]
    confirmation_conditions: list[str]
    invalidation_conditions: list[str]
    issued_at: datetime
    expires_at: datetime
    zone: tuple[float, float]        # (low, high) of entry zone
    setup_key: str                   # deterministic id for de-duplication
    data_as_of: datetime
    data_source: str = ""
    warnings: list[str] = field(default_factory=list)
    ai_review: dict | None = None
    strategy: str = "smc_zones"          # which named strategy produced this signal
    targets_hit: list[bool] = field(default_factory=list)   # per-target hit flags at issue

    @property
    def grade(self) -> Grade:
        return Grade.from_score(self.score.total)

    @property
    def risk_distance(self) -> float:
        return abs(self.entry - self.stop_loss)

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "direction": self.direction.value,
            "timeframe": self.timeframe.value,
            "status": self.status.value,
            "market_price": self.market_price,
            "entry": self.entry,
            "stop_loss": self.stop_loss,
            "take_profits": self.take_profits,
            "tp_sources": self.tp_sources,
            "risk_reward": self.risk_reward,
            "score": self.score.to_dict(),
            "grade": self.grade.value,
            "reasons": self.reasons,
            "confirmation_conditions": self.confirmation_conditions,
            "invalidation_conditions": self.invalidation_conditions,
            "issued_at": self.issued_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "zone": list(self.zone),
            "setup_key": self.setup_key,
            "data_as_of": self.data_as_of.isoformat(),
            "data_source": self.data_source,
            "warnings": self.warnings,
            "ai_review": self.ai_review,
            "strategy": self.strategy,
            "targets_hit": list(self.targets_hit),
        }
