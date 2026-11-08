"""Position sizing and risk limits.

Lot size formula (per broker contract spec):
    loss_per_lot_quote   = |entry - stop| * contract_size
    loss_per_lot_account = loss_per_lot_quote * rate(quote -> account)
    lots = risk_amount / (loss_per_lot_account + commission_per_lot)
rounded DOWN to the broker lot step so the real risk never exceeds the budget.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .models import Direction, InstrumentSpec


class ConversionError(ValueError):
    pass


def conversion_rate(quote: str, account: str, mid_prices: dict[str, float]) -> float:
    """Rate to convert an amount in `quote` currency into `account` currency using
    available FX mid prices, e.g. {'USDJPY': 150.0}. Raises if no path exists —
    we never guess a conversion."""
    quote, account = quote.upper(), account.upper()
    if quote == account:
        return 1.0
    direct = mid_prices.get(quote + account)
    if direct:
        return float(direct)
    inverse = mid_prices.get(account + quote)
    if inverse:
        return 1.0 / float(inverse)
    # one hop through USD
    if "USD" not in (quote, account):
        try:
            return conversion_rate(quote, "USD", mid_prices) * conversion_rate("USD", account, mid_prices)
        except ConversionError:
            pass
    raise ConversionError(f"no price available to convert {quote} -> {account}")


@dataclass
class PositionSize:
    lots: float
    risk_amount: float          # actual money at risk with the rounded lot size (incl. commission)
    loss_per_lot: float         # account currency, excluding commission
    stop_distance: float        # price units
    stop_pips: float
    pip_value_per_lot: float    # account currency per pip per 1.0 lot
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def _floor_step(x: float, step: float) -> float:
    steps = math.floor(x / step + 1e-9)
    decimals = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
    return round(steps * step, decimals + 2)


def position_size(spec: InstrumentSpec, entry: float, stop: float, risk_amount: float,
                  account_currency: str, mid_prices: dict[str, float]) -> PositionSize:
    if risk_amount <= 0:
        raise ValueError("risk amount must be positive")
    dist = abs(entry - stop)
    if dist <= 0:
        raise ValueError("stop loss must differ from entry")
    if dist < spec.tick_size:
        raise ValueError("stop distance is smaller than the instrument tick size")
    rate = conversion_rate(spec.quote_currency, account_currency, mid_prices)
    loss_per_lot = dist * spec.contract_size * rate
    pip_value = spec.pip_size * spec.contract_size * rate
    per_lot_total = loss_per_lot + spec.commission_per_lot
    raw = risk_amount / per_lot_total
    warnings: list[str] = []
    lots = _floor_step(raw, spec.lot_step)
    if lots > spec.max_lot:
        lots = spec.max_lot
        warnings.append("lot size capped at broker maximum")
    if lots < spec.min_lot:
        warnings.append(
            f"risk {risk_amount:.2f} {account_currency} is too small for this stop: "
            f"minimum lot {spec.min_lot} would risk {spec.min_lot * per_lot_total:.2f}")
        lots = 0.0
    return PositionSize(
        lots=lots,
        risk_amount=round(lots * per_lot_total, 2),
        loss_per_lot=loss_per_lot,
        stop_distance=dist,
        stop_pips=dist / spec.pip_size,
        pip_value_per_lot=pip_value,
        warnings=warnings,
    )


@dataclass
class RiskSettings:
    capital: float = 50_000.0
    risk_per_trade: float = 70.0
    max_trades_per_day: int = 6
    max_daily_loss: float = 350.0
    max_open_trades: int = 3
    account_currency: str = "USD"
    correlation_threshold: float = 0.7


@dataclass
class OpenPosition:
    symbol: str
    direction: Direction
    risk_amount: float


@dataclass
class RiskCheck:
    allowed: bool
    warnings: list[str]

    def to_dict(self) -> dict:
        return {"allowed": self.allowed, "warnings": self.warnings}


def check_limits(settings: RiskSettings, new_symbol: str, new_direction: Direction,
                 new_risk: float, open_positions: list[OpenPosition], trades_today: int,
                 realized_pnl_today: float,
                 correlations: dict[tuple[str, str], float] | None = None) -> RiskCheck:
    """Hard limits block the trade (allowed=False); soft issues only warn."""
    warnings: list[str] = []
    allowed = True
    if trades_today >= settings.max_trades_per_day:
        allowed = False
        warnings.append(f"تم بلوغ الحد الأقصى للصفقات اليومية ({settings.max_trades_per_day})")
    if len(open_positions) >= settings.max_open_trades:
        allowed = False
        warnings.append(f"تم بلوغ الحد الأقصى للصفقات المفتوحة ({settings.max_open_trades})")
    open_risk = sum(p.risk_amount for p in open_positions)
    worst_case = max(0.0, -realized_pnl_today) + open_risk + new_risk
    if -realized_pnl_today >= settings.max_daily_loss:
        allowed = False
        warnings.append("تم بلوغ حد الخسارة اليومية — أوقف التداول اليوم")
    elif worst_case > settings.max_daily_loss:
        warnings.append(
            f"أسوأ سيناريو ({worst_case:.0f}) يتجاوز حد الخسارة اليومية ({settings.max_daily_loss:.0f})")
    if new_risk > settings.capital * 0.02:
        warnings.append("المخاطرة أعلى من 2% من رأس المال")
    for p in open_positions:
        if p.symbol == new_symbol:
            warnings.append(f"توجد صفقة مفتوحة على {new_symbol}")
            continue
        corr = None
        if correlations:
            corr = correlations.get((p.symbol, new_symbol), correlations.get((new_symbol, p.symbol)))
        if corr is None:
            continue
        effective = corr * p.direction.sign * new_direction.sign
        if effective >= settings.correlation_threshold:
            warnings.append(
                f"ارتباط مرتفع ({corr:+.2f}) مع {p.symbol}: الصفقتان تضاعفان نفس المخاطرة")
    return RiskCheck(allowed, warnings)


def return_correlation(a: np.ndarray, b: np.ndarray) -> float | None:
    """Pearson correlation of simple returns of two aligned close series."""
    n = min(len(a), len(b))
    if n < 20:
        return None
    ra = np.diff(a[-n:]) / a[-n:-1]
    rb = np.diff(b[-n:]) / b[-n:-1]
    if np.std(ra) == 0 or np.std(rb) == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])
