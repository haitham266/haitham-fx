"""Validate/preview an owner's historical EA channel seed. No database writes."""
from datetime import datetime
from math import isfinite
from zoneinfo import ZoneInfo


def validate(manifest):
    errors=[]
    if manifest.get('strategy')!='haitham_iron_stops': errors.append('unexpected_strategy')
    if manifest.get('notify') is not False: errors.append('historical_seed_must_not_notify')
    if manifest.get('owner_reviewed') is not True: errors.append('owner_review_required')
    try: zone=ZoneInfo(manifest.get('source_timezone') or '')
    except (ValueError,KeyError):
        zone=None; errors.append('confirmed_source_timezone_required')
    seen=set()
    for trade in manifest.get('trades',[]):
        number=trade.get('recommendation_number')
        identity=(number,trade.get('posted_open_local'))
        if identity in seen: errors.append(f'{number}:duplicate_source_trade')
        seen.add(identity)
        if trade.get('symbol')!='XAUUSD': errors.append(f'{number}:unexpected_symbol')
        values=[trade.get('entry'),trade.get('stop_loss'),*(trade.get('take_profits') or [])]
        if len(values)!=3 or not all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>0 for v in values):
            errors.append(f'{number}:invalid_single_target_prices')
        else:
            entry,stop,tp=values
            valid=stop<entry<tp if trade.get('direction')=='BUY' else tp<entry<stop if trade.get('direction')=='SELL' else False
            if not valid: errors.append(f'{number}:invalid_level_order')
        if trade.get('status') not in ('OPEN','CLOSED') or not trade.get('owner_status_confirmed'):
            errors.append(f'{number}:confirmed_status_required')
        close=trade.get('reported_close')
        if trade.get('status')=='OPEN' and close:
            errors.append(f'{number}:open_status_conflicts_with_close_evidence')
        if trade.get('status')=='CLOSED' and not close:
            errors.append(f'{number}:close_evidence_required')
        try:
            dt=datetime.fromisoformat(trade['posted_open_local'])
            if dt.tzinfo is not None: errors.append(f'{number}:local_time_must_not_guess_offset')
            if zone and dt.replace(tzinfo=zone,fold=0).utcoffset()!=dt.replace(tzinfo=zone,fold=1).utcoffset():
                errors.append(f'{number}:ambiguous_local_time_requires_explicit_offset')
        except (KeyError,TypeError,ValueError): errors.append(f'{number}:invalid_posted_time')
    return errors


def preview(manifest):
    """Preserve raw local times/declared figures, without synthesizing signal fields."""
    return dict(source_kind=manifest.get('source_kind'),source_label=manifest.get('source_label'),
                strategy=manifest.get('strategy'),notify=False,ready_to_apply=not validate(manifest),
                blockers=validate(manifest),trades=manifest.get('trades',[]))
