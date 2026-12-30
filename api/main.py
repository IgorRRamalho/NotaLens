import asyncio
import csv
import hmac
import io
import os
import subprocess
from contextlib import asynccontextmanager, suppress
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Header,
    HTTPException,
    Response,
    UploadFile,
)
from fastapi.staticfiles import StaticFiles
from pydantic import Field, ValidationError

from . import delivery, ledger, reader
from .domain import Model, Policy, Receipt
from .extract import parse


async def dispatch():
    while True:
        if not await asyncio.to_thread(delivery.deliver_one):
            await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app):
    keys = [os.getenv(k, "") for k in ("API_KEY", "INGEST_KEY")]
    if min(map(len, keys)) < 24 or keys[0] == keys[1]:
        raise RuntimeError(
            "Defina API_KEY e INGEST_KEY diferentes com pelo menos 24 caracteres."
        )
    url = os.getenv("WEBHOOK_URL")
    if url and (
        urlparse(url).scheme not in {"http", "https"}
        or not urlparse(url).netloc
        or len(os.getenv("WEBHOOK_SECRET", "")) < 24
    ):
        raise RuntimeError(
            "Confira WEBHOOK_URL e WEBHOOK_SECRET (mínimo de 24 caracteres)."
        )
    ledger.setup()
    task = asyncio.create_task(dispatch()) if url else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="NotaLens", version="1.0.0", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")


@app.middleware("http")
async def limits(request, call_next):
    if request.url.path.startswith("/api/") and request.method in (
        "POST",
        "PUT",
        "PATCH",
    ):
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or int(size) > 41 * 1024 * 1024:
            return Response(
                '{"detail":"Envie até 40 MB com Content-Length."}',
                413,
                media_type="application/json",
            )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def authorize(authorization: Annotated[str, Header()] = ""):
    for key in ("API_KEY", "INGEST_KEY"):
        if hmac.compare_digest(
            authorization.encode(), ("Bearer " + os.environ[key]).encode()
        ):
            return key
    raise HTTPException(401, "Chave de acesso inválida.")


def admin(key=Depends(authorize)):
    if key != "API_KEY":
        raise HTTPException(403, "Use a chave de revisão.")


def current(db, id, version=None):
    result = ledger.get(db, id)
    if not result:
        raise HTTPException(404, "Documento não encontrado.")
    if version and (result["state"] != "pending" or result["version"] != version):
        raise HTTPException(
            409, "O documento mudou. Atualize a fila e confira os valores."
        )
    return result


@app.get("/health")
def health():
    return {"status": "ok"}


@api.post("/receipts")
def upload(files: Annotated[list[UploadFile], File()], key=Depends(authorize)):
    if not 1 <= len(files) <= 12:
        raise HTTPException(422, "Envie de 1 a 12 arquivos por vez.")
    receipts = []
    errors = []
    for f in files:
        name = Path(f.filename or "documento").name[:200]
        try:
            source = f.file.read(12 * 1024 * 1024 + 1)
            if len(source) > 12 * 1024 * 1024:
                raise reader.InvalidDocument("Máximo de 12 MB por arquivo.")
            lines, previews, method = reader.read(source)
            data, fields = parse(lines)
            with ledger.transaction(True) as db:
                id = ledger.add(
                    db,
                    name,
                    sha256(source).hexdigest(),
                    method,
                    previews,
                    lines,
                    fields,
                    data,
                )
                result = current(db, id)
                if key == "INGEST_KEY":
                    # Don't disclose metadata about other documents to the uploader.
                    result = {k: result[k] for k in ("id", "data", "state", "check")}
                    result["check"].pop("duplicate")
                receipts.append(result)
        except reader.InvalidDocument as e:
            errors.append(dict(name=name, error=str(e)))
        except (ValidationError, subprocess.SubprocessError):
            errors.append(
                dict(
                    name=name,
                    error="Falha na leitura. Tente outra imagem ou um PDF menor.",
                )
            )
    return {"receipts": receipts, "errors": errors}


protected = APIRouter(dependencies=[Depends(admin)])


@protected.get("/inbox")
def inbox():
    with ledger.transaction() as db:
        rules = ledger.policy(db)
        docs = [
            ledger.present(db, r, rules)
            for r in db.execute("SELECT * FROM docs ORDER BY id DESC")
        ]
        return dict(receipts=docs, policy=rules, webhook=bool(os.getenv("WEBHOOK_URL")))


@protected.get("/receipts/{id}")
def detail(id: int):
    with ledger.transaction() as db:
        return current(db, id)


@protected.get("/receipts/{id}/pages/{page}")
def preview(id: int, page: int):
    with ledger.transaction() as db:
        row = db.execute(
            "SELECT image FROM previews WHERE doc=? AND page=?", (id, page)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Página indisponível.")
        return Response(row[0], media_type="image/jpeg")


class Edit(Model):
    version: str = Field(min_length=24, max_length=24)
    data: Receipt


@protected.put("/receipts/{id}")
def edit(id: int, edit: Edit):
    with ledger.transaction(True) as db:
        previous = current(db, id, edit.version)
        ledger.update(db, id, edit.data)
        diff = {
            k: v
            for k, v in previous["data"].items()
            if v != edit.data.model_dump(mode="json")[k]
        }
        if diff:
            ledger.log(db, id, "edit", previous=diff)
        return current(db, id)


class Decision(Model):
    version: str = Field(min_length=24, max_length=24)
    state: Literal["approved", "rejected"]
    reason: str = Field(default="", max_length=400)


@protected.post("/receipts/{id}/decision")
def decide(id: int, decision: Decision):
    with ledger.transaction(True) as db:
        doc = current(db, id, decision.version)
        if decision.state == "approved" and not doc["check"]["eligible"]:
            raise HTTPException(409, "Resolva as pendências antes de aprovar.")
        if decision.state == "rejected" and not decision.reason:
            raise HTTPException(422, "Registre o motivo da recusa.")
        ledger.decide(db, doc, decision.state, decision.reason)
        return current(db, id)


@protected.post("/policy/simulate")
def simulate(policy: Policy):
    with ledger.transaction() as db:
        return ledger.simulate(db, policy)


@protected.put("/policy")
def change_policy(policy: Policy):
    with ledger.transaction(True) as db:
        ledger.log(db, None, "policy", previous=ledger.policy(db).model_dump())
        db.execute("UPDATE policy SET body=?", (policy.model_dump_json(),))
        return policy


def safe(value):
    value = str(value or "")
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


@protected.get("/export.csv")
def export(state: Literal["approved", "all"] = "approved"):
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "ID",
            "Fornecedor",
            "CNPJ",
            "Emissão",
            "Número",
            "Categoria",
            "Total BRL",
            "Aprovado BRL",
            "Status",
            "Alertas",
            "Motivo",
        ]
    )

    def amount(n):
        return "" if n is None else f"{n // 100},{n % 100:02d}"

    with ledger.transaction() as db:
        policy = ledger.policy(db)
        for row in db.execute(
            "SELECT * FROM docs WHERE state=? OR ?='all' ORDER BY id", (state, state)
        ):
            doc = ledger.present(db, row, policy)
            data, check = doc["data"], doc["check"]
            reason = db.execute(
                "SELECT json_extract(details,'$.reason') FROM events WHERE doc=? ORDER BY id DESC LIMIT 1",
                (row["id"],),
            ).fetchone()[0]
            writer.writerow(
                [
                    row["id"],
                    safe(data["vendor"]),
                    safe(data["cnpj"]),
                    data["issued"],
                    safe(data["number"]),
                    data["category"],
                    amount(data["total"]),
                    amount(check["eligible"] if doc["state"] == "approved" else 0),
                    doc["state"],
                    " | ".join(i["label"] for i in check["issues"]),
                    safe(reason),
                ]
            )
    return Response(
        output.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=notalens.csv"},
    )


api.include_router(protected)
app.include_router(api)
if Path("web/out").exists():
    app.mount("/", StaticFiles(directory="web/out", html=True))
