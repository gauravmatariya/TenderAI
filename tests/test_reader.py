"""Exercise the worker boundary as well as basic PDF content handling."""

from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

import reader

SAMPLE = Path(__file__).resolve().parents[1] / "static"


def pdf_bytes(writer):
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_sample_has_original_page_numbers_and_revision():
    pages, warnings = reader.read_pdf((SAMPLE / "tender.pdf").read_bytes())
    assert not warnings
    assert len(pages) == 2
    assert "18 February 2027" in pages[0]
    assert "GST registration certificate" in pages[1]
    amendments, warnings = reader.read_pdf((SAMPLE / "amendment.pdf").read_bytes())
    assert not warnings
    assert "25 February 2027" in amendments[0]


def test_preserves_blank_pages_for_citations():
    writer = PdfWriter()
    writer.add_blank_page(width=500, height=500)
    writer.add_page(PdfReader(SAMPLE / "tender.pdf").pages[0])
    pages, warnings = reader.read_pdf(pdf_bytes(writer))
    assert pages[0] == ""
    assert "18 February 2027" in pages[1]
    assert "pages 1" in warnings[0]


@pytest.mark.parametrize("data", [b"", b"invalid", b"%PDF-1.4\nnot a PDF\n%%EOF"])
def test_corrupt_document(data):
    with pytest.raises(ValueError, match="Cannot read"):
        reader.read_pdf(data)


def test_blank_and_encrypted_documents():
    writer = PdfWriter()
    writer.add_blank_page(width=500, height=500)
    with pytest.raises(ValueError, match="OCR"):
        reader.read_pdf(pdf_bytes(writer))
    writer.encrypt("test")
    with pytest.raises(ValueError, match="encrypted"):
        reader.read_pdf(pdf_bytes(writer))


def test_embedded_script_rejected():
    writer = PdfWriter()
    writer.add_blank_page(width=500, height=500)
    writer.add_js("void(0);")
    with pytest.raises(ValueError, match="flat PDF"):
        reader.read_pdf(pdf_bytes(writer))


def test_size_and_page_limits():
    with pytest.raises(ValueError, match="20 MB"):
        reader.read_pdf(b"x" * (reader.MAX_BYTES + 1))
    writer = PdfWriter()
    for _ in range(301):
        writer.add_blank_page(width=500, height=500)
    with pytest.raises(ValueError, match="300 pages"):
        reader.read_pdf(pdf_bytes(writer))


def test_worker_timeout(monkeypatch):
    monkeypatch.setattr(reader, "TIMEOUT", 0)
    with pytest.raises(ValueError, match="too complex"):
        reader.read_pdf((SAMPLE / "tender.pdf").read_bytes())
