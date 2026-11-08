import pytest

from app.engine.models import Direction, SignalStatus
from app.engine.tracker import Costs, ManagementPlan, TrackState, step

PLAN = ManagementPlan()
NOCOST = Costs()


def buy():
    return TrackState(Direction.BUY, entry=100, stop=99, targets=[101, 102, 104], expires_at=10_000)


def kinds(evs):
    return [e.kind for e in evs]


def test_full_buy_run_all_targets():
    s = buy()
    assert kinds(step(s, 1, 100.5, 100.6, 99.9, 100.2, PLAN, NOCOST)) == ["FILLED"]
    assert kinds(step(s, 2, 100.2, 101.2, 100.1, 101.1, PLAN, NOCOST)) == ["TP1"]
    assert kinds(step(s, 3, 101.1, 104.5, 101.0, 104.2, PLAN, NOCOST)) == ["TP2", "TP3"]
    assert s.status is SignalStatus.CLOSED
    assert s.realized_r == pytest.approx(0.5 * 1 + 0.3 * 2 + 0.2 * 4)


def test_stop_before_target_in_same_candle_is_conservative():
    s = buy()
    step(s, 1, 100.5, 100.6, 99.9, 100.2, PLAN, NOCOST)
    evs = step(s, 2, 100.2, 101.5, 98.9, 100.0, PLAN, NOCOST)
    assert kinds(evs) == ["STOP"] and s.realized_r == pytest.approx(-1)


def test_breakeven_after_tp1():
    s = buy()
    step(s, 1, 100.5, 100.6, 99.9, 100.2, PLAN, NOCOST)
    step(s, 2, 100.2, 101.2, 100.1, 101.1, PLAN, NOCOST)
    evs = step(s, 3, 101.0, 101.05, 99.5, 99.8, PLAN, NOCOST)
    assert kinds(evs) == ["BREAKEVEN"]
    assert s.realized_r == pytest.approx(0.5)


def test_spread_prevents_fill_when_only_bid_touches():
    s = buy()
    # bid low 99.99 -> ask low 100.04 > entry 100 : no fill
    evs = step(s, 1, 100.5, 100.6, 99.99, 100.3, PLAN, Costs(spread=0.05))
    assert "FILLED" not in kinds(evs)


def test_costs_reduce_r():
    a, b = buy(), buy()
    costs = Costs(spread=0.0, slippage=0.05, commission_r=0.07)
    for s, c in ((a, NOCOST), (b, costs)):
        step(s, 1, 100.5, 100.6, 99.8, 100.2, PLAN, c)
        step(s, 2, 100.2, 100.3, 98.5, 98.6, PLAN, c)
    assert a.realized_r == pytest.approx(-1)
    assert b.realized_r < a.realized_r - 0.1


def test_cancel_if_tp1_reached_before_fill():
    s = buy()
    evs = step(s, 1, 100.5, 101.5, 100.2, 101.2, PLAN, NOCOST)
    assert kinds(evs) == ["CANCELLED"]


def test_gap_through_buy_limit_fills_at_open_price():
    s = buy()
    evs = step(s, 1, 99.6, 99.7, 99.4, 99.5, PLAN, NOCOST)
    assert kinds(evs) == ["FILLED"]
    assert s.entry == pytest.approx(99.6)   # filled at the (better) open, stop unchanged
    assert s.stop == 99


def test_expiry():
    s = buy()
    assert kinds(step(s, 10_000, 105, 105, 104, 104, PLAN, NOCOST)) == ["EXPIRED"]


def test_sell_mirror_with_spread_on_exit():
    s = TrackState(Direction.SELL, 100, 101, [99, 98, 96], 10_000)
    step(s, 1, 99.5, 100.1, 99.4, 99.8, PLAN, Costs(spread=0.1))
    assert s.status is SignalStatus.ACTIVE
    # bid high 100.92 -> ask high 101.02 >= stop 101 -> stopped
    evs = step(s, 2, 99.8, 100.92, 99.7, 100.5, PLAN, Costs(spread=0.1))
    assert kinds(evs) == ["STOP"]


def test_no_duplicate_near_stop_events():
    s = buy()
    step(s, 1, 100.5, 100.6, 99.9, 100.2, PLAN, NOCOST)
    e1 = step(s, 2, 100.1, 100.2, 99.15, 99.1 + 0.05, PLAN, NOCOST)
    e2 = step(s, 3, 99.15, 99.2, 99.1, 99.15, PLAN, NOCOST)
    assert kinds(e1).count("NEAR_STOP") == 1 and "NEAR_STOP" not in kinds(e2)
