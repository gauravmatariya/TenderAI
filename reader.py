"""Read untrusted PDF text without writing uploads to disk.

Parse each PDF in a short-lived worker. This keeps parser limits local to
one request and allows the API to terminate a stuck parser.
"""

import io
import json
import os
import re
import subprocess
import sys


MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 300
MAX_TEXT = 1_500_000
MAX_STREAM = 8 * 1024 * 1024
TIMEOUT = 20
INVALID = "Cannot read this PDF. Please export a fresh, unprotected PDF and try again."
COMPLEX = "This PDF is too complex to process safely. Split it into smaller sections."


class _InvalidPDF(ValueError):
    """Only these curated messages may reach the API."""


def read_pdf(data: bytes) -> tuple[list[str], list[str]]:
    """Return one string per original page and any quality warnings."""
    if len(data) > MAX_BYTES:
        raise ValueError("This PDF exceeds the 20 MB file limit.")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise ValueError(INVALID)
    # Hosting adapters can add vendored packages to sys.path at runtime.
    # Preserve those paths without handing service credentials to the parser.
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "PATH", "LD_LIBRARY_PATH", "LANG")
           if key in os.environ}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, sys.path))
    try:
        result = subprocess.run(
            [sys.executable, __file__],
            env=env,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=TIMEOUT,
            check=True,
        )
        response = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise ValueError(COMPLEX) from None
    except (OSError, json.JSONDecodeError):
        raise ValueError("PDF reader unavailable. Please try again later.") from None
    if "error" in response:
        raise ValueError(response["error"])
    return response["pages"], response["warnings"]


def _parse(data: bytes) -> dict:
    from pypdf import PdfReader, filters

    # pypdf limits apply to individual decoded streams. The worker also
    # limits the aggregate process memory on the Linux deployment.
    filters.ZLIB_MAX_OUTPUT_LENGTH = MAX_STREAM
    filters.FLATE_MAX_BUFFER_SIZE = MAX_STREAM
    filters.LZW_MAX_OUTPUT_LENGTH = MAX_STREAM
    filters.RUN_LENGTH_MAX_OUTPUT_LENGTH = MAX_STREAM
    filters.MAX_ARRAY_BASED_STREAM_OUTPUT_LENGTH = MAX_STREAM

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise _InvalidPDF("This PDF is encrypted. Upload an unlocked copy.")
    root = reader.root_object
    if int(root["/Pages"]["/Count"]) > MAX_PAGES or len(reader.pages) > MAX_PAGES:
        raise _InvalidPDF("This PDF exceeds 300 pages. Split it into smaller sections.")
    names = root.get("/Names")
    if names and any(key in names.get_object() for key in ("/JavaScript", "/EmbeddedFiles")):
        raise _InvalidPDF("Export a flat PDF without scripts or embedded files.")
    action = root.get("/OpenAction")
    if action and isinstance(action.get_object(), dict) and action.get_object().get("/S") != "/GoTo":
        raise _InvalidPDF("Export a flat PDF without active content.")

    pages = []
    warnings = []
    sparse, fallback = [], []
    total = 0
    for number, page in enumerate(reader.pages, 1):
        text = ""
        if "/Contents" in page:
            try:
                text = page.extract_text(
                    extraction_mode="layout", layout_mode_space_vertically=False,
                    layout_mode_strip_rotated=False,
                )
            except (ArithmeticError, KeyError, TypeError, ValueError, IndexError):
                # Layout inference can fail for atypical font metrics.
                pass
            if not text.strip():
                text = page.extract_text()
                if text.strip():
                    fallback.append(number)
        if len(text) > 150_000:
            raise _InvalidPDF(COMPLEX)
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        text = "\n".join(row.strip() for row in text.splitlines() if row.strip())
        total += len(text)
        if total > MAX_TEXT:
            raise _InvalidPDF(COMPLEX)
        if sum(c.isalpha() for c in text) < 24:
            sparse.append(number)
        pages.append(text)

    if not pages or sum(c.isalpha() for page in pages for c in page) < 8:
        raise _InvalidPDF("No readable text found. Run OCR and upload a searchable PDF.")
    if sparse:
        warnings.append("Little or no readable text on pages " + ", ".join(map(str, sparse))
                        + ". Check these pages manually or run OCR.")
    if fallback:
        warnings.append("Verify the reading order on pages " + ", ".join(map(str, fallback)) + ".")
    return {"pages": pages, "warnings": warnings}


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource

        memory_limit = 512 * 1024 * 1024
        hard_limit = resource.getrlimit(resource.RLIMIT_AS)[1]
        if hard_limit != resource.RLIM_INFINITY:
            memory_limit = min(memory_limit, hard_limit)
        resource.setrlimit(resource.RLIMIT_AS, (memory_limit, hard_limit))
    try:
        output = _parse(sys.stdin.buffer.read(MAX_BYTES))
    except _InvalidPDF as exc:
        output = {"error": str(exc)}
    except MemoryError:
        output = {"error": COMPLEX}
    except Exception:
        output = {"error": INVALID}
    sys.stdout.buffer.write(json.dumps(output, ensure_ascii=False).encode("utf-8", errors="replace"))
