from app.engine.models import Direction, Trend
from app.engine.structure import analyze_structure, find_swings
from tests.conftest import make_candles, zigzag


def test_uptrend_detected_with_bos(uptrend):
    st = analyze_structure(uptrend)
    assert st.trend is Trend.UP
    assert st.breaks and st.breaks[-1].direction is Direction.BUY
    assert st.breaks[-1].kind == "BOS"


def test_downtrend_detected(downtrend):
    st = analyze_structure(downtrend)
    assert st.trend is Trend.DOWN
    assert st.breaks[-1].direction is Direction.SELL


def test_choch_on_reversal():
    path = zigzag([(8, 6), (5, -3)] * 6 + [(10, -25), (5, 4), (8, -10)])
    st = analyze_structure(make_candles(path, wick=0.1))
    kinds = [(b.kind, b.direction) for b in st.breaks]
    assert ("CHoCH", Direction.SELL) in kinds
    assert st.trend is Trend.DOWN


def test_swings_only_known_after_k_bars(uptrend):
    for s in find_swings(uptrend, k=3):
        assert s.confirmed_at == s.index + 3


def test_breaks_are_causal(uptrend):
    full = analyze_structure(uptrend).breaks
    for cut in (60, 90, 120):
        part = analyze_structure(uptrend.slice(cut)).breaks
        assert part == [b for b in full if b.index < cut]
