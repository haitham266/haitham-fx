import json
from pathlib import Path
import pytest
from app.db.database import Database
from app.db import repo
from app.services.iron_stops_channel import seed,current,history,KEY


def manifest():
    return json.loads((Path(__file__).parents[2]/'fixtures'/'iron_stops_owner_seed.pending.json').read_text())


def test_source_seed_idempotent_and_no_legacy_writes():
    db=Database(':memory:');m=manifest()
    seed(db,m);seed(db,m)
    assert len(history(db)['trades'])==2
    now=current(db)
    assert now['signal']['recommendation_number']=='1' and now['signal']['status']=='OPEN'
    assert history(db)['trades'][1]['status']=='CLOSED'
    assert not repo.list_signals(db) and not repo.notifications_after(db,0)
    assert db.one('SELECT COUNT(*) AS n FROM settings')['n']==1
    assert db.one('SELECT COUNT(*) AS n FROM settings WHERE key=?',(KEY,))['n']==1
    assert not any(k.startswith('_runtime_') for k in repo.get_settings(db))
    db.close()


def test_never_invent_metadata():
    db=Database(':memory:');seed(db,manifest())
    for t in history(db)['trades']:
        assert t['issued_at'] is None and t['is_default_buy'] is None
        assert t['range_mean'] is None and t['targets_hit']==[None] and t['risk_reward']==[]
    c=history(db)['trades'][1]['reported_close']
    assert c['reported_points']==194.9 and c['reported_money']==19.49
    assert c['target_hit'] is None and c['exit_price'] is None and c['currency_code'] is None
    db.close()


def test_no_silent_overwrite():
    db=Database(':memory:');m=manifest();seed(db,m)
    m['trades'][0]['entry']=3592
    with pytest.raises(ValueError): seed(db,m)
    assert current(db)['signal']['entry']==3591.56
    db.close()
