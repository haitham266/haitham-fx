import copy
import json
from pathlib import Path
from app.services.iron_stops_seed import validate,preview


def pending():
    return json.loads((Path(__file__).parents[2]/'fixtures'/'iron_stops_owner_seed.pending.json').read_text())


def test_pending_manifest_cannot_apply():
    result=preview(pending())
    assert not result['ready_to_apply']
    assert 'owner_review_required' not in result['blockers']
    assert 'confirmed_source_timezone_required' in result['blockers']
    assert [t['status'] for t in result['trades']]==['OPEN','CLOSED']
    assert result['trades'][0]['owner_status_confirmed']


def test_exact_reported_values_not_synthetic_result():
    second=pending()['trades'][1]
    assert second['entry']==3633.13 and second['take_profits']==[3613.64]
    close=second['reported_close']
    assert close['reported_points']==194.9 and close['reported_money']==19.49
    assert close['currency_code'] is None and close['target_hit'] is None and close['exit_price'] is None


def test_cannot_call_closed_evidence_open():
    m=pending(); m['owner_reviewed']=True;m['source_timezone']='Asia/Aden'
    for t in m['trades']: t.update(status='OPEN',owner_status_confirmed=True)
    assert '2:open_status_conflicts_with_close_evidence' in validate(m)


def test_no_historical_notification():
    m=pending();m['notify']=True
    assert 'historical_seed_must_not_notify' in validate(m)


def test_no_fake_reference_fields_in_preview():
    result=preview(pending())
    for t in result['trades']:
        assert 'reference_bar_open' not in t and 'range_mean' not in t and 'result_r' not in t
