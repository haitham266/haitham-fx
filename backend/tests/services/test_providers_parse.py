"""Parsers are tested on payloads shaped like each provider's documented responses."""
import pytest

from app.engine.models import Timeframe
from app.providers.base import ProviderError, Unsupported, drop_incomplete
from app.providers.calendar import parse_ff
from app.providers.forexcom import parse_bar_date, parse_bars
from app.providers.oanda import parse_candles
from app.providers.twelvedata import parse_time_series
from tests.conftest import T0, make_candles, trend_path


def test_oanda_parse_skips_incomplete_and_measures_spread():
    payload = {"instrument": "XAU_USD", "granularity": "H1", "candles": [
        {"complete": True, "volume": 10, "time": "1700000000.000000000",
         "bid": {"o": "1", "h": "2", "l": "0.5", "c": "1.5"}, "ask": {"o": "1.2", "h": "2.2", "l": "0.7", "c": "1.7"},
         "mid": {"o": "1.1", "h": "2.1", "l": "0.6", "c": "1.6"}},
        {"complete": True, "volume": 5, "time": "1700003600.000000000",
         "bid": {"o": "1.5", "h": "1.9", "l": "1.4", "c": "1.8"}, "ask": {"o": "1.7", "h": "2.1", "l": "1.6", "c": "2.0"},
         "mid": {"o": "1.6", "h": "2.0", "l": "1.5", "c": "1.9"}},
        {"complete": False, "volume": 1, "time": "1700007200.000000000",
         "mid": {"o": "1.9", "h": "1.9", "l": "1.9", "c": "1.9"}}]}
    c, spread = parse_candles(payload)
    assert len(c) == 2 and c.close[-1] == 1.9
    assert spread == pytest.approx(0.2)


def test_oanda_error_payload():
    with pytest.raises(ProviderError):
        parse_candles({"errorMessage": "Invalid value specified for 'instrument'"})


def test_twelvedata_parse_and_errors():
    payload = {"status": "ok", "values": [
        {"datetime": "2026-11-06 14:00:00", "open": "2", "high": "3", "low": "1.5", "close": "2.5"},
        {"datetime": "2026-11-06 13:00:00", "open": "1", "high": "2.2", "low": "0.9", "close": "2"}]}
    c = parse_time_series(payload)
    assert list(c.close) == [2.0, 2.5]
    with pytest.raises(Unsupported):
        parse_time_series({"status": "error", "code": 404, "message": "symbol not found"})
    with pytest.raises(ProviderError):
        parse_time_series({"status": "error", "code": 429, "message": "run out of API credits"})


def test_forexcom_bar_dates_and_order():
    assert parse_bar_date("/Date(1700000000000)/").timestamp() == 1700000000
    c = parse_bars({"PriceBars": [
        {"BarDate": "/Date(1700003600000)/", "Open": 2, "High": 3, "Low": 1, "Close": 2.5},
        {"BarDate": "/Date(1700000000000)/", "Open": 1, "High": 2, "Low": 0.5, "Close": 2}]})
    assert list(c.close) == [2, 2.5]


def test_calendar_parse():
    ev = parse_ff([{"title": "Non-Farm Employment Change", "country": "USD",
                    "date": "2026-11-06T08:30:00-05:00", "impact": "High", "forecast": "120K", "previous": "98K"},
                   {"title": "Bank Holiday", "country": "JPY", "date": "2026-11-03T00:00:00-05:00",
                    "impact": "Holiday"}])
    assert ev[0].impact == "HIGH" and ev[0].time.hour == 13 and ev[0].forecast == "120K"
    assert ev[1].impact == "LOW"


def test_drop_incomplete_last_candle():
    from datetime import datetime, timezone
    c = make_candles(trend_path(5), step=3600, t0=T0)
    now_mid = datetime.fromtimestamp(T0 + 4 * 3600 + 1800, tz=timezone.utc)
    assert len(drop_incomplete(c, Timeframe.H1, now_mid)) == 4
    now_after = datetime.fromtimestamp(T0 + 5 * 3600, tz=timezone.utc)
    assert len(drop_incomplete(c, Timeframe.H1, now_after)) == 5
