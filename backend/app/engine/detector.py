"""Opportunity detection: multi-timeframe analysis -> scored trade cards.

Strategy (rule-based, testable):
  1. Higher-timeframe bias from market structure on every TF above the setup TF.
  2. On the setup TF, find a fresh demand (BUY) / supply (SELL) zone — Order Block and/or
     Fair Value Gap — in the bias direction.
  3. Entry at the zone's proximal edge, stop beyond the distal edge + ATR buffer.
  4. Targets = opposing liquidity / swing levels; R-multiple fallbacks are labelled as such.
  5. CONFIRMED only after price has reacted from the zone AND a lower-timeframe CHoCH/BOS
     in the trade direction printed after the touch. An indicator crossover alone never
     produces an entry.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import numpy as np

from . import indicators as ind
from . import trend_targets as tt
from .levels import Level, fibonacci, previous_range_levels, sr_levels
from .liquidity import LiquidityPool, Sweep, detect_sweeps, liquidity_pools
from .models import (Candles, Direction, Opportunity, ScoreBreakdown, SignalStatus, Timeframe,
                     Trend)
from .news import EconomicEvent, NewsAssessment, assess
from .sessions import AsianRange, asian_range, kill_zone, near_round, round_levels, session_name
from .structure import StructureResult, analyze_structure, premium_discount
from .zones import Zone, fair_value_gaps, order_blocks, tag_confluence

HTF_WEIGHTS = {Timeframe.MN: 1, Timeframe.W1: 2, Timeframe.D1: 3, Timeframe.H4: 3,
               Timeframe.H1: 2, Timeframe.M30: 1, Timeframe.M15: 1}
MIN_BARS = 60

# Registered named strategies. A strategy is addable by registering a key here and a
# generator in analyze_asset - no other rework. Keys are stable: they prefix setup_keys
# and appear in API payloads; display names come from settings, never from this table.
STRATEGY_REGISTRY: dict[str, str] = {
    "trend_targets": "ATR-smoothed trend bands; entry on confirmed band crossover, opposite band stop, three fixed ATR-multiple targets",
    "smc_zones": "market-structure zones (order blocks / fair value gaps) with liquidity targets",
}


@dataclass
class DetectorConfig:
    swing_k: int = 3
    min_rr_tp2: float = 1.5
    min_score_actionable: float = 60.0
    expiry_bars: int = 24
    sl_atr_buffer: float = 0.25
    min_stop_atr: float = 0.6          # stops tighter than this are inside normal noise
    far_tp1_r: float = 3.0             # if the first liquidity target is further, add a 1.5R partial
    pending_distance_atr: float = 2.5
    news_before_min: int = 30
    news_after_min: int = 30
    # pluggable named strategies ("methods"): which signal engines produce opportunities
    strategies: tuple[str, ...] = ("trend_targets",)
    trend_length: int = 10          # trend_targets: band SMA length
    set_targets: int = 0            # trend_targets: target spacing offset


@dataclass
class MarketContext:
    """Cross-asset / macro context supplied by the services layer (all optional)."""
    dollar: Any = None                 # dxy.DollarState
    macro: dict[str, Any] | None = None  # {"bias": {"XAUUSD": "BUY"|"SELL"|None}, "notes": {...}}

    def macro_bias(self, symbol: str):
        if not self.macro:
            return None, []
        b = (self.macro.get("bias") or {}).get(symbol)
        return (Direction(b) if b else None), list((self.macro.get("notes") or {}).get(symbol, []))


@dataclass
class TimeframeAnalysis:
    timeframe: Timeframe
    trend: Trend
    structure: StructureResult
    close: float
    ema20: float
    ema50: float
    ema200: float
    rsi: float
    macd_hist: float
    macd_hist_prev: float
    atr: float
    vwap: float | None
    premium_discount: float | None

    def summary(self) -> dict:
        lb = self.structure.last_break
        return {
            "timeframe": self.timeframe.value, "trend": self.trend.value, "close": self.close,
            "ema20": _r(self.ema20), "ema50": _r(self.ema50), "ema200": _r(self.ema200),
            "rsi": _r(self.rsi, 1), "macd_hist": _r(self.macd_hist), "atr": _r(self.atr),
            "vwap": _r(self.vwap) if self.vwap is not None else None,
            "premium_discount": _r(self.premium_discount, 2) if self.premium_discount is not None else None,
            "last_break": ({"kind": lb.kind, "direction": lb.direction.value, "level": lb.level}
                           if lb else None),
            "last_swing_high": self.structure.last_high.price if self.structure.last_high else None,
            "last_swing_low": self.structure.last_low.price if self.structure.last_low else None,
        }


def _r(x, d=6):
    return None if x is None or x != x else round(float(x), d)


@dataclass
class AssetAnalysis:
    symbol: str
    as_of: datetime
    timeframes: dict[Timeframe, TimeframeAnalysis]
    bias: Direction | None
    bias_strength: float                 # -1..1
    levels: list[Level] = field(default_factory=list)
    pools: list[LiquidityPool] = field(default_factory=list)
    zones: list[Zone] = field(default_factory=list)
    sweeps: list[Sweep] = field(default_factory=list)
    news: NewsAssessment | None = None
    opportunities: list[Opportunity] = field(default_factory=list)
    session: str = ""
    kill_zone: str | None = None
    asian: AsianRange | None = None
    round_levels: list[float] = field(default_factory=list)
    dollar: dict | None = None

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol, "as_of": self.as_of.isoformat(),
            "bias": self.bias.value if self.bias else None, "bias_strength": round(self.bias_strength, 2),
            "timeframes": {tf.value: a.summary() for tf, a in self.timeframes.items()},
            "levels": [{"price": lv.price, "kind": lv.kind, "strength": lv.strength} for lv in self.levels],
            "liquidity": [{"price": p.price, "side": p.side, "touches": p.touches} for p in self.pools],
            "zones": [{"kind": z.kind, "direction": z.direction.value, "low": z.low, "high": z.high,
                       "touched": z.touched, "tags": z.tags} for z in self.zones],
            "sweeps": [{"level": s.level, "side": s.side} for s in self.sweeps[-5:]],
            "news": ({"blackout": self.news.blackout, "notes": self.news.notes,
                      "events": [e.to_dict() for e in self.news.upcoming]} if self.news else None),
            "opportunities": [o.to_dict() for o in self.opportunities],
            "session": self.session, "kill_zone": self.kill_zone,
            "asian_range": self.asian.to_dict() if self.asian else None,
            "round_levels": self.round_levels, "dollar": self.dollar,
        }


def analyze_timeframe(tf: Timeframe, c: Candles, k: int = 3) -> TimeframeAnalysis:
    st = analyze_structure(c, k)
    e20, e50, e200 = (ind.last(ind.ema(c.close, p)) for p in (20, 50, 200))
    _, _, hist = ind.macd(c.close)
    vw = ind.session_vwap(c.time, c.high, c.low, c.close, c.volume) if tf.minutes < 1440 else np.array([])
    vwap_v = ind.last(vw) if len(vw) and not np.isnan(vw[-1]) else None
    return TimeframeAnalysis(
        timeframe=tf, trend=st.trend, structure=st, close=float(c.close[-1]),
        ema20=e20, ema50=e50, ema200=e200, rsi=ind.last(ind.rsi(c.close)),
        macd_hist=float(hist[-1]) if len(hist) else float("nan"),
        macd_hist_prev=float(hist[-2]) if len(hist) > 1 else float("nan"),
        atr=ind.last(ind.atr(c.high, c.low, c.close)),
        vwap=vwap_v, premium_discount=premium_discount(c, st),
    )


def _bias(analyses: dict[Timeframe, TimeframeAnalysis], setup: Timeframe) -> tuple[Direction | None, float, float, float]:
    """Weighted structure vote of every TF above the setup TF.
    Returns (direction, strength -1..1, agree_weight_for_dir, total_weight)."""
    total = up = down = 0.0
    for tf, a in analyses.items():
        if tf.minutes <= setup.minutes:
            continue
        w = HTF_WEIGHTS.get(tf, 1)
        total += w
        if a.trend is Trend.UP:
            up += w
        elif a.trend is Trend.DOWN:
            down += w
    if total == 0:
        return None, 0.0, 0.0, 0.0
    strength = (up - down) / total
    if strength > 0.15:
        return Direction.BUY, strength, up, total
    if strength < -0.15:
        return Direction.SELL, strength, down, total
    return None, strength, 0.0, total


def _lower_tf(tf: Timeframe, available) -> Timeframe | None:
    order = Timeframe.ordered()
    for t in order[order.index(tf) + 1:]:
        if t in available:
            return t
    return None


def analyze_asset(symbol: str, data: dict[Timeframe, Candles], setup_tfs: list[Timeframe],
                  events: list[EconomicEvent], now: datetime, cfg: DetectorConfig | None = None,
                  data_source: str = "", context: MarketContext | None = None) -> AssetAnalysis:
    cfg = cfg or DetectorConfig()
    ctx = context or MarketContext()
    usable = {tf: c for tf, c in data.items() if len(c) >= MIN_BARS}
    analyses = {tf: analyze_timeframe(tf, c, cfg.swing_k) for tf, c in usable.items()}
    news = assess(symbol, events, now, cfg.news_before_min, cfg.news_after_min)
    as_of = max((c.last_time() for c in usable.values()), default=now)
    first_setup = next((t for t in setup_tfs if t in usable), None)
    bias, strength, _, _ = _bias(analyses, first_setup) if first_setup else (None, 0.0, 0, 0)
    result = AssetAnalysis(symbol, as_of, analyses, bias, strength, news=news)
    result.session, result.kill_zone = session_name(now), kill_zone(now)
    intraday = [tf for tf in (Timeframe.M15, Timeframe.M30, Timeframe.H1, Timeframe.M5) if tf in usable]
    if intraday:
        result.asian = asian_range(usable[intraday[0]], now)
    if usable:
        last_close = float(next(iter(usable.values())).close[-1])
        result.round_levels = round_levels(last_close)
    if ctx.dollar is not None:
        result.dollar = ctx.dollar.to_dict()

    # report-level context from the main setup TF
    if first_setup:
        c = usable[first_setup]
        a = analyses[first_setup]
        result.levels = sr_levels(c, a.structure.swings[-30:], a.atr)
        result.levels += previous_range_levels(usable.get(Timeframe.D1), usable.get(Timeframe.W1))
        if bias:
            result.levels += fibonacci(a.structure, bias is Direction.BUY)
        result.pools = liquidity_pools(c, a.structure.swings[-40:], a.atr)
        result.sweeps = detect_sweeps(c, a.structure.swings)

    seen: set[str] = set()
    trend_results: dict[Timeframe, tt.TrendResult] = {}
    if "trend_targets" in cfg.strategies:
        ttc = tt.TrendTargetsConfig(trend_length=cfg.trend_length, set_targets=cfg.set_targets)
        trend_results = {tf: tt.compute(c, ttc) for tf, c in usable.items()}
        for tf in setup_tfs:
            if tf not in usable:
                continue
            opp = _build_trend(symbol, tf, usable, analyses, trend_results, news, now, cfg,
                               data_source, ctx=ctx, extras=result)
            if opp and opp.setup_key not in seen:
                seen.add(opp.setup_key)
                result.opportunities.append(opp)
    if "smc_zones" in cfg.strategies:
        for tf in setup_tfs:
            if tf not in usable:
                continue
            b, s, agree, total = _bias(analyses, tf)
            directions = [b] if b else [Direction.BUY, Direction.SELL]
            for d in directions:
                opp = _build(symbol, tf, d, usable, analyses, agree if b else 0.0, total, news, now, cfg,
                             data_source, aligned=b is not None, ctx=ctx, extras=result)
                if opp and opp.setup_key not in seen:
                    seen.add(opp.setup_key)
                    result.opportunities.append(opp)
                if tf == first_setup:
                    zs = _zones(usable[tf], analyses[tf], d)
                    result.zones += zs[:3]
    result.opportunities.sort(key=lambda o: o.score.total, reverse=True)
    return result


def _zones(c: Candles, a: TimeframeAnalysis, d: Direction) -> list[Zone]:
    fvgs = fair_value_gaps(c, min_size=a.atr * 0.1 if a.atr == a.atr else 0.0)
    obs = order_blocks(c, a.structure.breaks[-12:])
    tag_confluence(obs, fvgs)
    price = float(c.close[-1])
    zs = [z for z in obs + fvgs if z.direction is d]
    if d is Direction.BUY:
        zs = [z for z in zs if z.low < price]
        zs.sort(key=lambda z: (price - z.high if z.high < price else 0.0))
    else:
        zs = [z for z in zs if z.high > price]
        zs.sort(key=lambda z: (z.low - price if z.low > price else 0.0))
    # prefer confluence among the nearest few
    near = zs[:4]
    near.sort(key=lambda z: (0 if (z.kind == "OB" and "FVG" in z.tags) else 1 if z.kind == "OB" else 2))
    return near + zs[4:]



def _build_trend(symbol: str, tf: Timeframe, data: dict[Timeframe, Candles],
                 analyses: dict[Timeframe, TimeframeAnalysis],
                 trend: dict[Timeframe, tt.TrendResult], news: NewsAssessment, now: datetime,
                 cfg: DetectorConfig, source: str, ctx: MarketContext | None = None,
                 extras: AssetAnalysis | None = None) -> Opportunity | None:
    """Opportunity from the trend-targets strategy: the latest band-crossover signal on
    this timeframe, while it is still live (not stopped, targets not exhausted) and fresh."""
    ctx = ctx or MarketContext()
    c = data[tf]
    a = analyses[tf]
    res = trend.get(tf)
    if res is None:
        return None
    sig = res.last_signal
    if sig is None or not sig.live:
        return None
    if sig.age_bars > cfg.expiry_bars:
        return None
    d = sig.direction
    sign = d.sign
    entry, stop, targets = sig.entry, sig.stop, list(sig.targets)
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    price = float(c.close[-1])
    atr = a.atr if a.atr == a.atr and a.atr > 0 else sig.atr_value
    rr = [round(abs(t - entry) / risk, 2) for t in targets]

    score = ScoreBreakdown()
    reasons: list[str] = []
    dir_ar = "شراء" if d is Direction.BUY else "بيع"
    trend_ar = "صاعد" if d is Direction.BUY else "هابط"
    reasons.append(f"إشارة {dir_ar} من محرك الاتجاه على {tf.value}: إغلاق مؤكد "
                   f"{'فوق' if d is Direction.BUY else 'تحت'} نطاق الاتجاه عند {entry:g}")
    ordinals = ["الأول", "الثاني", "الثالث"]
    for k, hit in enumerate(sig.targets_hit):
        if hit:
            reasons.append(f"الهدف {ordinals[k]} تحقق ✔")

    # 1. MTF alignment (25): higher timeframes voting with the trade; each TF votes with
    #    its own trend-band direction when defined, else its market-structure trend.
    total = agree = oppose = 0.0
    agreeing: list[str] = []
    for t, x in analyses.items():
        if t.minutes <= tf.minutes:
            continue
        w = HTF_WEIGHTS.get(t, 1)
        total += w
        tr = trend.get(t)
        tf_trend = (Trend.UP if tr.trend else Trend.DOWN) if tr and tr.trend is not None else x.trend
        if tf_trend.agrees(d):
            agree += w
            agreeing.append(t.value)
        elif tf_trend.agrees(d.opposite):
            oppose += w
    if total > 0:
        score.mtf_alignment = max(0.0, (agree - 0.5 * oppose) / total) * 25
        if agreeing:
            reasons.append(f"الاتجاه {trend_ar} على الأطر الأعلى: {', '.join(agreeing)}")
        if oppose > 0:
            score.notes.append("بعض الأطر الأعلى عكس اتجاه الإشارة")

    # 2. Structure (20)
    if a.trend.agrees(d):
        score.structure += 8
        reasons.append(f"هيكل {tf.value} {trend_ar}")
    lb = a.structure.last_break
    if lb and lb.direction is d:
        score.structure += 6 if lb.kind == "BOS" else 4
        reasons.append(f"آخر كسر هيكلي {lb.kind} باتجاه الصفقة عند {lb.level:g}")
    if sig.age_bars == 0:
        score.structure += 6
        reasons.append("الإشارة صادرة على آخر شمعة مغلقة")
    score.structure = min(score.structure, 20)

    # 3. Liquidity & location (20)
    score.liquidity_zones += 6
    sweeps = [sw for sw in detect_sweeps(c, a.structure.swings) if sw.implies is d]
    if sweeps:
        score.liquidity_zones += 4
        reasons.append(f"سحب سيولة {sweeps[-1].side} عند {sweeps[-1].level:g}")
    pd_ = a.premium_discount
    if pd_ is not None and ((d is Direction.BUY and pd_ < 0.5) or (d is Direction.SELL and pd_ > 0.5)):
        score.liquidity_zones += 3
        reasons.append("السعر في منطقة " + ("خصم Discount" if d is Direction.BUY else "علاوة Premium"))
    asian = extras.asian if extras else None
    if asian and asian.implies() is d:
        score.liquidity_zones += 3
        reasons.append(f"سحب سيولة {'قاع' if d is Direction.BUY else 'قمة'} الجلسة الآسيوية ثم العودة للنطاق")
    rn = near_round(entry, atr)
    if rn is not None:
        score.liquidity_zones += 2
        reasons.append(f"الدخول قرب مستوى نفسي {rn:g}")
    score.liquidity_zones = min(score.liquidity_zones, 20)

    # 4. Indicators (15) — supportive only
    stack_ok = all(x == x for x in (a.ema20, a.ema50, a.ema200))
    if stack_ok:
        if d is Direction.BUY:
            pts = (a.ema20 > a.ema50) + (a.ema50 > a.ema200) + (price > a.ema200)
        else:
            pts = (a.ema20 < a.ema50) + (a.ema50 < a.ema200) + (price < a.ema200)
        score.indicators += pts * 5 / 3
        if pts == 3:
            reasons.append("ترتيب EMA 20/50/200 داعم")
    if a.rsi == a.rsi:
        if (d is Direction.BUY and a.rsi < 70) or (d is Direction.SELL and a.rsi > 30):
            score.indicators += 5
        else:
            score.notes.append(f"RSI متطرف ({a.rsi:.0f})")
    if a.macd_hist == a.macd_hist and a.macd_hist_prev == a.macd_hist_prev:
        if (a.macd_hist - a.macd_hist_prev) * sign > 0 or a.macd_hist * sign > 0:
            score.indicators += 5
    score.indicators = min(score.indicators, 15)

    # 5. Fundamentals (10): news risk, plus dollar & macro alignment when available
    score.notes += news.notes
    macro_dir, macro_notes = ctx.macro_bias(symbol)
    if ctx.dollar is None and macro_dir is None:
        score.fundamentals = news.score
    else:
        f = news.score * 0.5
        if ctx.dollar is not None:
            if ctx.dollar.against(symbol, d):
                score.notes.append(f"الدولار (DXY) {'صاعد' if ctx.dollar.trend == 'UP' else 'هابط'} عكس الصفقة")
            else:
                f += 3
                if ctx.dollar.trend != "FLAT":
                    reasons.append(f"مؤشر الدولار {'صاعد' if ctx.dollar.trend == 'UP' else 'هابط'} يدعم الاتجاه")
        else:
            f += 1.5
        if macro_dir is d:
            f += 2
            reasons += macro_notes[:1]
        elif macro_dir is None:
            f += 1
        else:
            score.notes += macro_notes[:1]
        score.fundamentals = 0.0 if news.blackout else min(f, 10)

    # 6. Risk/Reward (10)
    rr2 = rr[1] if len(rr) > 1 else rr[0]
    score.risk_reward = 10 if rr2 >= 3 else 7 if rr2 >= 2 else 4 if rr2 >= 1.5 else 0

    # Status: the band crossover IS the confirmation. Fresh signal -> CONFIRMED, still-live
    # older signal -> PENDING. News blackout keeps the app's safety rule: watch only.
    warnings: list[str] = []
    status = SignalStatus.CONFIRMED if sig.age_bars == 0 else SignalStatus.PENDING
    if news.blackout:
        status = SignalStatus.WATCH
        warnings.append("فترة حظر أخبار: لا تُفتح صفقات جديدة")
    if extras is not None:
        if extras.kill_zone:
            reasons.append("التوقيت داخل " + ("Kill Zone لندن" if extras.kill_zone == "LONDON_KZ" else "Kill Zone نيويورك"))
        elif extras.session in ("ASIA", "OFF_HOURS") and tf.minutes <= 60:
            warnings.append("خارج جلستي لندن ونيويورك: سيولة أقل وحركات كاذبة أكثر")

    zone = (min(entry, stop), max(entry, stop))
    key = f"{symbol}:{tf.value}:{d.value}:trend_targets:{sig.time}"
    t = cfg.set_targets
    confirm_txt = [
        "الإشارة مؤكدة على إغلاق الشمعة (لا إعادة رسم)",
        f"الدخول عند سعر إغلاق شمعة الإشارة {entry:g}",
    ]
    invalid_txt = [
        f"إغلاق {tf.value} {'تحت' if d is Direction.BUY else 'فوق'} الوقف {stop:g} قبل الدخول",
        f"وصول السعر إلى الهدف الأول {targets[0]:g} قبل الدخول",
        "ظهور إشارة معاكسة من محرك الاتجاه",
        f"انتهاء الصلاحية بعد {cfg.expiry_bars} شمعة {tf.value}",
    ]
    return Opportunity(
        symbol=symbol, direction=d, timeframe=tf, status=status, market_price=price,
        entry=float(entry), stop_loss=float(stop), take_profits=[float(x) for x in targets],
        tp_sources=[f"إغلاق الإشارة {'+' if d is Direction.BUY else '-'} ATR × {m}"
                    for m in (5 + t, 10 + 2 * t, 15 + 3 * t)],
        risk_reward=rr, score=score, reasons=reasons,
        confirmation_conditions=confirm_txt, invalidation_conditions=invalid_txt,
        issued_at=now, expires_at=now + timedelta(minutes=tf.minutes * cfg.expiry_bars),
        zone=zone, setup_key=key, data_as_of=c.last_time() or now,
        data_source=source, warnings=warnings,
        strategy="trend_targets", targets_hit=list(sig.targets_hit),
    )


def _build(symbol, tf, d: Direction, data, analyses, agree_w, total_w, news: NewsAssessment,
           now: datetime, cfg: DetectorConfig, source: str, aligned: bool,
           ctx: MarketContext | None = None, extras: AssetAnalysis | None = None) -> Opportunity | None:
    ctx = ctx or MarketContext()
    c = data[tf]
    a = analyses[tf]
    atr = a.atr
    if atr != atr or atr <= 0:
        return None
    zones = _zones(c, a, d)
    if not zones:
        return None
    zone = zones[0]
    price = float(c.close[-1])
    sign = d.sign
    proximal = zone.high if d is Direction.BUY else zone.low
    distal = zone.low if d is Direction.BUY else zone.high
    stop = distal - sign * cfg.sl_atr_buffer * atr
    # zone already broken by close -> setup invalid
    if (price - stop) * sign <= 0:
        return None
    in_zone = zone.contains(price) or (zone.touched and (price - proximal) * sign <= 0.5 * atr)
    entry = price if zone.contains(price) else proximal
    if abs(entry - stop) < cfg.min_stop_atr * atr:
        stop = entry - sign * cfg.min_stop_atr * atr
    risk = abs(entry - stop)
    if risk <= 0:
        return None

    targets, sources = _targets(c, a, d, entry, risk, cfg.far_tp1_r)
    if not targets:
        return None
    rr = [round(abs(t - entry) / risk, 2) for t in targets]

    # touched the zone and price already ran to TP1 -> trade missed, don't advertise it
    if zone.touched and (price - targets[0]) * sign >= 0:
        return None

    # lower timeframe confirmation after the zone touch
    ltf = _lower_tf(tf, data) or tf
    confirmation = _ltf_confirmation(data[ltf], analyses[ltf], d, zone, c.time[zone.index])

    score = ScoreBreakdown()
    reasons: list[str] = []
    dir_ar = "صاعد" if d is Direction.BUY else "هابط"

    # 1. MTF alignment (25)
    if total_w > 0 and aligned:
        oppose = sum(HTF_WEIGHTS.get(t, 1) for t, x in analyses.items()
                     if t.minutes > tf.minutes and x.trend.agrees(d.opposite))
        score.mtf_alignment = max(0.0, (agree_w - 0.5 * oppose) / total_w) * 25
        agreeing = [t.value for t, x in analyses.items() if t.minutes > tf.minutes and x.trend.agrees(d)]
        reasons.append(f"توافق الاتجاه {dir_ar} على: {', '.join(agreeing)}")
    else:
        score.notes.append("لا يوجد اتجاه واضح على الأطر الأعلى")

    # 2. Structure (20)
    if a.trend.agrees(d):
        score.structure += 8
        reasons.append(f"هيكل {tf.value} {dir_ar}")
    lb = a.structure.last_break
    if lb and lb.direction is d:
        score.structure += 6 if lb.kind == "BOS" else 4
        reasons.append(f"آخر كسر هيكلي {lb.kind} باتجاه الصفقة عند {lb.level:g}")
    elif lb:
        score.notes.append(f"آخر كسر هيكلي {lb.kind} عكس الاتجاه")
    if confirmation:
        score.structure += 6
        reasons.append(f"تأكيد {confirmation} على {ltf.value} بعد ملامسة المنطقة")
    score.structure = min(score.structure, 20)

    # 3. Liquidity & zones (20)
    score.liquidity_zones += 6
    zdesc = "Order Block" if zone.kind == "OB" else "Fair Value Gap"
    if zone.kind == "OB" and "FVG" in zone.tags:
        score.liquidity_zones += 4
        zdesc += " + FVG"
    if not zone.touched or confirmation:
        score.liquidity_zones += 3
    reasons.append(f"منطقة {'طلب' if d is Direction.BUY else 'عرض'} ({zdesc}) {zone.low:g} – {zone.high:g}")
    sweeps = [s for s in detect_sweeps(c, a.structure.swings) if s.implies is d]
    if sweeps:
        score.liquidity_zones += 4
        sw = sweeps[-1]
        reasons.append(f"سحب سيولة {sw.side} عند {sw.level:g}")
    pd_ = a.premium_discount
    if pd_ is not None and ((d is Direction.BUY and pd_ < 0.5) or (d is Direction.SELL and pd_ > 0.5)):
        score.liquidity_zones += 3
        reasons.append("السعر في منطقة " + ("خصم Discount" if d is Direction.BUY else "علاوة Premium"))
    asian = extras.asian if extras else None
    if asian and asian.implies() is d:
        score.liquidity_zones += 3
        reasons.append(f"سحب سيولة {'قاع' if d is Direction.BUY else 'قمة'} الجلسة الآسيوية ثم العودة للنطاق")
    rn = near_round(zone.high if d is Direction.BUY else zone.low, atr)
    if rn is not None:
        score.liquidity_zones += 2
        reasons.append(f"المنطقة تتوافق مع مستوى نفسي {rn:g}")
    score.liquidity_zones = min(score.liquidity_zones, 20)

    # 4. Indicators (15) — supportive only, never the trigger
    stack_ok = all(x == x for x in (a.ema20, a.ema50, a.ema200))
    if stack_ok:
        if d is Direction.BUY:
            pts = (a.ema20 > a.ema50) + (a.ema50 > a.ema200) + (price > a.ema200)
        else:
            pts = (a.ema20 < a.ema50) + (a.ema50 < a.ema200) + (price < a.ema200)
        score.indicators += pts * 5 / 3
        if pts == 3:
            reasons.append("ترتيب EMA 20/50/200 داعم")
    if a.rsi == a.rsi:
        if (d is Direction.BUY and a.rsi < 70) or (d is Direction.SELL and a.rsi > 30):
            score.indicators += 5
        else:
            score.notes.append(f"RSI متطرف ({a.rsi:.0f})")
    if a.macd_hist == a.macd_hist and a.macd_hist_prev == a.macd_hist_prev:
        if (a.macd_hist - a.macd_hist_prev) * sign > 0 or a.macd_hist * sign > 0:
            score.indicators += 5
    score.indicators = min(score.indicators, 15)

    # 5. Fundamentals (10): news risk, plus dollar & macro alignment when that context is available
    score.notes += news.notes
    macro_dir, macro_notes = ctx.macro_bias(symbol)
    if ctx.dollar is None and macro_dir is None:
        score.fundamentals = news.score
    else:
        f = news.score * 0.5
        if ctx.dollar is not None:
            if ctx.dollar.against(symbol, d):
                score.notes.append(f"الدولار (DXY) {'صاعد' if ctx.dollar.trend == 'UP' else 'هابط'} عكس الصفقة")
            else:
                f += 3
                if ctx.dollar.trend != "FLAT":
                    reasons.append(f"مؤشر الدولار {'صاعد' if ctx.dollar.trend == 'UP' else 'هابط'} يدعم الاتجاه")
        else:
            f += 1.5
        if macro_dir is d:
            f += 2
            reasons += macro_notes[:1]
        elif macro_dir is None:
            f += 1
        else:
            score.notes += macro_notes[:1]
        score.fundamentals = 0.0 if news.blackout else min(f, 10)

    # 6. Risk/Reward (10)
    rr2 = rr[1] if len(rr) > 1 else rr[0]
    score.risk_reward = 10 if rr2 >= 3 else 7 if rr2 >= 2 else 4 if rr2 >= 1.5 else 0

    # Status
    warnings: list[str] = []
    if zone.touched and confirmation:
        status = SignalStatus.CONFIRMED
    elif abs(price - proximal) <= cfg.pending_distance_atr * atr or in_zone:
        status = SignalStatus.PENDING
    else:
        status = SignalStatus.WATCH
    if score.total < cfg.min_score_actionable or rr2 < cfg.min_rr_tp2 or not aligned:
        status = SignalStatus.WATCH
    if news.blackout:
        status = SignalStatus.WATCH
        warnings.append("فترة حظر أخبار: لا تُفتح صفقات جديدة")
    if extras is not None:
        if extras.kill_zone:
            reasons.append("التوقيت داخل " + ("Kill Zone لندن" if extras.kill_zone == "LONDON_KZ" else "Kill Zone نيويورك"))
        elif extras.session in ("ASIA", "OFF_HOURS") and tf.minutes <= 60:
            warnings.append("خارج جلستي لندن ونيويورك: سيولة أقل وحركات كاذبة أكثر")

    zone_time = int(c.time[zone.index].astype("int64"))
    key = f"{symbol}:{tf.value}:{d.value}:{zone.kind}:{zone_time}"
    confirm_txt = [
        f"وصول السعر إلى المنطقة {zone.low:g} – {zone.high:g}",
        f"ظهور CHoCH أو BOS {dir_ar} على {ltf.value} بعد الملامسة",
        f"إغلاق شمعة {ltf.value} {'فوق' if d is Direction.BUY else 'تحت'} {proximal:g}",
    ]
    invalid_txt = [
        f"إغلاق {tf.value} {'تحت' if d is Direction.BUY else 'فوق'} {distal:g} قبل الدخول",
        f"وصول السعر إلى الهدف الأول {targets[0]:g} قبل الدخول",
        f"انتهاء الصلاحية بعد {cfg.expiry_bars} شمعة {tf.value}",
        "صدور خبر عالي التأثير على العملة المرتبطة",
    ]
    return Opportunity(
        symbol=symbol, direction=d, timeframe=tf, status=status, market_price=price,
        entry=float(entry), stop_loss=float(stop), take_profits=[float(t) for t in targets],
        tp_sources=sources, risk_reward=rr, score=score, reasons=reasons,
        confirmation_conditions=confirm_txt, invalidation_conditions=invalid_txt,
        issued_at=now, expires_at=now + timedelta(minutes=tf.minutes * cfg.expiry_bars),
        zone=(zone.low, zone.high), setup_key=key, data_as_of=c.last_time() or now,
        data_source=source, warnings=warnings,
    )


def _targets(c: Candles, a: TimeframeAnalysis, d: Direction, entry: float, risk: float,
             far_tp1_r: float = 3.0):
    """Up to three targets at opposing liquidity. A 1.5R partial is inserted when the nearest
    liquidity is far away, and labelled R-multiples fill any missing slots."""
    sign = d.sign
    pools = liquidity_pools(c, a.structure.swings, a.atr)
    side = "BSL" if d is Direction.BUY else "SSL"
    cands: list[tuple[float, str]] = []
    for p in pools:
        if p.side == side and (p.price - entry) * sign >= 0.8 * risk:
            if p.touches > 1:
                label = "سيولة قمم متساوية" if d is Direction.BUY else "سيولة قيعان متساوية"
            else:
                label = "قمة سابقة" if d is Direction.BUY else "قاع سابق"
            cands.append((p.price, label))
    cands.sort(key=lambda x: (x[0] - entry) * sign)
    out: list[tuple[float, str]] = []
    if cands and (cands[0][0] - entry) * sign > far_tp1_r * risk:
        out.append((entry + sign * 1.5 * risk, "جني جزئي 1.5R"))
    for price, label in cands:
        if not out or (price - out[-1][0]) * sign >= 0.5 * risk:
            out.append((price, label))
        if len(out) == 3:
            break
    for m in (1.5, 2.5, 4.0, 6.0, 8.0, 10.0):
        if len(out) >= 3:
            break
        p = entry + sign * m * risk
        if not out or (p - out[-1][0]) * sign >= 0.5 * risk:
            out.append((p, f"{m:g}R (لا توجد سيولة أوضح)"))
    return [round(p, 10) for p, _ in out[:3]], [lbl for _, lbl in out[:3]]


def _ltf_confirmation(c: Candles, a: TimeframeAnalysis, d: Direction, zone: Zone,
                      zone_created_at) -> str | None:
    """CHoCH/BOS in direction `d` on the lower TF that happened AFTER price traded into the zone."""
    after = c.time > zone_created_at
    if not after.any():
        return None
    if d is Direction.BUY:
        touch = np.where(after & (c.low <= zone.high))[0]
    else:
        touch = np.where(after & (c.high >= zone.low))[0]
    if not len(touch):
        return None
    t0 = touch[0]
    for b in reversed(a.structure.breaks):
        if b.index > t0 and b.direction is d:
            return b.kind
        if b.index <= t0:
            break
    return None
