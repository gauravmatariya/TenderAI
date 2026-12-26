# TenderAI

[Open the review workspace](https://tenderai-gauravmatariya.vercel.app/)

A Python application for bid coordinators comparing English and Hindi tenders with subsequent corrigenda. Upload one original and up to five amendments in release order. Check deadlines, fees, qualification criteria, evidence documents and submission terms against the PDF pages, mark findings reviewed, add notes and export CSV or print.

## Run a review

1. Select **Try sample tender** to process two fictional PDFs using the same API as ordinary uploads. The sample revises two dates and adds an OEM authorisation. The originals live in [static/tender.pdf](static/tender.pdf) and [static/amendment.pdf](static/amendment.pdf).
2. For your own documents, add the tender and amendments, then check their order. Enable English + Hindi OCR for scans. This renders and recognises every page locally and can take time on mobile.
3. Check **Amendments**, **Key figures** and **Flagged**. Open source links to verify page evidence. Check the issuing portal for updates and resolve conflicts with the issuer.
4. Export or print before leaving. Export includes all findings regardless of the current filters. Sign in and select Save review to keep notes and review marks. Guest reviews last only for this tab.

## How it works

- FastAPI accepts JSON at POST /api/analyze. Each entry in the files array includes name plus either base64 pdf or a pages array of text in page order. The first entry is the original. GET on the same route is a health check.
- Small PDF sets use pypdf in a time-limited subprocess. Sets over 3 MB use PDF.js in the browser. Scans use Tesseract.js with local English and Hindi recognition assets. Only extracted pages and filenames are submitted in browser extraction mode.
- The Python engine uses deterministic English and Hindi patterns and normalised values. It distinguishes separate bid events and only replaces an earlier candidate when the match is unambiguous. Uncertain matches are sent for review. No LLM key or external inference service is required.
- The response includes items and warnings. Each item carries a zero-based document index, one-based page, evidence snippet, category, value if available, status and optional prior evidence. On successive changes the most recent previous wording is shown.
- Uploads are processed in memory. Only explicit saves store excerpts and filenames. Do not submit sensitive material to an external AI service without appropriate consent. Hosting providers may retain request metadata. Use a private local installation for confidential material.

## Accounts and shared work

Create a username and password and keep your recovery code in a password manager. Passwords are hashed with Argon2id. Recovery replaces the code and invalidates old sessions. The HttpOnly session expires after seven days. Sign out on shared computers.

Open **History & teams** to create a team. The owner generates a single-use invite code that expires in 24 hours. Generating a replacement invalidates the old code. Members join through the Teams tab. Save a new analysis to a team to share the findings, notes and reviewer status. Members can post comments, edit reviews and see changes on reopening. Stale edits are rejected. Export before reloading to retain conflicting work. The creator or team owner can delete a review. Revoking membership stops subsequent access but cannot retract data a member already viewed or exported.

Saved snapshots exclude PDF bytes and AI responses. Source filenames and page references remain visible. Source links only work with PDFs selected in this tab. The default local SQL database is tenderai.db. Set TENDERAI_DB for another local path. Set DATABASE_URL for a dedicated PostgreSQL database with TLS. The application creates its own ta_ tables. Use a dedicated role and database.

For small Vercel installations without Postgres, attach a **private** Vercel Blob store via BLOB_READ_WRITE_TOKEN. The service loads a compressed SQLite snapshot per request and conditionally replaces it using the prior ETag. This is intended for light workloads. There is a 24 MB compressed capacity limit and concurrent saves may require a retry. Changing backends does not migrate records. Plan a maintenance window and verify a backup before moving to Postgres. The app refuses ephemeral serverless storage if neither backend is configured.

## Optional AI

Compatible browsers can also run the built-in language model locally when supported for the chosen language. This optional mode can download a model and uses up to ten findings. Document extraction still uses the server. Sign in, expand AI brief & questions, select English or Hindi and explicitly approve processing. The server ranks up to 40 findings within a 10,000 character context budget. An empty question requests a brief. Citations refer to finding indexes. Invalid citations and unsupported numeric tokens trigger fallback. Verify all answers, including dates and figures, against the actual tender.

Set GROQ_API_KEY server-side for Groq with optional GROQ_MODEL. On Vercel the alternative is AI_GATEWAY_API_KEY or deployment OIDC. Never place credentials in client code or commit them. No key is needed for extraction. A local evidence summary is labelled separately if the model is inaccessible. Limits apply per account, network and deployment. Avoid entering secrets into questions. Sending evidence is optional and requires confirmation on every request.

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

- English and Hindi PDFs up to 20 MiB per file, 300 pages per file, 360 pages per set and 1.2 million extracted characters. The API request and response limits are each 4.2 MB. Split very large files. Each document is capped at 350 candidate findings with a warning when reached.
- The test suite covers malformed PDFs, document limits, evidence references, revisions, conflicts, dates, monetary values, OCR text handling and end-to-end API behaviour.
- Field checks used public IIT Kanpur [electrical](https://www.iitk.ac.in/iwd/file/2026/93-EE-Elect-2026-27/Contractdocument93.pdf) and [civil](https://www.iitk.ac.in/iwd/file/2026/41-Civil-D2-2026-27/Tenderdocument.pdf) tenders and a [scanned notice](https://www.iitk.ac.in/iwd/file/2026/93-EE-Elect-2026-27/NIT93.pdf). These are spot checks. There is no validated accuracy claim across issuers.
- Tables, OCR, two-column layouts, scanned handwriting, indirect references and repeated boilerplate can produce missing, fragmented or duplicate findings. The tool does not verify bidder eligibility, fetch live deadlines, certify compliance or submit bids.
- Before team use, validate against labelled historical tenders from the intended issuers. Track missed mandatory changes, cited-page accuracy and assisted review time. Before a large organisational rollout, use managed Postgres, configure monitoring, enforce organisation-specific retention policies and test concurrent load.

## Dependencies

The browser build copies PDF.js, Tesseract.js, English and Hindi trained data and Plus Jakarta Sans from pinned npm packages. See package-lock.json for versions. The build includes the PDF.js, OCR core and font licences with the static assets.

