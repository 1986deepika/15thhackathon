# AAROGYA AI

AAROGYA AI is a production-ready starter for a multilingual healthcare assistant for ASHA workers, ANMs, and PHC nurses. It uses FastAPI for backend APIs, Streamlit for the UI, ChromaDB for protocol retrieval, and Sarvam service placeholders for STT, LLM reasoning, embeddings, and TTS.

## Features

- NHM protocol lookup using typed or recorded voice questions
- RAG-based protocol answers with citation-aware output
- Voice patient record update with microphone recording or uploaded audio
- Structured HMIS-ready JSON extraction from patient visit audio
- Referral guidance with care-level recommendation only
- PDF ingestion pipeline for NHM protocol documents
- Modular services and workflow layer
- Logging, environment variables, error handling, and safe fallback behavior

## Folder Structure

```text
.
|-- main.py
|-- config.py
|-- logging_config.py
|-- models.py
|-- requirements.txt
|-- workflows/
|-- services/
|-- prompts/
|-- database/
|-- frontend/
|-- data/
|   |-- demo_nhm_protocols.json
|   `-- protocols/
|-- logs/
`-- chroma_store/
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Update `.env` with your Sarvam API key and final endpoint URLs. Do not commit `.env`.

When `SARVAM_API_KEY` is configured, the app uses:

- Sarvam-2 for Tamil/Kannada voice transcription
- Saaras LLM for protocol answer generation and Tamil/Kannada formatting
- Sarvam Embedding API for PDF ingestion into ChromaDB
- Sarvam-1 for text-to-speech integration

If `SARVAM_API_KEY` is missing, the app uses local fallbacks only for demo/testing.

## Ingest NHM PDFs

Place PDFs in `data/protocols/`, then run:

```bash
python -m database.ingest_pdfs --input-dir data/protocols
```

The ingestion pipeline extracts text, chunks it, creates embeddings with Sarvam Embedding API, and stores chunks in ChromaDB.

## RAG Data Sources

The protocol lookup uses sources in this order:

1. `chroma_store/`: ChromaDB chunks created from PDFs placed in `data/protocols/`.
2. `data/demo_nhm_protocols.json`: small local demo seed data with English, Tamil, and Kannada chunks so the app can answer basic test questions before official PDFs are ingested.

The demo JSON is not a substitute for official NHM documents. For production, place official NHM programme PDFs in `data/protocols/`, run the ingestion command with `SARVAM_API_KEY` configured, and review backend citations or sidebar data sources.

You can inspect active data sources in the Streamlit sidebar under **RAG data sources**, or call:

```bash
curl http://localhost:8000/api/data-sources
```

## Run Backend

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Run Frontend

```bash
streamlit run frontend/app.py
```

The Voice Patient Record tab supports direct browser microphone recording. If the browser asks for permission, allow microphone access.

## API Endpoints

- `GET /health`
- `GET /api/data-sources`
- `POST /api/protocol-lookup`
- `POST /api/protocol-lookup-voice`
- `POST /api/voice-record`
- `POST /api/referral-guidance`
- `POST /api/referral-guidance-voice`

## Safety Notes

- Protocol lookup answers only use retrieved NHM context.
- If no protocol is found, the assistant asks the worker to consult the PHC Medical Officer.
- Patient record extraction never guesses missing clinical fields.
- Referral guidance recommends care level only, not diagnosis.
