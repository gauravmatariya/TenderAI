"""Stateless review endpoint. Keep document bytes out of logs and storage."""
import base64
import binascii
import json
from typing import Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from engine import analyze
from reader import read_pdf

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
MAX_BODY = 4_200_000
MAX_CHARS = 1_200_000
MAX_PAGES = 360


def prepare(payload: Any):
    files = payload.get("files") if isinstance(payload, dict) else None
    if not isinstance(files, list) or not 1 <= len(files) <= 6:
        raise ValueError("Provide one tender and up to five amendments.")
    documents, warnings = [], []
    chars = pages_seen = 0
    for i, file in enumerate(files):
        if not isinstance(file, dict) or not isinstance(file.get("name"), str):
            raise ValueError("Missing document name.")
        name = file["name"][:200]
        if isinstance(file.get("pdf"), str):
            try:
                data = base64.b64decode(file["pdf"], validate=True)
            except (ValueError, binascii.Error):
                raise ValueError("Invalid PDF encoding.") from None
            try:
                pages, notes = read_pdf(data)
            except ValueError as exc:
                raise ValueError(f"{name} — {exc}") from None
            warnings.extend(f"{name} — {note}" for note in notes)
        else:
            pages = file.get("pages")
            if not isinstance(pages, list) or not 1 <= len(pages) <= 300 or not all(
                isinstance(p, str) for p in pages
            ):
                raise ValueError("Provide 1–300 pages per PDF.")
            if not any(p.strip() for p in pages):
                raise ValueError("No readable text found. Try English OCR.")
            if file.get("ocr"):
                warnings.append(f"{name} — OCR was used. Verify numbers and dates against the source.")
            missing = [str(j+1) for j,p in enumerate(pages) if not p.strip()]
            if missing:
                warnings.append(f"{name} — No text on pages {', '.join(missing)}.")
        chars += sum(map(len, pages))
        pages_seen += len(pages)
        if chars > MAX_CHARS or pages_seen > MAX_PAGES:
            raise ValueError("This set exceeds 360 pages or 1.2 million characters. Split it into smaller sections.")
        if any(doc["pages"] == pages for doc in documents):
            raise ValueError("Duplicate content detected. Remove the duplicate document.")
        documents.append({"name":name, "pages":pages})
    return documents, warnings


def process(raw):
    try:
        documents, warnings = prepare(json.loads(raw))
        result = analyze(documents)
        result["warnings"] = warnings + result["warnings"]
        encoded = JSONResponse(result, headers={"Cache-Control":"no-store"})
        if len(encoded.body) > MAX_BODY:
            raise ValueError("Too many results. Split the PDFs into smaller sections.")
        return encoded
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise HTTPException(400, "Invalid request encoding.") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get("/api/analyze")
def health():
    return {"service":"TenderAI","status":"ready"}


@app.post("/api/analyze")
async def review(request: Request):
    if request.headers.get("content-type","").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "Expected a JSON document set.")
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > MAX_BODY:
            raise HTTPException(413, "Split this document set into smaller sections.")
        body.extend(part)
    return await run_in_threadpool(process, body)
