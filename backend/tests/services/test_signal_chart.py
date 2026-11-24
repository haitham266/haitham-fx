"""TEST DATA ONLY: chart snapshots must retain the original analysis and levels."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import json
import pytest
from app.engine import trend_targets as tt
from app.engine.models import Opportunity, ScoreBreakdown, SignalStatus, Timeframe, Direction
from app.services.signal_chart import snapshot
from app.services import scanner
from app.db import repo
from tests.dbutil import new_db
from tests.engine.test_trend_targets import dataset

NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)

def fixture():
    c = dataset(n=1000)
    result = tt.compute(c)
    sig = result.signals[-1]
    opp = Opportunity("XAUUSD", sig.direction, Timeframe.H1, SignalStatus.CONFIRMED,
        float(c.close[-1]), sig.entry, sig.stop, list(sig.targets), ["a", "b", "c"], [1,2,3],
        ScoreBreakdown(20,15,15,10,8,7), ["r"], ["c"], ["i"], NOW, NOW+timedelta(hours=24),
        (min(sig.entry,sig.stop),max(sig.entry,sig.stop)),
        f"XAUUSD:H1:{sig.direction.value}:trend_targets:{sig.time}", NOW,
        data_source="TEST FIXTURE", strategy="trend_targets")
    cfg = SimpleNamespace(trend_length=10, set_targets=0)
    return c, result, sig, opp, cfg

def test_snapshot_matches_engine_and_timestamp():
    c,res,sig,o,cfg=fixture()
    snap=snapshot(o,c,cfg,stale=True)
    assert snap['signal_time']==sig.time and snap['stale']
    assert snap['signal_time'] != int(o.issued_at.timestamp())
    bars={b['t']:b for b in snap['candles']}
    assert sig.time in bars
    for i,t in enumerate(c.time):
        b=bars.get(int(t.astype('int64')))
        if b is not None and res.trend_path[i] is not None:
            assert b['band']==pytest.approx(res.lower_path[i] if res.trend_path[i] else res.upper_path[i])
    json.dumps(snap,allow_nan=False)
    assert any(m['t']==sig.time and m['direction']==o.direction.value for m in snap['markers'])

def test_store_freezes_snapshot_and_levels_on_rescan():
    c,res,sig,o,cfg=fixture();db=new_db();settings=repo.get_settings(db)
    summary=scanner.ScanSummary(NOW)
    scanner._store(db,o,settings,summary,candles=c,cfg=cfg)
    old=repo.get_signal_by_key(db,o.setup_key)
    assert old['payload']['chart_snapshot']['signal_time']==sig.time
    o.entry+=10;o.stop_loss+=10;o.take_profits=[x+10 for x in o.take_profits]
    scanner._store(db,o,settings,summary,candles=c,cfg=cfg,stale=True)
    new=repo.get_signal_by_key(db,o.setup_key)
    assert new['payload']['chart_snapshot']==old['payload']['chart_snapshot']
    assert (new['entry'],new['stop_loss'],new['tp1'])==(old['entry'],old['stop_loss'],old['tp1'])

def test_old_signal_not_backfilled():
    c,res,sig,o,cfg=fixture();db=new_db();repo.insert_signal(db,o)
    scanner._store(db,o,repo.get_settings(db),scanner.ScanSummary(NOW),candles=c,cfg=cfg)
    assert 'chart_snapshot' not in repo.get_signal_by_key(db,o.setup_key)['payload']

def test_missing_signal_and_other_method_have_no_fake_snapshot():
    c,res,sig,o,cfg=fixture()
    o.setup_key='unmatched';assert snapshot(o,c,cfg) is None
    o.strategy='smc_zones';assert snapshot(o,c,cfg) is None
