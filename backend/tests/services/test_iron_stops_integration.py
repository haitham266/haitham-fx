from dataclasses import replace
from datetime import date, timedelta
import asyncio
from concurrent.futures import ThreadPoolExecutor

from app.db import repo
from app.db.database import Database
from app.engine.iron_stops import Snapshot, Bar, slot
from app.engine.tracker import TrackState, ManagementPlan, Costs, step
from app.engine.models import Direction, SignalStatus
from app.services import iron_stops
from app.services.market_data import MarketDataService


def snapshot():
    at=slot(date(2026,11,24))
    bars=tuple(Bar(at-timedelta(minutes=30*i),100,102,98,100) for i in range(11,0,-1))
    return Snapshot(at,at.date(),0,100,100,100.1,at,at-timedelta(minutes=15),-1,-2,99,bars)


class Feed:
    def __init__(self,s): self.s=s
    async def iron_stops_snapshot(self,now): return replace(self.s,now=now)


def test_issue_dedup_notification_and_private_state():
    db=Database(':memory:'); s=snapshot(); md=Feed(s)
    assert asyncio.run(iron_stops.scan(db,md,s.now))==1
    assert asyncio.run(iron_stops.scan(db,md,s.now))==0
    assert len(repo.list_signals(db))==1
    sig=repo.list_signals(db)[0]
    assert sig['tp2'] is None and sig['tp3'] is None
    assert sig['payload']['strategy']=='haitham_iron_stops'
    assert len(repo.notifications_after(db,0))==1
    assert not any(k.startswith('_runtime_') for k in repo.get_settings(db))
    assert iron_stops.current(db,s.now)['signal']['entry']==100.1
    db.close()


def test_no_feed_fails_closed_without_db_writes():
    db=Database(':memory:'); s=snapshot(); md=MarketDataService(db,[])
    assert asyncio.run(iron_stops.scan(db,md,s.now))==0
    result=iron_stops.current(db,s.now)
    assert result['state']=='data_unavailable' and result['signal'] is None
    assert repo.iron_runtime(db)=={}
    assert not repo.list_signals(db) and not repo.notifications_after(db,0)
    db.close()


def test_attempt_durable_across_new_service_calls(tmp_path):
    path=str(tmp_path/'review.db'); s=snapshot(); db=Database(path)
    assert asyncio.run(iron_stops.scan(db,Feed(s),s.now))==1
    db.close(); db=Database(path)
    assert asyncio.run(iron_stops.scan(db,Feed(s),s.now))==0
    assert len(repo.notifications_after(db,0))==1
    db.close()


def test_concurrent_dedup(tmp_path):
    path=str(tmp_path/'review.db'); s=snapshot(); Database(path).close()
    def run(_):
        db=Database(path)
        try: return asyncio.run(iron_stops.scan(db,Feed(s),s.now))
        finally: db.close()
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(run,range(2)))==1
    db=Database(path)
    assert len(repo.list_signals(db))==1 and len(repo.notifications_after(db,0))==1
    db.close()


def test_single_target_closes_all_not_half():
    st=TrackState(Direction.BUY,100,90,[110],999999,status=SignalStatus.ACTIVE,current_stop=90)
    step(st,1,100,111,99,110,ManagementPlan((1.0,),False),Costs())
    assert st.status==SignalStatus.CLOSED and st.realized_r==1.0 and st.remaining==0


def test_no_backfill_after_slot():
    db=Database(':memory:'); s=snapshot()
    assert asyncio.run(iron_stops.scan(db,Feed(s),s.now+timedelta(minutes=15)))==0
    assert not repo.list_signals(db)
    db.close()


def test_notification_preference_honored():
    db=Database(':memory:');s=snapshot()
    repo.update_settings(db,{'notifications':{'new_signal':False}})
    assert asyncio.run(iron_stops.scan(db,Feed(s),s.now))==1
    assert not repo.notifications_after(db,0)
    db.close()


def test_performance_separated():
    from app.services.performance import performance
    db=Database(':memory:'); s=snapshot()
    asyncio.run(iron_stops.scan(db,Feed(s),s.now))
    row=repo.list_signals(db)[0]
    repo.save_track(db,row['id'],'CLOSED',{},filled_at=s.now.isoformat(),closed_at=s.now.isoformat(),result_r=1,result_money=70,tps_hit=1)
    assert performance(db,s.now)['filled']==0
    assert performance(db,s.now,strategy='haitham_iron_stops')['filled']==1
    db.close()


def test_failed_attempt_persists_no_trade():
    db=Database(':memory:');s=replace(snapshot(),bid=None)
    assert asyncio.run(iron_stops.scan(db,Feed(s),s.now))==0
    assert iron_stops.current(db,s.now)['state']=='data_unavailable'
    assert asyncio.run(iron_stops.scan(db,Feed(snapshot()),s.now))==0
    assert not repo.list_signals(db)
    db.close()
