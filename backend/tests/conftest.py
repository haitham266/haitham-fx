import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.models import Candles  # noqa: E402

T0 = 1_700_000_000 - (1_700_000_000 % 3600)  # aligned to the hour


def make_candles(closes, step=3600, wick=0.3, t0=T0, seed=1):
    """Deterministic synthetic candles around a close path (TEST DATA ONLY)."""
    rng = np.random.default_rng(seed)
    closes = np.asarray(closes, float)
    opens = np.concatenate([[closes[0]], closes[:-1]])
    hi = np.maximum(opens, closes) + rng.uniform(0, wick, len(closes))
    lo = np.minimum(opens, closes) - rng.uniform(0, wick, len(closes))
    rows = [(t0 + i * step, opens[i], hi[i], lo[i], closes[i], 100.0) for i in range(len(closes))]
    return Candles.from_rows(rows)


def trend_path(n, start=100.0, drift=0.05, vol=0.6, seed=7):
    rng = np.random.default_rng(seed)
    return start + np.cumsum(drift + rng.normal(0, vol, n))


def zigzag(legs, start=100.0):
    """legs: list of (bars, delta) straight-line segments."""
    out = [start]
    for bars, delta in legs:
        for k in range(1, bars + 1):
            out.append(out[-1] + delta / bars)
    return np.array(out)


@pytest.fixture
def uptrend():
    up = [(8, 6), (5, -3)] * 12
    return make_candles(zigzag(up), wick=0.15)


@pytest.fixture
def downtrend():
    dn = [(8, -6), (5, 3)] * 12
    return make_candles(zigzag(dn, start=300), wick=0.15)
