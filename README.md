# TenderAI

[Open the review workspace](https://tenderai-gauravmatariya.vercel.app/)

A Python application for bid coordinators comparing English tenders with subsequent corrigenda. Upload one original and up to five amendments in release order. Check deadlines, fees, qualification criteria, evidence documents and submission terms against the PDF pages, mark findings reviewed, add notes and export CSV or print.

## Run a review

1. Select **Try sample tender** to process two fictional PDFs using the same API as ordinary uploads. The sample revises two dates and adds an OEM authorisation. The originals live in [static/tender.pdf](static/tender.pdf) and [static/amendment.pdf](static/amendment.pdf).
2. For your own documents, add the tender and amendments, then check their order. Enable English OCR for scans. This renders and recognises every page locally and can take time on mobile.
3. Check **Amendments**, **Key figures** and **Flagged**. Open source links to verify page evidence. Check the issuing portal for updates and resolve conflicts with the issuer.
4. Export or print before leaving. Export includes all findings regardless of the current filters. Notes and review state exist only in the current tab.

## How it works

- FastAPI accepts JSON at POST /api/analyze. Each entry in the files array includes name plus either base64 pdf or a pages array of text in page order. The first entry is the original. GET on the same route is a health check.
- Small PDF sets use pypdf in a time-limited subprocess. Sets over 3 MB use PDF.js in the browser. Scans use Tesseract.js with local English recognition assets. Only extracted pages and filenames are submitted in browser extraction mode.
- The Python engine uses deterministic English patterns and normalised values. It distinguishes separate bid events and only replaces an earlier candidate when the match is unambiguous. Uncertain matches are sent for review. No LLM key or external inference service is required.
- The response includes items and warnings. Each item carries a zero-based document index, one-based page, evidence snippet, category, value if available, status and optional prior evidence. On successive changes the most recent previous wording is shown.
- Uploads are processed in memory. No application database, document logging or user accounts. Hosting providers may retain request metadata. Use a private local installation for confidential material.

## Local setup

Use Python 3.12 and Node 22.13+ or 24. Run from the repository root inside an activated virtual environment.

```sh
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts
npm run build
python -m pytest -q
python -m uvicorn local:app --host 127.0.0.1 --port 8000
```

Visit http://127.0.0.1:8000. Node assembles browser assets. The Python service handles requests. Regenerate the fictional PDFs with `python scripts/sample.py`. For Vercel, import the repository root and keep the build and output settings in vercel.json.

## Scope and validation

- English PDFs up to 20 MiB per file, 300 pages per file, 360 pages per set and 1.2 million extracted characters. The API request and response limits are each 4.2 MB. Split very large files. Each document is capped at 350 candidate findings with a warning when reached.
- The test suite covers malformed PDFs, document limits, evidence references, revisions, conflicts, dates, monetary values, OCR text handling and end-to-end API behaviour.
- Field checks used public IIT Kanpur [electrical](https://www.iitk.ac.in/iwd/file/2026/93-EE-Elect-2026-27/Contractdocument93.pdf) and [civil](https://www.iitk.ac.in/iwd/file/2026/41-Civil-D2-2026-27/Tenderdocument.pdf) tenders and a [scanned notice](https://www.iitk.ac.in/iwd/file/2026/93-EE-Elect-2026-27/NIT93.pdf). These are spot checks. There is no validated accuracy claim across issuers.
- Tables, OCR, two-column layouts, scanned handwriting, indirect references and repeated boilerplate can produce missing, fragmented or duplicate findings. The tool does not verify bidder eligibility, fetch live deadlines, certify compliance or submit bids.
- Before team use, validate against labelled historical tenders from the intended issuers. Track missed mandatory changes, cited-page accuracy and assisted review time. For internal deployment add access control, rate limits and organisational data handling rules.

## Dependencies

The browser build copies PDF.js, Tesseract.js, English trained data and Plus Jakarta Sans from pinned npm packages. See package-lock.json for versions. The build includes the PDF.js, OCR core and font licences with the static assets.

