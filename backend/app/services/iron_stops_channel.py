"""Source-reported EA channel records. Never enter inferred-OHLC performance tables."""
import json
from ..db import repo

KEY='_runtime_iron_stops_channel_seed'
LABEL="EA/Telegram (entered from owner's channel)"


def records(db):
    row=db.one('SELECT value FROM settings WHERE key=?',(KEY,))
    return json.loads(row['value']) if row else None


def card(t):
    close=t.get('reported_close')
    return dict(setup_key='owner_channel:goldhotzone:'+t['recommendation_number']+':'+t['posted_open_local'],
        strategy='haitham_iron_stops',timeframe='M30',timeframe_label='EA/Telegram',direction=t['direction'],
        entry=t['entry'],stop_loss=t['stop_loss'],take_profits=t['take_profits'],
        targets_hit=[None],risk_reward=[],issued_at=None,data_as_of=None,data_source='owner_channel_seed',
        direction_source='ea_telegram',is_default_buy=None,reference_bar_open=None,range_mean=None,
        sl_multiple=None,tp_multiple=None,source_kind=t.get('source_kind','owner_channel_seed'),source_label=LABEL,
        recommendation_number=t['recommendation_number'],status=t['status'],
        status_provenance=t['status_provenance'],posted_open_local=t['posted_open_local'],
        source_timezone=t.get('source_timezone'),source_event_at=t.get('source_event_at'),
        received_at=t.get('received_at'),source_message_id=t.get('source_message_id'),reported_close=close,
        reported_points=(close or {}).get('reported_points'),reported_money=(close or {}).get('reported_money'),
        reported_currency_symbol=(close or {}).get('reported_currency_symbol'),
        warnings=['Historical owner-provided channel record; timezone unconfirmed.',
                  'Source-reported status and money, not independently verified account performance.'])


def history(db):
    data=records(db)
    return dict(provider_id='haitham_iron_stops',source_label=LABEL,
                trades=[card(t) for t in (data or {}).get('trades',[])])


def current(db):
    data=records(db)
    if not data: return None
    opened=[t for t in data['trades'] if t['status']=='OPEN']
    selected=opened[-1] if opened else None
    from .iron_receiver import receiver_status
    return dict(provider_id='haitham_iron_stops',symbol='XAUUSD',strategy_timeframe='M15_M30',
                state='signal_emitted' if selected else 'data_unavailable',
                signal=card(selected) if selected else None,scheduled_at=None,window_ends_at=None,
                next_scheduled_at=None,source_kind='owner_channel_seed',source_label=LABEL,
                automation_status=receiver_status(db)['automation_status'])


def seed(db, manifest):
    """Explicit operator call only. Idempotent; refuses overwrite, never notifies."""
    if manifest.get('owner_reviewed') is not True or manifest.get('notify') is not False:
        raise ValueError('owner review and no-notification import required')
    if manifest.get('channel_id')!=-1004308149617: raise ValueError('wrong channel')
    trades=manifest.get('trades',[])
    if len(trades)!=2: raise ValueError('only the two reviewed historical records are allowed')
    from .iron_stops_seed import validate
    # Raw times are preserved: missing timezone blocks UTC conversion, not honest historical display.
    errors=[e for e in validate(manifest) if e!='confirmed_source_timezone_required']
    if errors: raise ValueError('; '.join(errors))
    body=json.dumps(manifest,ensure_ascii=False,sort_keys=True,allow_nan=False)
    with db.tx() as tx:
        tx.execute('INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO NOTHING',(KEY,body))
        row=tx.execute('SELECT value FROM settings WHERE key=?'+db.for_update,(KEY,)).fetchone()
        if row['value']!=body: raise ValueError('existing source seed differs; explicit revision needed')
    return history(db)
