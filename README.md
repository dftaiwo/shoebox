# Shoebox

A receipt app built with Google AI Studio and Gemini: it reads photos,
screenshots and forwarded email into one schema, files each receipt
under a category, and answers search and spending questions.

Companion code for the two-part series *Shoebox: a receipt app built with
Google AI Studio and Gemini*. Every receipt, merchant and email address
here is synthetic.

| Folder | Article | What it adds |
|---|---|---|
| `part-1-capture/` | Part 1: photos, screenshots and email in | Extraction on the Interactions API, arithmetic checks, escalation to a stronger model, duplicate detection, email webhook, inbox UI |
| `part-2-search/` | Part 2: search and questions | Canonical merchant names, FTS5 keyword search, gemini-embedding-2 meaning search, reciprocal rank fusion, natural-language questions through a validated query spec |
| `data/` | both | 45 synthetic receipts (`inbox/`) and their correct answers (`truth.json`) |
| `scripts/` | both | Dataset generator and screenshot capture |
| `docs/` | both | Transcripts of every run quoted in the articles, and screenshots |

## Run it

Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

    cd part-2-search            # or part-1-capture
    cp .env.example .env        # add GOOGLE_API_KEY and a token
    uv sync
    uv run pytest               # offline, no key needed
    uv run --env-file .env pytest -m live
    uv run --env-file .env python scripts/ingest_all.py
    uv run --env-file .env uvicorn shoebox.app:app --port 8000

Then open http://localhost:8000.

Tested with google-genai 3.9.0 in December 2026.

## Regenerate the receipts

    uv run --no-project --with playwright==1.55.0 --with pillow==13.0.0 \
        python scripts/dataset/render.py
