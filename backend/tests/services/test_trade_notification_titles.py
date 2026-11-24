"""Only titles change; notification identity, bodies and opt-outs stay intact."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.db import repo
from app.engine.models import Direction, SignalStatus, Timeframe
from app.engine.tracker import TrackEvent
from app.services import scanner, signal_tracker
from app.services.trade_notification_titles import trade_title


@pytest.mark.parametrize('strategy,name', [
    ('trend_targets', 'Haitham Target Trend'),
    ('haitham_iron_stops', 'Haitham Iron Stops'),
    ('smc_zones', 'تحليل المناطق'),
    ('unknown_strategy', 'المصدر غير محدد'),
    (None, 'المصدر غير محدد'),
])
def test_provider_resolved_only_by_id(strategy, name):
    assert trade_title(strategy, 'تم تفعيل الصفقة (دخول)', 'XAUUSD') == (
        f'{name} | تم تفعيل الصفقة (دخول) | XAUUSD')
    assert trade_title(strategy, 'CLOSE', 'EURUSD').startswith(name + ' | ')


@pytest.mark.parametrize('strategy', ['trend_targets', 'haitham_iron_stops', None, 'unknown_strategy'])
@pytest.mark.parametrize('kind', list(signal_tracker.TEXT) + ['CLOSED'])
def test_tracker_every_event_keeps_body_dedupe_and_settings(monkeypatch, strategy, kind):
    events, notes = [], []
    monkeypatch.setattr(repo, 'add_signal_event', lambda *args: events.append(args))
    monkeypatch.setattr(repo, 'add_notification', lambda *args: notes.append(args))
    sig = dict(id=73, direction='SELL', symbol='XAUUSD', timeframe='M15',
               payload={} if strategy is None else dict(strategy=strategy))
    ev = TrackEvent(kind, 1700000000, 3591.56)
    settings = deepcopy(repo.DEFAULT_SETTINGS)
    signal_tracker._notify(None, sig, ev, settings)
    note = notes[0]
    label, pref = signal_tracker.TEXT.get(kind, (kind, None))
    assert note[1:] == (f'signal:73:{kind}', kind, trade_title(strategy, label, 'XAUUSD'),
                       'بيع XAUUSD M15 | السعر 3591.56', 73)
    assert len(events) == 1
    if pref:
        settings['notifications']['entry_zone' if pref == 'notif_entry' else pref] = False
        signal_tracker._notify(None, sig, ev, settings)
        assert len(notes) == 1
        assert len(events) == 2


@pytest.mark.parametrize('strategy', ['trend_targets', 'haitham_iron_stops', 'unknown_strategy'])
@pytest.mark.parametrize('status', [SignalStatus.PENDING, SignalStatus.CONFIRMED])
def test_scanner_new_and_confirmed_titles_only(monkeypatch, strategy, status):
    notes = []
    monkeypatch.setattr(repo, 'get_signal_by_key', lambda *args: None)
    monkeypatch.setattr(repo, 'insert_signal', lambda *args: 73)
    monkeypatch.setattr(repo, 'add_notification', lambda *args: notes.append(args))
    opp = SimpleNamespace(strategy=strategy, setup_key='same-key', status=status,
                          direction=Direction.SELL, symbol='XAUUSD', grade=SimpleNamespace(value='A'),
                          score=SimpleNamespace(total=90), entry=3591.56, stop_loss=3695.05,
                          take_profits=[3539.81], timeframe=Timeframe.M15, ai_review=None,
                          reasons=['same reason'])
    settings = deepcopy(repo.DEFAULT_SETTINGS)
    scanner._store(None, opp, settings, scanner.ScanSummary(None))
    assert len(notes) == (2 if status is SignalStatus.CONFIRMED else 1)
    assert notes[0][1:3] == ('signal:73:new', 'NEW_SIGNAL')
    assert notes[0][3].startswith(trade_title(strategy, '', '') .split(' | ')[0] + ' | ')
    assert notes[0][3].endswith(' | XAUUSD')
    assert notes[0][4:] == ('دخول 3591.56 | وقف 3695.05 | TP1 3539.81 | تقييم 90/100 | M15', 73)
    if status is SignalStatus.CONFIRMED:
        assert notes[1][1:] == ('signal:73:CONFIRMED', 'CONFIRMED',
            trade_title(strategy, 'تحقق شرط التأكيد', 'XAUUSD'), 'بيع — same reason', 73)
    notes.clear()
    settings['notifications']['new_signal'] = False
    scanner._store(None, opp, settings, scanner.ScanSummary(None))
    assert notes == []
