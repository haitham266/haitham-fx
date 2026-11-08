import pytest

from app.engine.models import Direction, InstrumentSpec
from app.engine.risk import (ConversionError, OpenPosition, RiskSettings, check_limits,
                             conversion_rate, position_size)

EURUSD = InstrumentSpec("EURUSD", 100_000, 0.00001, 0.0001, "USD")
USDJPY = InstrumentSpec("USDJPY", 100_000, 0.001, 0.01, "JPY")
GBPJPY = InstrumentSpec("GBPJPY", 100_000, 0.001, 0.01, "JPY")
EURGBP = InstrumentSpec("EURGBP", 100_000, 0.00001, 0.0001, "GBP")
XAUUSD = InstrumentSpec("XAUUSD", 100, 0.01, 0.1, "USD", asset_class="metal")
NAS_1 = InstrumentSpec("NAS100", 1, 0.1, 1.0, "USD", min_lot=0.1, lot_step=0.1, asset_class="index")
NAS_10 = InstrumentSpec("NAS100", 10, 0.1, 1.0, "USD", min_lot=0.1, lot_step=0.1, asset_class="index")


def test_eurusd_20_pips_70_usd():
    p = position_size(EURUSD, 1.1000, 1.0980, 70, "USD", {})
    assert p.lots == 0.35
    assert p.risk_amount == 70.0
    assert p.pip_value_per_lot == pytest.approx(10.0)
    assert p.stop_pips == pytest.approx(20)


def test_gold_rounds_down_never_exceeds_budget():
    p = position_size(XAUUSD, 3932.68, 3898.96, 70, "USD", {})
    assert p.loss_per_lot == pytest.approx(3372.0)
    assert p.lots == 0.02
    assert p.risk_amount == pytest.approx(67.44)
    assert p.risk_amount <= 70


def test_usdjpy_converts_jpy_to_usd():
    p = position_size(USDJPY, 150.00, 149.70, 70, "USD", {"USDJPY": 150.0})
    assert p.loss_per_lot == pytest.approx(200.0)
    assert p.lots == 0.35


def test_gbpjpy_uses_usdjpy_for_conversion():
    p = position_size(GBPJPY, 190.00, 189.50, 70, "USD", {"USDJPY": 150.0})
    assert p.loss_per_lot == pytest.approx(50_000 / 150)
    assert p.lots == 0.21


def test_cross_currency_via_usd():
    assert conversion_rate("GBP", "EUR", {"GBPUSD": 1.25, "EURUSD": 1.10}) == pytest.approx(1.25 / 1.10)
    p = position_size(EURGBP, 0.8500, 0.8470, 70, "USD", {"GBPUSD": 1.25})
    assert p.loss_per_lot == pytest.approx(300 * 1.25)


def test_missing_conversion_raises_instead_of_guessing():
    with pytest.raises(ConversionError):
        position_size(USDJPY, 150, 149.7, 70, "USD", {})


def test_contract_size_changes_lot_for_indices():
    a = position_size(NAS_1, 20000, 19950, 70, "USD", {})
    b = position_size(NAS_10, 20000, 19950, 70, "USD", {})
    assert a.lots == 1.4 and b.lots == 0.1


def test_commission_included():
    spec = InstrumentSpec("EURUSD", 100_000, 0.00001, 0.0001, "USD", commission_per_lot=7.0)
    p = position_size(spec, 1.1, 1.098, 70, "USD", {})
    assert p.lots == 0.33  # 70 / 207 = 0.338
    assert p.risk_amount <= 70


def test_below_min_lot_warns_and_returns_zero():
    p = position_size(XAUUSD, 3900, 3800, 70, "USD", {})
    assert p.lots == 0 and p.warnings


def test_invalid_stop():
    with pytest.raises(ValueError):
        position_size(EURUSD, 1.1, 1.1, 70, "USD", {})


def test_limits_block_and_warn():
    s = RiskSettings(max_trades_per_day=6, max_open_trades=2, max_daily_loss=200)
    r = check_limits(s, "EURUSD", Direction.BUY, 70, [], trades_today=6, realized_pnl_today=0)
    assert not r.allowed
    r = check_limits(s, "EURUSD", Direction.BUY, 70, [], trades_today=0, realized_pnl_today=-200)
    assert not r.allowed
    opens = [OpenPosition("GBPUSD", Direction.BUY, 70)]
    r = check_limits(s, "EURUSD", Direction.BUY, 70, opens, 1, 0, {("GBPUSD", "EURUSD"): 0.85})
    assert r.allowed and any("ارتباط" in w for w in r.warnings)
    # opposite directions on positively correlated pairs hedge each other -> no warning
    r = check_limits(s, "EURUSD", Direction.SELL, 70, opens, 1, 0, {("GBPUSD", "EURUSD"): 0.85})
    assert not any("ارتباط" in w for w in r.warnings)
