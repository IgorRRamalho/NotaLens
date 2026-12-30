"""At-least-once HTTP delivery. Only the operator can configure the destination."""

import hashlib
import hmac
import os
import time

import httpx

from .ledger import transaction


def deliver_one():
    with transaction() as db:
        row = db.execute(
            "SELECT * FROM outbox WHERE sent=0 AND attempts<8 AND due<=? ORDER BY rowid LIMIT 1",
            (time.time(),),
        ).fetchone()
    if row is None:
        return False
    payload = row["payload"].encode()
    signature = hmac.new(
        os.environ["WEBHOOK_SECRET"].encode(), payload, hashlib.sha256
    ).hexdigest()
    try:
        response = httpx.post(
            os.environ["WEBHOOK_URL"],
            content=payload,
            timeout=6,
            follow_redirects=False,
            headers={
                "Content-Type": "application/json",
                "X-NotaLens-Signature": "sha256=" + signature,
                "Idempotency-Key": row["id"],
            },
        )
        success = response.is_success
    except httpx.HTTPError:
        success = False
    with transaction(True) as db:
        db.execute(
            "UPDATE outbox SET sent=?,attempts=attempts+1,due=? WHERE id=?",
            (int(success), int(time.time()) + 10 * 2 ** row["attempts"], row["id"]),
        )
    return True
