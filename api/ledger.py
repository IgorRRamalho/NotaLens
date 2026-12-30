"""SQLite unit of work. Serialize checks and decisions in the same transaction."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256

from .domain import Policy, Receipt, evaluate, tax_id


@contextmanager
def transaction(write=False):
    db = sqlite3.connect(os.getenv("DATABASE", "notalens.db"), timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def setup():
    with transaction(True) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS docs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, digest TEXT NOT NULL, name TEXT, created TEXT,
            source TEXT, pages INTEGER, body TEXT, state TEXT, result TEXT, cnpj TEXT,
            issued TEXT, total INTEGER, number TEXT);
        CREATE INDEX IF NOT EXISTS by_file ON docs(digest);
        CREATE INDEX IF NOT EXISTS by_vendor ON docs(cnpj, issued, total);
        CREATE TABLE IF NOT EXISTS evidence (doc INTEGER PRIMARY KEY, lines TEXT, fields TEXT, original TEXT);
        CREATE TABLE IF NOT EXISTS previews (doc INTEGER, page INTEGER, image BLOB, PRIMARY KEY(doc,page));
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, doc INTEGER, at TEXT, action TEXT, details TEXT);
        CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, payload TEXT, attempts INTEGER DEFAULT 0,
            due INTEGER DEFAULT 0, sent INTEGER DEFAULT 0);
        """)
        db.execute(
            "INSERT OR IGNORE INTO policy VALUES(1,?)", (Policy().model_dump_json(),)
        )


def now():
    return datetime.now(UTC).isoformat()


def policy(db):
    return Policy.model_validate_json(
        db.execute("SELECT body FROM policy").fetchone()[0]
    )


def log(db, doc, action, **details):
    db.execute(
        "INSERT INTO events(doc,at,action,details) VALUES(?,?,?,?)",
        (doc, now(), action, json.dumps(details)),
    )


def update(db, id, data):
    db.execute(
        "UPDATE docs SET body=?, cnpj=?, issued=?, total=?, number=? WHERE id=?",
        (
            data.model_dump_json(),
            tax_id(data.cnpj),
            str(data.issued or ""),
            data.total,
            data.number.upper(),
            id,
        ),
    )


def add(db, name, digest, source, previews, lines, fields, data):
    id = db.execute(
        """INSERT INTO docs(name,digest,source,pages,created,state)
                    VALUES(?,?,?,?,?,'pending')""",
        (name, digest, source, len(previews), now()),
    ).lastrowid
    update(db, id, data)
    db.execute(
        "INSERT INTO evidence VALUES(?,?,?,?)",
        (id, json.dumps(lines), json.dumps(fields), data.model_dump_json()),
    )
    db.executemany(
        "INSERT INTO previews VALUES(?,?,?)",
        [(id, i, p) for i, p in enumerate(previews)],
    )
    log(db, id, "import", source=source)
    return id


def duplicate(db, row):
    hit = db.execute(
        """SELECT id FROM docs WHERE state!='rejected' AND id!=:id AND (id<:id OR state='approved')
        AND (digest=:digest OR (cnpj=:cnpj AND cnpj!='' AND issued=:issued AND issued!='' AND
            ((number!='' AND number=:number) OR (total=:total AND (number='' OR :number='')))))
        ORDER BY id LIMIT 1""",
        dict(row),
    ).fetchone()
    return hit[0] if hit else None


def present(db, row, rules, detail=False):
    data = Receipt.model_validate_json(row["body"])
    if row["result"]:
        snapshot = json.loads(row["result"])
        check = snapshot["check"]
        rules = Policy(**snapshot["policy"])
    else:
        check = evaluate(data, rules, duplicate(db, row))
    result = {k: row[k] for k in ("id", "name", "created", "source", "pages", "state")}
    result.update(data=data.model_dump(mode="json"), check=check)
    result["version"] = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()[
        :24
    ]
    if detail:
        meta = db.execute("SELECT * FROM evidence WHERE doc=?", (row["id"],)).fetchone()
        result.update({k: json.loads(meta[k]) for k in ("lines", "fields", "original")})
        result["policy"] = rules.model_dump()
        result["events"] = [
            dict(at=e["at"], action=e["action"], **json.loads(e["details"]))
            for e in db.execute(
                "SELECT * FROM events WHERE doc=? ORDER BY id DESC", (row["id"],)
            )
        ]
    else:
        del result["data"]["items"]
    return result


def get(db, id):
    row = db.execute("SELECT * FROM docs WHERE id=?", (id,)).fetchone()
    if row is None:
        return None
    return present(db, row, policy(db), True)


def decide(db, record, state, reason):
    id = record["id"]
    snapshot = {k: record[k] for k in ("policy", "check")}
    db.execute(
        "UPDATE docs SET result=?,state=? WHERE id=?", (json.dumps(snapshot), state, id)
    )
    amount = record["check"]["eligible"] if state == "approved" else 0
    log(db, id, state, reason=reason, amount=amount)
    if os.environ.get("WEBHOOK_URL"):
        event = uuid.uuid4().hex
        payload = dict(
            event_id=event,
            at=now(),
            receipt_id=id,
            state=state,
            reason=reason,
            data=record["data"],
            amount=amount,
            **snapshot,
        )
        db.execute(
            "INSERT INTO outbox(id,payload) VALUES(?,?)", (event, json.dumps(payload))
        )


def simulate(db, proposed):
    original = policy(db)
    before = after = changed = pending = 0
    for row in db.execute("SELECT * FROM docs WHERE state='pending'"):
        pending += 1
        data = Receipt.model_validate_json(row["body"])
        match = duplicate(db, row)
        old = evaluate(data, original, match)
        new = evaluate(data, proposed, match)
        before += old["eligible"] or 0
        after += new["eligible"] or 0
        if old["eligible"] != new["eligible"] or old["issues"] != new["issues"]:
            changed += 1
    return {"before": before, "after": after, "changed": changed, "pending": pending}
