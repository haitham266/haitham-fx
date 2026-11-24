"""Fidelity harness: proves the Python trend-band engine reproduces the chart
indicator's confirmed signals exactly, and quantifies every ambiguous behavior.

Runs three checks over several synthetic OHLC regimes:

  1. EXACTNESS - the production engine vs an independent, line-by-line reference
     implementation of the same math, on identical series. Every signal must match:
     bar index, direction, entry, stop, all three targets, and per-bar trend state.
     Acceptance bar: 100%.

  2. AMBIGUITY VARIANTS - behaviors that the concept does not fully pin down.
     Each variant is measured as a signal-mismatch rate against the production
     choices, so the impact of each choice is visible instead of guessed:
       a) ATR smoothing: Wilder RMA (production, matches TradingView's ta.atr)
          vs plain SMA of true range.
       b) ATR seeding depth: RMA is recursive, so its value depends on ALL history
          since the seed. The app fetches a bounded window (500 bars) while a chart
          carries deeper history. Measured: signals computed on a 500-bar tail vs
          the full series, compared on the bars where both are defined.
       c) Hit timing: levels evaluated from the bar AFTER the signal (production)
          vs including the signal bar itself.

Usage:  python3 scripts/fidelity_check.py        (exit 1 if exactness < 100%)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.models import Candles, Direction  # noqa: E402
from app.engine.trend_targets import TrendTargetsConfig, compute  # noqa: E402

T0 = 1_700_000_000 - (1_700_000_000 % 3600)


# ------------------------------------------------------------------ test data
def make(closes, wick=0.5, seed=1) -> Candles:
    rng = np.random.default_rng(seed)
    closes = np.asarray(closes, float)
    opens = np.concatenate([[closes[0]], closes[:-1]])
    hi = np.maximum(opens, closes) + rng.uniform(0, wick, len(closes))
    lo = np.minimum(opens, closes) - rng.uniform(0, wick, len(closes))
    return Candles.from_rows([(T0 + i * 3600, opens[i], hi[i], lo[i], closes[i], 1.0)
                              for i in range(len(closes))])


def regimes() -> dict[str, Candles]:
    out = {}
    n = 2400
    for seed in range(4):
        rng = np.random.default_rng(100 + seed)
        out[f"trending#{seed}"] = make(200 + np.cumsum(0.03 + rng.normal(0, 0.9, n)), seed=seed)
        out[f"ranging#{seed}"] = make(200 + 6 * np.sin(np.arange(n) / 40)
                                      + np.cumsum(rng.normal(0, 0.5, n)) * 0.2, seed=seed)
        out[f"volatile#{seed}"] = make(200 + np.cumsum(0.01 + rng.normal(0, 3.0, n)), wick=1.5, seed=seed)
    return out


# ------------------------------------------------------------------ independent reference
def reference(c: Candles, length: int = 10, t: int = 0, atr_mode: str = "rma",
              hits_from_signal_bar: bool = False):
    """Line-by-line reimplementation sharing no code with the engine."""
    n = len(c)
    h, l, cl = (np.asarray(x, float) for x in (c.high, c.low, c.close))
    tr = np.empty(n)
    tr[0] = h[0] - l[0]
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - cl[i - 1]), abs(l[i] - cl[i - 1]))
    atr = np.full(n, np.nan)
    if atr_mode == "rma":
        if n >= 200:
            atr[199] = tr[:200].mean()
            for i in range(200, n):
                atr[i] = (atr[i - 1] * 199 + tr[i]) / 200
    else:  # sma of true range
        for i in range(199, n):
            atr[i] = tr[i - 199:i + 1].mean()
    half = np.full(n, np.nan)
    for i in range(n):
        win = atr[max(0, i - 199):i + 1]
        if len(win) == 200 and not np.isnan(win).any():
            half[i] = win.mean() * 0.8
    up_band = np.array([h[max(0, i - length + 1):i + 1].mean() + half[i]
                        if i >= length - 1 and half[i] == half[i] else np.nan for i in range(n)])
    dn_band = np.array([l[max(0, i - length + 1):i + 1].mean() - half[i]
                        if i >= length - 1 and half[i] == half[i] else np.nan for i in range(n)])
    trend = np.full(n, -1, dtype=int)  # -1 none, 1 up, 0 down
    cur = -1
    signals = []
    for i in range(n):
        if i > 0 and up_band[i] == up_band[i] and up_band[i - 1] == up_band[i - 1]:
            if cl[i] > up_band[i] and cl[i - 1] <= up_band[i - 1]:
                if cur == 0:
                    signals.append({"i": i, "up": True})
                cur = 1
            elif cl[i] < dn_band[i] and cl[i - 1] >= dn_band[i - 1]:
                if cur == 1:
                    signals.append({"i": i, "up": False})
                cur = 0
        trend[i] = cur
    for k, s in enumerate(signals):
        i = s["i"]
        m = half[i] * (1 if s["up"] else -1)
        s.update(entry=cl[i], stop=dn_band[i] if s["up"] else up_band[i],
                 targets=[cl[i] + m * (5 + t), cl[i] + m * (10 + 2 * t), cl[i] + m * (15 + 3 * t)],
                 hits=[False] * 3, stop_hit=False)
        end = signals[k + 1]["i"] if k + 1 < len(signals) else n
        for j in range(i if hits_from_signal_bar else i + 1, end):
            for q in range(3):
                if not s["hits"][q] and l[j] <= s["targets"][q] <= h[j]:
                    s["hits"][q] = True
            if not s["stop_hit"] and l[j] <= s["stop"] <= h[j]:
                s["stop_hit"] = True
    return {"trend": trend, "signals": signals}


def production(c: Candles):
    res = compute(c, TrendTargetsConfig())
    trend = np.array([-1 if t is None else (1 if t else 0) for t in res.trend_path], dtype=int)
    return {"trend": trend, "signals": [
        {"i": s.index, "up": s.direction is Direction.BUY, "entry": s.entry, "stop": s.stop,
         "targets": list(s.targets), "hits": list(s.targets_hit), "stop_hit": s.stop_hit}
        for s in res.signals]}


# ------------------------------------------------------------------ comparison
def compare(a, b, label: str, tol: float = 1e-9, check_levels: bool = True) -> tuple[int, int]:
    """Returns (matched, total). Compares signal identity and, optionally, levels."""
    total = max(len(a["signals"]), len(b["signals"]))
    matched = 0
    for x, y in zip(a["signals"], b["signals"]):
        ok = x["i"] == y["i"] and x["up"] == y["up"]
        if ok and check_levels:
            ok = (abs(x["entry"] - y["entry"]) <= tol and abs(x["stop"] - y["stop"]) <= tol
                  and all(abs(p - q) <= tol for p, q in zip(x["targets"], y["targets"]))
                  and x["hits"] == y["hits"] and x["stop_hit"] == y["stop_hit"])
        matched += ok
    if len(a["signals"]) != len(b["signals"]):
        print(f"    [{label}] signal COUNT differs: {len(a['signals'])} vs {len(b['signals'])}")
    return matched, total


def main() -> int:
    data = regimes()
    print("=" * 72)
    print("CHECK 1 - exactness: production engine vs independent reference (bar by bar)")
    print("=" * 72)
    all_ok = True
    for name, c in data.items():
        p, r = production(c), reference(c)
        m, tot = compare(p, r, name)
        trend_match = bool((p["trend"] == r["trend"]).all())
        rate = 100.0 * m / tot if tot else 100.0
        print(f"  {name:16s} signals {m}/{tot} ({rate:6.2f}%)   trend-state match: {trend_match}")
        all_ok &= (m == tot) and trend_match
    print(f"  => exactness {'PASS (100%)' if all_ok else 'FAIL'}")

    print()
    print("=" * 72)
    print("CHECK 2 - ambiguity variants (mismatch vs production choices, levels ignored)")
    print("=" * 72)
    for name, c in data.items():
        base = reference(c)
        v_atr = reference(c, atr_mode="sma")
        m1, t1 = compare(base, v_atr, name, check_levels=False)
        # variant b: truncated history (RMA is recursive, so the seed depth matters).
        # For each fetch window, compare only RECENT signals (last 100 bars of the
        # window) against the full-history reference - those are what the app shows.
        win_rates = []
        for w in (500, 1000, 2000):
            tail = c.slice(len(c), len(c) - w)
            v_tail = reference(tail)
            ref_recent = [s for s in base["signals"] if s["i"] >= len(c) - 100]
            got_recent = [s for s in v_tail["signals"] if s["i"] >= w - 100]
            m2 = sum(1 for x, y in zip(ref_recent, got_recent)
                     if x["i"] - (len(c) - w) == y["i"] and x["up"] == y["up"])
            win_rates.append(f"{w}b:{m2}/{max(len(ref_recent), len(got_recent))}")
        v_hit = reference(c, hits_from_signal_bar=True)
        hit_diff = sum(1 for x, y in zip(base["signals"], v_hit["signals"])
                       if x["hits"] != y["hits"] or x["stop_hit"] != y["stop_hit"])
        print(f"  {name:16s} SMA-ATR {m1}/{t1} | recent-signal match by window "
              f"{' '.join(win_rates)} | hit-timing variant changes {hit_diff}/{len(base['signals'])}")
    print("  note: production uses Wilder RMA (TradingView ta.atr semantics) and hit")
    print("  evaluation from the bar after the signal; fetch window sized per CHECK 2.")

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
