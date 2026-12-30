import hashlib
import hmac
import io
import json
import shutil

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import delivery, ledger, reader
from api.domain import today
from api.main import app

API = "/api/v1/"
KEY = "a" * 32
INGEST = {"Authorization": "Bearer " + "b" * 32}
ADMIN = {"Authorization": "Bearer " + KEY}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE", str(tmp_path / "ledger.db"))
    monkeypatch.setenv("API_KEY", KEY)
    monkeypatch.setenv("INGEST_KEY", "b" * 32)
    monkeypatch.delenv("WEBHOOK_URL", raising=False)
    with TestClient(app) as c:
        yield c


def put(client, monkeypatch, digest=b"1"):
    text = [
        "Restaurante Teste",
        "CNPJ 11.222.333/0001-81",
        today().strftime("%d/%m/%Y"),
        "Prato 165,00",
        "Total 165,00",
    ]
    monkeypatch.setattr(
        reader,
        "read",
        lambda file: ([{"text": s, "page": 0} for s in text], [b"image"], "OCR"),
    )
    result = client.post(
        API + "receipts", headers=ADMIN, files={"files": ("test.jpg", digest)}
    )
    return result.json()["receipts"][0]


def decision(c, doc, state="approved", reason=""):
    return c.post(
        API + f"receipts/{doc['id']}/decision",
        headers=ADMIN,
        json=dict(version=doc["version"], state=state, reason=reason),
    )


def test_permissions_and_invalid_file(client):
    assert client.get(API + "inbox").status_code == 401
    assert client.get(API + "inbox", headers=INGEST).status_code == 403
    assert client.get(API + "receipts/1/pages/0", headers=INGEST).status_code == 403
    res = client.post(
        API + "receipts", headers=INGEST, files={"files": ("bad.jpg", b"bad")}
    )
    assert res.json()["errors"] and not res.json()["receipts"]


def test_duplicates_and_snapshot(client, monkeypatch):
    d = put(client, monkeypatch)
    assert d["check"]["eligible"] == 15000
    for digest in [b"1", b"2"]:
        copy = put(client, monkeypatch, digest)
        assert copy["check"]["duplicate"] == d["id"]
        assert decision(client, copy).status_code == 409
        assert decision(client, copy, "rejected").status_code == 422
        assert decision(client, copy, "rejected", "duplicate").is_success
    assert decision(client, d).is_success
    assert decision(client, d).status_code == 409
    policy = d["policy"]
    policy["limits"]["Alimentação"] = 100
    assert client.put(API + "policy", headers=ADMIN, json=policy).is_success
    assert (
        client.get(API + "receipts/1", headers=ADMIN).json()["check"]["eligible"]
        == 15000
    )
    csv = client.get(API + "export.csv", headers=ADMIN).text
    assert len(csv.splitlines()) == 2 and ";165,00;150,00;approved;" in csv


def test_pending_recalculation_edit_and_export(client, monkeypatch):
    d = put(client, monkeypatch)
    policy = d["policy"]
    policy["limits"]["Alimentação"] = 12000
    client.put(API + "policy", headers=ADMIN, json=policy)
    assert decision(client, d).status_code == 409
    d = client.get(API + "receipts/1", headers=ADMIN).json()
    assert d["check"]["eligible"] == 12000
    d["data"]["vendor"] = "=SUM(1)"
    r = client.put(
        API + "receipts/1",
        headers=ADMIN,
        json={"data": d["data"], "version": d["version"]},
    ).json()
    assert r["events"][0]["previous"]["vendor"] == "Restaurante Teste"
    assert decision(client, d).status_code == 409
    assert decision(client, r).is_success
    assert "'=SUM(1)" in client.get(API + "export.csv", headers=ADMIN).text


def test_retry_signed_event(client, monkeypatch):
    monkeypatch.setenv("WEBHOOK_URL", "https://example.invalid")
    monkeypatch.setenv("WEBHOOK_SECRET", "s" * 32)
    d = put(client, monkeypatch)
    assert decision(client, d).is_success
    deliveries = []

    def post(url, content, headers, **kwargs):
        sig = hmac.new(b"s" * 32, content, hashlib.sha256).hexdigest()
        assert headers["X-NotaLens-Signature"] == "sha256=" + sig
        assert json.loads(content)["amount"] == 15000
        deliveries.append(headers["Idempotency-Key"])
        return httpx.Response(500 if len(deliveries) == 1 else 200)

    monkeypatch.setattr(httpx, "post", post)
    assert delivery.deliver_one()
    assert not delivery.deliver_one()
    with ledger.transaction(True) as db:
        db.execute("UPDATE outbox SET due=0")
    assert delivery.deliver_one()
    assert not delivery.deliver_one()
    assert len(deliveries) == 2 and deliveries[0] == deliveries[1]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Requires Tesseract with por")
def test_mixed_batch(client):
    files = []
    for fmt in ("PNG", "JPEG", "PDF"):
        buf = io.BytesIO()
        Image.new("RGB", (300, 300), "white").save(buf, fmt)
        files.append(("files", ("page." + fmt, buf.getvalue())))
    files.append(("files", ("bad.jpg", b"bad")))
    response = client.post(API + "receipts", headers=INGEST, files=files).json()
    assert len(response["errors"]) == 1 and len(response["receipts"]) == 3
    assert all(r["check"]["eligible"] is None for r in response["receipts"])


def test_simulation_is_read_only(client, monkeypatch):
    d = put(client, monkeypatch)
    policy = d["policy"]
    policy["limits"]["Alimentação"] = 10000
    r = client.post(API + "policy/simulate", headers=ADMIN, json=policy)
    assert r.json() == dict(before=15000, after=10000, changed=1, pending=1)
    assert decision(client, d).json()["check"]["eligible"] == 15000
    assert (
        client.post(API + "policy/simulate", headers=ADMIN, json=policy).json()[
            "pending"
        ]
        == 0
    )
