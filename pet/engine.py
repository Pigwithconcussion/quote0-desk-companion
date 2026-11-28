import hashlib
from .core import daily_frame
from .render import render
from .store import get, put
from .api import ApiError


def tick(db, cfg, dt, client, fallback_frame=None):
    # The transaction also serializes daemon ticks and immediate sends.
    db.execute('BEGIN IMMEDIATE')
    try:
        stamp = dt.timestamp()
        db.execute("UPDATE messages SET state='expired' WHERE ends<=? AND state IN ('pending','active')", (stamp,))
        row = db.execute("SELECT * FROM messages WHERE starts<=? AND ends>? AND state IN ('pending','active') ORDER BY starts DESC,id DESC LIMIT 1", (stamp, stamp)).fetchone()
        if row:
            db.execute("UPDATE messages SET state='superseded' WHERE id<>? AND starts<=? AND state IN ('pending','active')", (row['id'], stamp))
            db.execute("UPDATE messages SET state='active' WHERE id=?", (row['id'],))
            frame = row['scene'], row['text'], row['signature']
        else:
            frame = fallback_frame if fallback_frame is not None else daily_frame(dt, cfg)
        png = render(*frame, cfg)
        digest = hashlib.sha256(png).hexdigest()
        if digest == get(db, 'last_hash'):
            result = {'result': 'unchanged', 'scene': frame[0]}
        elif get(db, 'failed_hash') == digest and stamp < float(get(db, 'retry_at', '0')):
            result = {'result': 'retry_wait', 'scene': frame[0]}
        else:
            try:
                client.push(png)
            except ApiError as exc:
                attempts = int(get(db, 'attempts', '0')) + 1 if get(db, 'failed_hash') == digest else 1
                put(db, 'attempts', attempts)
                put(db, 'failed_hash', digest)
                put(db, 'retry_at', stamp + min(300, 30 * 2 ** min(attempts - 1, 4)))
                put(db, 'last_error', str(exc))
                result = {'result': 'failed', 'error': str(exc), 'scene': frame[0]}
            else:
                put(db, 'last_hash', digest)
                put(db, 'last_submit', dt.isoformat())
                put(db, 'last_error', '')
                put(db, 'attempts', 0)
                put(db, 'failed_hash', '')
                result = {'result': 'submitted_not_read_receipt', 'scene': frame[0]}
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
