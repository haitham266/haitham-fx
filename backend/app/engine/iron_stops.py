"""Original signal-only adaptation of the supplied EA's current rules.
No I/O, trade execution or historical lookup table.
Indicator values must come from a separately validated MT5-compatible adapter.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from math import isfinite

UTC = timezone.utc
PROVIDER = "haitham_iron_stops"


@dataclass(frozen=True)
class Bar:
    at: datetime
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Snapshot:
    now: datetime
    server_date: date
    server_utc_offset_minutes: int
    current_m30_open: float | None
    bid: float | None
    ask: float | None
    quote_at: datetime | None
    m15_at: datetime | None
    macd: float | None
    macd_signal: float | None
    sar: float | None
    m30: tuple[Bar, ...]  # ascending, completed bars only
    data_source: str = "fixture"


@dataclass
class ReviewState:
    """In-memory fixture state only. Production requires atomic durable dedup."""
    attempted: dict = field(default_factory=dict)
    first_clock: bool = True


def slot(day: date) -> datetime:
    minute = (((day.year % 100) * 365 + day.month * 31 + 5377 + day.day) * 73 % 1440) // 30 * 30
    return datetime.combine(day, time(minute // 60, minute % 60), UTC)


def tp_multiple(server_day: date) -> int:
    seed = ((server_day.year + server_day.month + server_day.day + 5377) * 214013 + 2531011) & 0xFFFFFFFF
    return (1, 1, 1, 1, 2, 2, 2, 3, 4)[((seed >> 16) & 32767) % 9]


def finite(value):
    return value is not None and isfinite(value)


def choose_direction(main, signal, sar, close):
    buy = finite(main) and finite(signal) and signal < main < 0
    sell = finite(main) and finite(signal) and 0 < main < signal
    if buy and finite(sar) and sar < close:
        return "BUY", "macd_sar"
    if sell and finite(sar) and close < sar:
        return "SELL", "macd_sar"
    if buy or sell:
        return ("BUY" if buy else "SELL"), "macd"
    if finite(sar) and sar != close:
        return ("BUY" if sar < close else "SELL"), "sar"
    return "BUY", "default_buy"


def _data_error(s, scheduled):
    if len(s.m30) < 11:
        return "need_eleven_closed_m30_bars"
    if not all(finite(v) and v > 0 for v in (s.current_m30_open, s.bid, s.ask)) or s.ask < s.bid:
        return "missing_or_invalid_executable_quotes_or_current_open"
    if s.quote_at is None or not timedelta(0) <= s.now - s.quote_at <= timedelta(seconds=60):
        return "quote_stale_or_future"
    if s.m15_at != scheduled - timedelta(minutes=15):
        return "m15_closed_bar_not_aligned"
    if not all(finite(v) for v in (s.macd, s.macd_signal, s.sar)):
        return "indicator_adapter_not_ready"
    bars = s.m30
    if bars[-1].at != scheduled - timedelta(minutes=30):
        return "m30_closed_bar_not_aligned"
    for i, b in enumerate(bars):
        if b.at.tzinfo is None or b.at + timedelta(minutes=30) > s.now:
            return "forming_or_naive_m30_bar"
        if not all(finite(v) and v > 0 for v in (b.open, b.high, b.low, b.close)):
            return "invalid_ohlc"
        if not b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high:
            return "invalid_ohlc_range"
        if i and b.at <= bars[i-1].at:
            return "unordered_m30_bars"
    return None


def gap_allowed(bars, offset_minutes):
    # Match the EA's last-ten closed-bar gap gate, including its weekend exceptions.
    for newer, older in zip(reversed(bars[-10:]), reversed(bars[-11:-1])):
        server_newer = newer.at + timedelta(minutes=offset_minutes)
        server_older = older.at + timedelta(minutes=offset_minutes)
        if (server_newer.weekday() == 0 and server_newer.hour <= 6) or (server_newer.weekday() == 4 and server_older.hour >= 18):
            continue
        if (newer.at - older.at).total_seconds() > 9000:
            return False
    return True


def evaluate(s: Snapshot, state: ReviewState) -> dict:
    if s.now.tzinfo is None or s.now.utcoffset() != timedelta(0):
        raise ValueError("now must be UTC-aware")
    scheduled = slot(s.now.date())
    key = f"{PROVIDER}:XAUUSD:{scheduled.isoformat()}"
    base = dict(provider_id=PROVIDER, symbol="XAUUSD", strategy_timeframe="M15_M30",
                scheduled_at=scheduled.isoformat(), window_ends_at=(scheduled + timedelta(minutes=15)).isoformat(),
                next_scheduled_at=slot(s.now.date() + timedelta(days=1)).isoformat(),
                review_only=True, signal=None)
    if key in state.attempted:
        return state.attempted[key]
    first_clock = state.first_clock
    state.first_clock = False
    if s.now < scheduled:
        return {**base, "state": "waiting_for_slot", "next_scheduled_at": scheduled.isoformat()}
    if s.now >= scheduled + timedelta(minutes=15):
        return {**base, "state": "missed_slot"}
    # On subsequent EA clock checks, GMT is rounded to the nearest quarter-hour.
    check = s.now if first_clock else datetime.fromtimestamp((int(s.now.timestamp()) + 450) // 900 * 900, UTC)
    if (check.hour, check.minute) != (scheduled.hour, scheduled.minute):
        result = {**base, "state": "missed_slot", "reason": "ea_rounded_clock_misses_daily_slot"}
        state.attempted[key] = result
        return result
    error = _data_error(s, scheduled)
    if error:
        result = {**base, "state": "data_unavailable", "reason": error}
    elif not gap_allowed(s.m30, s.server_utc_offset_minutes):
        result = {**base, "state": "blocked_gap", "reason": "ea_m30_gap_gate"}
    else:
        direction, source = choose_direction(s.macd, s.macd_signal, s.sar, s.m30[-1].close)
        sign = 1 if direction == "BUY" else -1
        span = sum(b.high - b.low for b in s.m30[-9:-1]) / 8
        entry = s.ask if sign > 0 else s.bid
        risk_quote = s.bid if sign > 0 else s.ask
        multiple = tp_multiple(s.server_date)
        stop = s.current_m30_open - sign * 4 * span
        target = s.current_m30_open + sign * multiple * span
        adjusted = False
        if abs(stop - risk_quote) > 0 and abs(target - risk_quote) / abs(stop - risk_quote) <= .2:
            target = risk_quote + sign * abs(stop - risk_quote) * .25
            adjusted = True
        warnings = ["Review fixtures only; no validated live feed or MT5 indicator parity.",
                    "Signal adaptation excludes account risk gates, lot sizing and position management.",
                    "EA broker-string price truncation is not reproduced; levels are unrounded."]
        if source == "default_buy":
            warnings.append("Default BUY: no indicator condition matched.")
        if not (span > 0 and sign * (entry - stop) > 0 and sign * (target - entry) > 0):
            result = {**base, "state": "rejected_invalid_levels", "reason": "entry_stop_target_side_or_zero_range"}
        else:
            signal = dict(setup_key=key, strategy=PROVIDER, timeframe="M30",
                timeframe_label="M15 MACD/SAR / M30 execution", direction=direction,
                entry=entry, stop_loss=stop, take_profits=[target], targets_hit=[False],
                risk_reward=[abs(target-entry)/abs(entry-stop)], issued_at=s.now.isoformat(),
                data_as_of=s.quote_at.isoformat(), data_source=s.data_source,
                direction_source=source, is_default_buy=source == "default_buy",
                reference_bar_open=s.current_m30_open, range_mean=span, sl_multiple=4,
                tp_multiple=multiple, tp_adjusted_for_minimum_rr=adjusted,
                broker_server_date=s.server_date.isoformat(), warnings=warnings)
            result = {**base, "state": "signal_emitted", "signal": signal}
    state.attempted[key] = result
    return result
