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


def test_current_setup_keeps_old_stopped_signal_and_all_touch_history():
    from app.services.signal_chart import current_setup
    c,res,sig,o,cfg=fixture()
    view=current_setup(c,cfg,NOW,'TEST FIXTURE')
    assert view['signal_time']==sig.time
    assert view['entry']==sig.entry and view['take_profits']==list(sig.targets)
    assert len(view['chart']['candles']) and view['chart']['available']
    # Existing setup levels and historical flags survive a rolling re-evaluation.
    view['stop_touched']=True;view['targets_touched']=[True,True,True]
    view['entry']+=.01
    updated=current_setup(c,cfg,NOW+timedelta(days=60),'TEST FIXTURE',view)
    assert updated['entry']==view['entry']
    assert updated['stop_touched'] and all(updated['targets_touched'])
    assert updated['signal_time']==sig.time # neither stop nor targets/age hide it
    assert 'status' not in updated and 'result_r' not in updated


def test_current_setup_changes_on_opposite_flip_and_never_inserts_signal():
    from app.services.signal_chart import current_setup
    c,res,sig,o,cfg=fixture()
    previous={'signal_time':res.signals[-2].time,'entry':-1,'take_profits':[-2,-3,-4],
              'stop_loss':-5,'targets_touched':[True]*3,'stop_touched':True}
    updated=current_setup(c,cfg,NOW,'TEST FIXTURE',previous)
    assert updated['signal_time']==sig.time and updated['entry']==sig.entry
    assert updated['direction']!=res.signals[-2].direction.value


def test_current_setup_no_recent_flip_retains_state_with_warning():
    from app.services.signal_chart import current_setup
    from tests.conftest import make_candles
    c,res,sig,o,cfg=fixture()
    previous=current_setup(c,cfg,NOW,'TEST FIXTURE')
    short=make_candles([200.0]*50)
    updated=current_setup(short,cfg,NOW,'TEST FIXTURE',previous)
    assert updated['signal_time']==previous['signal_time'] and updated['stale']
    assert current_setup(short,cfg,NOW,'TEST FIXTURE') is None
