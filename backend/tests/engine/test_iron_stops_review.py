import unittest
from dataclasses import replace
from datetime import date, timedelta
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / 'app' / 'engine'))
from app.engine.iron_stops import *


def fixture():
    at = slot(date(2026, 11, 24))
    bars = tuple(Bar(at-timedelta(minutes=30*i), 100, 102, 98, 100) for i in range(11, 0, -1))
    return Snapshot(at, at.date(), 0, 100, 100, 100.1, at, at-timedelta(minutes=15), -1, -2, 99, bars)


class IronTests(unittest.TestCase):
    def test_fixed_daily_slot(self):
        self.assertEqual(slot(date(2026,11,24)).isoformat(), '2026-11-24T04:00:00+00:00')

    def test_slot_halfhour_for_leap_and_year_boundaries(self):
        for day in (date(2028,2,29), date(2026,12,31), date(2027,1,1)):
            self.assertIn(slot(day).minute, (0,30))
            self.assertEqual(slot(day).date(), day)

    def test_direction_priorities(self):
        for inputs, expected in [((-1,-2,99,100),('BUY','macd_sar')),
                                 ((1,2,101,100),('SELL','macd_sar')),
                                 ((-1,-2,101,100),('BUY','macd')),
                                 ((1,2,99,100),('SELL','macd')),
                                 ((0,0,101,100),('SELL','sar')),
                                 ((0,0,99,100),('BUY','sar')),
                                 ((0,0,100,100),('BUY','default_buy'))]:
            self.assertEqual(choose_direction(*inputs),expected)

    def test_one_target_reference_range(self):
        r = evaluate(fixture(),ReviewState())
        self.assertEqual(r['state'],'signal_emitted')
        sig=r['signal']
        self.assertEqual(sig['range_mean'],4)
        self.assertEqual(sig['stop_loss'],84)
        self.assertEqual(len(sig['take_profits']),1)
        self.assertEqual(len(sig['targets_hit']),1)
        self.assertEqual(sig['direction_source'],'macd_sar')

    def test_sell(self):
        r=evaluate(replace(fixture(),macd=1,macd_signal=2,sar=101),ReviewState())['signal']
        self.assertEqual(r['direction'],'SELL')
        self.assertEqual(r['stop_loss'],116)
        self.assertLess(r['take_profits'][0],r['entry'])

    def test_default_buy_warning(self):
        sig=evaluate(replace(fixture(),macd=0,macd_signal=0,sar=100),ReviewState())['signal']
        self.assertTrue(sig['is_default_buy'])
        self.assertTrue(any('Default BUY' in w for w in sig['warnings']))

    def test_dedup_freezes_first_prices(self):
        state=ReviewState(); s=fixture(); first=evaluate(s,state)
        self.assertIs(evaluate(replace(s,ask=101,now=s.now+timedelta(minutes=5)),state),first)

    def test_missing_data_not_retried(self):
        state=ReviewState(); s=fixture()
        first=evaluate(replace(s,bid=None),state)
        self.assertEqual(first['state'],'data_unavailable')
        self.assertIs(evaluate(s,state),first)

    def test_waiting_then_emit(self):
        s=fixture(); state=ReviewState()
        self.assertEqual(evaluate(replace(s,now=s.now-timedelta(minutes=30)),state)['state'],'waiting_for_slot')
        self.assertEqual(evaluate(s,state)['state'],'signal_emitted')

    def test_missed_no_backfill(self):
        s=fixture()
        self.assertEqual(evaluate(replace(s,now=s.now+timedelta(minutes=15)),ReviewState())['state'],'missed_slot')

    def test_quarter_hour_rounding_misses_after_seven_half_minutes(self):
        s=fixture(); state=ReviewState(first_clock=False)
        r=evaluate(replace(s,now=s.now+timedelta(minutes=8)),state)
        self.assertEqual(r['state'],'missed_slot')

    def test_stale_quote(self):
        s=fixture()
        self.assertEqual(evaluate(replace(s,quote_at=s.now-timedelta(seconds=61)),ReviewState())['state'],'data_unavailable')

    def test_no_forming_or_misaligned_indicator(self):
        s=fixture()
        self.assertEqual(evaluate(replace(s,m15_at=s.now),ReviewState())['state'],'data_unavailable')

    def test_no_unvalidated_indicator_default(self):
        self.assertEqual(evaluate(replace(fixture(),macd=None),ReviewState())['state'],'data_unavailable')

    def test_zero_range_rejected(self):
        s=fixture(); bars=tuple(replace(b,high=100,low=100) for b in s.m30)
        self.assertEqual(evaluate(replace(s,m30=bars),ReviewState())['state'],'rejected_invalid_levels')

    def test_wrong_side_stop_rejected(self):
        self.assertEqual(evaluate(replace(fixture(),current_m30_open=200),ReviewState())['state'],'rejected_invalid_levels')

    def test_tp_server_date_deterministic(self):
        for d in range(1,29):
            value=tp_multiple(date(2026,11,d))
            self.assertIn(value,(1,2,3,4))
            self.assertEqual(value,tp_multiple(date(2026,11,d)))

    def test_utc_required(self):
        s=fixture()
        with self.assertRaises(ValueError): evaluate(replace(s,now=s.now.replace(tzinfo=None)),ReviewState())

    def test_m30_gap(self):
        s=fixture(); bars=list(s.m30)
        bars[0]=replace(bars[0],at=bars[0].at-timedelta(hours=4))
        self.assertEqual(evaluate(replace(s,m30=tuple(bars)),ReviewState())['state'],'blocked_gap')

    def test_minimum_rr_target_adjustment(self):
        s=fixture()
        result=evaluate(replace(s,current_m30_open=96.5),ReviewState())['signal']
        self.assertTrue(result['tp_adjusted_for_minimum_rr'])
        self.assertAlmostEqual(result['take_profits'][0],104.875)

    def test_range_excludes_most_recent_closed_bar(self):
        s=fixture(); bars=list(s.m30)
        bars[-1]=replace(bars[-1],high=1000,low=1)
        sig=evaluate(replace(s,m30=tuple(bars)),ReviewState())['signal']
        self.assertEqual(sig['range_mean'],4)

    def test_json_serializable(self):
        import json
        json.dumps(evaluate(fixture(),ReviewState()),allow_nan=False)


if __name__=='__main__': unittest.main()
