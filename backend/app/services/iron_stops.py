"""Iron Stops orchestration. Fail closed until an execution-context adapter is validated."""
from datetime import datetime, timedelta, timezone
from ..db import repo
from ..engine.iron_stops import PROVIDER, ReviewState, evaluate, slot
from ..engine.models import Direction, Timeframe, SignalStatus, Opportunity, ScoreBreakdown
from .market_data import DataUnavailable

RUNTIME_KEY = '_runtime_haitham_iron_stops'


def unavailable(now, reason):
    scheduled = slot(now.date())
    state = 'data_unavailable'
    return dict(provider_id=PROVIDER, symbol='XAUUSD', strategy_timeframe='M15_M30',
                state=state, reason=reason, signal=None, review_only=False,
                scheduled_at=scheduled.isoformat(),
                window_ends_at=(scheduled+timedelta(minutes=15)).isoformat(),
                next_scheduled_at=(scheduled if now < scheduled else slot(now.date()+timedelta(days=1))).isoformat())


def current(db, now):
    saved = repo.iron_runtime(db)
    result = saved.get('result')
    if result and result.get('scheduled_at', '')[:10] == now.date().isoformat():
        if result.get('signal'):
            sig = repo.get_signal_by_key(db, result['signal']['setup_key'])
            if sig:
                result['signal']['targets_hit'] = (sig.get('track_state') or {}).get('hits', [False])
                result['signal']['status'] = sig['status']
        return result
    return unavailable(now, 'execution_context_unavailable: require real bid/ask, forming M30 open, broker server clock and validated MT5 MACD/SAR')


def _opportunity(signal):
    issued = datetime.fromisoformat(signal['issued_at'])
    return Opportunity(symbol='XAUUSD', direction=Direction(signal['direction']), timeframe=Timeframe.M30,
        status=SignalStatus.ACTIVE, market_price=signal['entry'], entry=signal['entry'],
        stop_loss=signal['stop_loss'], take_profits=signal['take_profits'], tp_sources=['EA date-seeded single target'],
        risk_reward=signal['risk_reward'], score=ScoreBreakdown(), reasons=[signal['direction_source']],
        confirmation_conditions=[], invalidation_conditions=[], issued_at=issued,
        expires_at=issued+timedelta(days=1), zone=(signal['entry'],signal['entry']),
        setup_key=signal['setup_key'], data_as_of=datetime.fromisoformat(signal['data_as_of']),
        data_source=signal['data_source'], warnings=signal['warnings'], strategy=PROVIDER,
        targets_hit=[False])


async def scan(db, md, now):
    """No request-path evaluation or backfill. Scanner owns issue and notification writes."""
    scheduled=slot(now.date())
    # Observe the EA clock even before today's slot; persist only during a slot attempt.
    if now < scheduled or now >= scheduled+timedelta(minutes=15):
        return 0
    saved=repo.iron_runtime(db)
    if (saved.get('result') or {}).get('scheduled_at') == scheduled.isoformat():
        return 0
    try:
        snapshot=await md.iron_stops_snapshot(now)
    except DataUnavailable:
        # Missing capability is not a transient failed trading attempt. GET explains it;
        # do not create fake trade/results or spend paid API calls retrying it.
        return 0
    if snapshot.now != now:
        raise ValueError('execution snapshot clock does not match scanner clock')
    settings=repo.get_settings(db)

    def apply(runtime):
        if (runtime.get("result") or {}).get("scheduled_at") == scheduled.isoformat():
            return 0
        state=ReviewState(first_clock=runtime.get('first_clock',False))
        result=evaluate(snapshot,state)
        result['review_only']=False
        runtime.update(first_clock=False,result=result)
        if result['state']!='signal_emitted':
            return 0
        signal=result['signal']
        signal['warnings']=[w for w in signal['warnings'] if not w.startswith('Review fixtures only')]
        signal['warnings'].append('Signal-only adaptation; not an executed broker trade. Performance uses later closed bars, not tick-level EA exits.')
        sid=repo.insert_signal(db,_opportunity(signal))
        if sid is None:
            return 0
        if settings['notifications'].get('new_signal',True):
            side='شراء' if signal['direction']=='BUY' else 'بيع'
            warning=' | شراء افتراضي: لا شرط مؤشر مطابق' if signal['is_default_buy'] else ''
            repo.add_notification(db,f'signal:{sid}:new','NEW_SIGNAL',
                f'Haitham Iron Stops | {side} XAUUSD',
                f"دخول {signal['entry']:g} | وقف {signal['stop_loss']:g} | هدف {signal['take_profits'][0]:g}"+warning,sid)
        return 1

    return repo.apply_iron_runtime(db,apply)
