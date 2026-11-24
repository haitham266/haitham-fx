"""Walk-forward backtest on historical data.

Look-ahead protection:
  * At each step only the prefix of base candles up to and including bar i is visible.
  * Higher timeframes are re-aggregated from that prefix and their unfinished bar is dropped.
  * Signals are tracked starting from the NEXT bar.
Costs (spread, slippage, commission) are applied by the tracker.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from .detector import DetectorConfig, analyze_asset
from .levels import resample
from .models import Candles, SignalStatus, Timeframe
from .news import EconomicEvent
from .tracker import Costs, ManagementPlan, TrackState, close_at_market, step


@dataclass
class TradeResult:
    setup_key: str
    direction: str
    issued_index: int
    status: str
    r: float
    grade: str
    score: float
    events: list[str]


@dataclass
class Stats:
    signals: int = 0
    filled: int = 0
    wins: int = 0
    losses: int = 0
    breakeven: int = 0
    total_r: float = 0.0
    gross_win_r: float = 0.0
    gross_loss_r: float = 0.0
    max_drawdown_r: float = 0.0

    @property
    def win_rate(self) -> float:
        return self.wins / self.filled if self.filled else 0.0

    @property
    def expectancy_r(self) -> float:
        return self.total_r / self.filled if self.filled else 0.0

    @property
    def profit_factor(self) -> float | None:
        return self.gross_win_r / self.gross_loss_r if self.gross_loss_r > 0 else None

    def to_dict(self, risk_per_trade: float | None = None) -> dict:
        d = {
            "signals": self.signals, "filled": self.filled, "wins": self.wins,
            "losses": self.losses, "breakeven": self.breakeven,
            "win_rate": round(self.win_rate * 100, 2),
            "total_r": round(self.total_r, 2), "expectancy_r": round(self.expectancy_r, 3),
            "profit_factor": round(self.profit_factor, 2) if self.profit_factor else None,
            "max_drawdown_r": round(self.max_drawdown_r, 2),
        }
        if risk_per_trade:
            d["net_money"] = round(self.total_r * risk_per_trade, 2)
            d["max_drawdown_money"] = round(self.max_drawdown_r * risk_per_trade, 2)
        return d


def stats_from_r(results: list[float]) -> Stats:
    """Win = R > +0.05, loss = R < -0.05, otherwise breakeven (after costs)."""
    s = Stats(filled=len(results))
    equity = peak = 0.0
    for r in results:
        s.total_r += r
        if r > 0.05:
            s.wins += 1
            s.gross_win_r += r
        elif r < -0.05:
            s.losses += 1
            s.gross_loss_r += -r
        else:
            s.breakeven += 1
        equity += r
        peak = max(peak, equity)
        s.max_drawdown_r = max(s.max_drawdown_r, peak - equity)
    return s


@dataclass
class BacktestConfig:
    setup_tf: Timeframe = Timeframe.H1
    higher_tfs: tuple[Timeframe, ...] = (Timeframe.H4, Timeframe.D1)
    min_score: float = 60.0
    warmup: int = 450   # the trend-band engine needs ~400 bars before bands are defined
    step: int = 1
    costs: Costs = field(default_factory=Costs)
    plan: ManagementPlan = field(default_factory=ManagementPlan)
    detector: DetectorConfig = field(default_factory=DetectorConfig)


def run(symbol: str, base: Candles, cfg: BacktestConfig,
        events: list[EconomicEvent] | None = None) -> tuple[Stats, list[TradeResult]]:
    """`base` must be candles of cfg.setup_tf (completed bars only)."""
    events = events or []
    open_states: list[tuple[TrackState, TradeResult]] = []
    done: list[TradeResult] = []
    seen: set[str] = set()
    n = len(base)
    signals = 0
    for i in range(cfg.warmup, n):
        t = int(base.time[i].astype("int64"))
        # 1) advance existing signals with bar i (they were issued on an earlier bar)
        for st, tr in list(open_states):
            evs = step(st, t, base.open[i], base.high[i], base.low[i], base.close[i], cfg.plan, cfg.costs)
            tr.events += [e.kind for e in evs]
            if st.done:
                tr.status, tr.r = st.status.value, round(st.realized_r, 4)
                done.append(tr)
                open_states.remove((st, tr))
        # 2) detect on data visible at the close of bar i
        if (i - cfg.warmup) % cfg.step:
            continue
        prefix = base.slice(i + 1)
        data = {cfg.setup_tf: prefix}
        for htf in cfg.higher_tfs:
            data[htf] = resample(prefix, htf)
        now = datetime.fromtimestamp(t, tz=timezone.utc) + cfg.setup_tf.duration
        res = analyze_asset(symbol, data, [cfg.setup_tf], events, now, cfg.detector)
        for o in res.opportunities:
            if o.setup_key in seen:
                continue
            if o.status not in (SignalStatus.CONFIRMED, SignalStatus.PENDING):
                continue
            if o.score.total < cfg.min_score:
                continue
            seen.add(o.setup_key)
            signals += 1
            st = TrackState(o.direction, o.entry, o.stop_loss, list(o.take_profits),
                            int(o.expires_at.timestamp()))
            open_states.append((st, TradeResult(o.setup_key, o.direction.value, i, st.status.value,
                                                0.0, o.grade.value, o.score.total, [])))
    # close leftovers at last close
    if n:
        last_t = int(base.time[-1].astype("int64"))
        for st, tr in open_states:
            have = len(st.events)
            close_at_market(st, float(base.close[-1]), last_t, cfg.costs)
            tr.events += [e.kind for e in st.events[have:]]
            tr.status, tr.r = st.status.value, round(st.realized_r, 4)
            done.append(tr)
    filled = [tr.r for tr in done if "FILLED" in tr.events]
    stats = stats_from_r(filled)
    stats.signals = signals
    return stats, done
