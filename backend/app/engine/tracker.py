"""Signal lifecycle tracking and honest outcome accounting.

Prices are evaluated per candle with explicit spread/slippage:
  * BUY  fills when ASK reaches entry (low + spread <= entry); exits on BID.
  * SELL fills when BID reaches entry (high >= entry); exits on ASK (price + spread).
  * If stop and target are both inside the same candle we assume the STOP hit first.
Results are reported in R (multiples of initial risk) after costs — never only in "points".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Direction, SignalStatus


@dataclass
class ManagementPlan:
    partials: tuple[float, ...] = (0.5, 0.3, 0.2)   # fraction closed at TP1, TP2, TP3
    breakeven_after_tp1: bool = True

    def __post_init__(self):
        if abs(sum(self.partials) - 1.0) > 1e-9:
            raise ValueError("partials must sum to 1")


@dataclass
class Costs:
    spread: float = 0.0             # price units
    slippage: float = 0.0           # price units per fill (entry and each exit)
    commission_r: float = 0.0       # round-turn commission expressed in R


@dataclass
class TrackEvent:
    kind: str          # FILLED | TP1 | TP2 | TP3 | STOP | BREAKEVEN | NEAR_STOP | CANCELLED | EXPIRED | ENTRY_ZONE
    time: int          # epoch seconds of the candle
    price: float

    def key(self, signal_id: str) -> str:
        return f"{signal_id}:{self.kind}"


@dataclass
class TrackState:
    direction: Direction
    entry: float
    stop: float
    targets: list[float]
    expires_at: int                 # epoch seconds
    invalidation: float | None = None   # close beyond this before fill cancels (defaults to stop)
    status: SignalStatus = SignalStatus.PENDING
    filled_at: int | None = None
    current_stop: float | None = None
    hits: list[bool] = field(default_factory=list)
    remaining: float = 1.0
    realized_r: float = 0.0
    events: list[TrackEvent] = field(default_factory=list)
    near_stop_sent: bool = False
    zone_sent: bool = False
    planned_risk: float = 0.0       # R denominator: the risk the position was sized for

    def __post_init__(self):
        if not self.hits:
            self.hits = [False] * len(self.targets)
        if self.invalidation is None:
            self.invalidation = self.stop
        if not self.planned_risk:
            self.planned_risk = abs(self.entry - self.stop)

    @property
    def risk(self) -> float:
        return self.planned_risk

    @property
    def done(self) -> bool:
        return self.status in (SignalStatus.CLOSED, SignalStatus.CANCELLED, SignalStatus.EXPIRED)


def _r(state: TrackState, exit_price: float) -> float:
    return (exit_price - state.entry) * state.direction.sign / state.risk


def step(state: TrackState, t: int, o: float, h: float, l: float, c: float,
         plan: ManagementPlan, costs: Costs) -> list[TrackEvent]:
    """Advance the state by one completed candle (mid/bid prices). Returns new events."""
    if state.done:
        return []
    new: list[TrackEvent] = []
    d = state.direction
    sp = costs.spread
    # executable extremes for this direction
    if d is Direction.BUY:
        entry_reach = l + sp            # ask low
        exit_low, exit_high = l, h      # bid
    else:
        entry_reach = h                 # bid high
        exit_low, exit_high = l + sp, h + sp   # ask

    def emit(kind, price):
        ev = TrackEvent(kind, t, price)
        state.events.append(ev)
        new.append(ev)

    if state.status in (SignalStatus.PENDING, SignalStatus.CONFIRMED, SignalStatus.WATCH):
        if t >= state.expires_at:
            state.status = SignalStatus.EXPIRED
            emit("EXPIRED", c)
            return new
        filled = (entry_reach <= state.entry) if d is Direction.BUY else (entry_reach >= state.entry)
        tp1 = state.targets[0]
        tp1_first = (exit_high >= tp1) if d is Direction.BUY else (exit_low <= tp1)
        if not filled and tp1_first:
            state.status = SignalStatus.CANCELLED
            emit("CANCELLED", c)
            return new
        if not filled:
            beyond = (c < state.invalidation) if d is Direction.BUY else (c > state.invalidation)
            if beyond:
                state.status = SignalStatus.CANCELLED
                emit("CANCELLED", c)
            elif not state.zone_sent and abs(c - state.entry) <= 0.3 * state.risk:
                state.zone_sent = True
                emit("ENTRY_ZONE", c)
            return new
        # gap through entry fills at the open
        fill = state.entry
        if d is Direction.BUY and o + sp < state.entry:
            fill = o + sp
        if d is Direction.SELL and o > state.entry:
            fill = o
        fill += costs.slippage * d.sign
        state.entry = fill        # stop stays at the planned price; slippage costs real R
        state.status = SignalStatus.ACTIVE
        state.filled_at = t
        state.current_stop = state.stop
        emit("FILLED", fill)
        # fall through: the fill candle can also hit stop/targets

    if state.status is SignalStatus.ACTIVE:
        stop = state.current_stop
        be = state.hits and state.hits[0] and plan.breakeven_after_tp1
        stop_hit = (exit_low <= stop) if d is Direction.BUY else (exit_high >= stop)
        if stop_hit:
            px = stop - costs.slippage * d.sign
            state.realized_r += state.remaining * _r(state, px)
            state.remaining = 0.0
            state.status = SignalStatus.CLOSED
            emit("BREAKEVEN" if be else "STOP", px)
            state.realized_r -= costs.commission_r
            return new
        for i, tp in enumerate(state.targets):
            if state.hits[i]:
                continue
            hit = (exit_high >= tp) if d is Direction.BUY else (exit_low <= tp)
            if not hit:
                break
            state.hits[i] = True
            frac = plan.partials[i] if i < len(plan.partials) else state.remaining
            frac = min(frac, state.remaining)
            px = tp - costs.slippage * d.sign
            state.realized_r += frac * _r(state, px)
            state.remaining -= frac
            emit(f"TP{i + 1}", tp)
            if i == 0 and plan.breakeven_after_tp1:
                state.current_stop = state.entry
        if state.remaining <= 1e-9 or all(state.hits):
            state.remaining = 0.0
            state.status = SignalStatus.CLOSED
            state.realized_r -= costs.commission_r
            return new
        if not state.near_stop_sent and not state.hits[0]:
            dist = (c - state.current_stop) * d.sign
            if dist <= 0.2 * state.risk:
                state.near_stop_sent = True
                emit("NEAR_STOP", c)
    return new


def close_at_market(state: TrackState, price: float, t: int, costs: Costs) -> None:
    """Close remaining position (e.g., end of backtest)."""
    if state.status is SignalStatus.ACTIVE and state.remaining > 0:
        state.realized_r += state.remaining * _r(state, price) - costs.commission_r
        state.remaining = 0.0
        state.status = SignalStatus.CLOSED
        state.events.append(TrackEvent("MARKET_CLOSE", t, price))
