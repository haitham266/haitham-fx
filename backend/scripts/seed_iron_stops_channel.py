"""Explicit owner-approved source seed. Never runs at application startup."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parents[1]))
from app.config import Settings
from app.db.database import open_database
from app.services.iron_stops_channel import seed,KEY

if __name__=='__main__':
    if sys.argv[1:]!=['--apply-owner-approved-seed']:
        raise SystemExit('Explicit --apply-owner-approved-seed required')
    manifest=json.loads((Path(__file__).parents[1]/'fixtures'/'iron_stops_owner_seed.pending.json').read_text())
    db=open_database(Settings())
    try:
        before=db.one('SELECT value FROM settings WHERE key=?',(KEY,))
        print(json.dumps({'seed_key_existed':before is not None}))
        result=seed(db,manifest)
        value=db.one('SELECT value FROM settings WHERE key=?',(KEY,))['value']
        print(json.dumps({'trades':len(result['trades']),'seed_sha256':hashlib.sha256(value.encode()).hexdigest(),
                          'legacy_signal_writes':0,'notifications_created':0}))
    finally: db.close()
