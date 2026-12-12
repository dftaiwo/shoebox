"""Shoebox web app: upload receipts, receive forwarded email, list them."""

import os
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from pydantic import BaseModel

from . import store
from .analytics import SpecError, run, to_spec
from .ingest import FILES, ingest
from .search import hybrid
from .sources import from_email, from_upload

app = FastAPI(title="Shoebox")
db = store.connect(os.environ.get("SHOEBOX_DB", "shoebox.db"))
STATIC = Path(__file__).parent / "static"
INBOUND_TOKEN = os.environ.get("SHOEBOX_INBOUND_TOKEN", "")
ALLOWED = set(os.environ.get("SHOEBOX_ALLOWED_SENDERS", "").lower().split())


@app.post("/receipts")
async def upload(file: UploadFile) -> dict:
    data = await file.read()
    try:
        parts = from_upload(data, file.content_type or "")
    except ValueError as e:
        raise HTTPException(415, str(e))
    return await ingest(
        db,
        parts,
        data=data,
        source="upload",
        filename=file.filename or "upload",
        mime_type=file.content_type,
    )


async def raw_mime(request: Request) -> bytes:
    """Raw MIME as the request body, or SendGrid's raw-mode 'email' field."""
    if request.headers.get("content-type", "").startswith("multipart/"):
        form = await request.form()
        if "email" not in form:
            raise HTTPException(400, "expected an 'email' field")
        return str(form["email"]).encode()
    return await request.body()


@app.post("/inbound/email")
async def inbound(request: Request, token: str = "") -> dict:
    if not INBOUND_TOKEN or not secrets.compare_digest(token, INBOUND_TOKEN):
        raise HTTPException(403, "bad token")
    raw = await raw_mime(request)
    env = from_email(raw)
    senders = {env.sender, *env.forwarded_for}
    if ALLOWED and not senders & ALLOWED:
        raise HTTPException(403, f"{env.sender} may not file receipts")
    return await ingest(
        db,
        env.content,
        data=raw,
        source="email",
        filename=env.subject or "email",
        mime_type="message/rfc822",
    )


@app.get("/api/receipts")
def receipts() -> list[dict]:
    return store.list_receipts(db)


@app.get("/api/search")
async def search(q: str, k: int = 8) -> list[dict]:
    by_id = {r["id"]: r for r in store.list_receipts(db)}
    return [by_id[i] for i in await hybrid(db, q, k) if i in by_id]


class Question(BaseModel):
    question: str


@app.post("/api/ask")
async def ask(body: Question) -> dict:
    try:
        spec = await to_spec(db, body.question)
    except SpecError as e:
        raise HTTPException(422, str(e))
    return {"spec": spec.model_dump(mode="json"), "rows": run(db, spec)}


@app.get("/receipts/{rid}/file")
def original(rid: int) -> Response:
    row = db.execute(
        "SELECT sha256, mime_type FROM receipts WHERE id = ?", (rid,)
    ).fetchone()
    if row is None:
        raise HTTPException(404)
    return FileResponse(FILES / row["sha256"], media_type=row["mime_type"])


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")
