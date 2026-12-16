# Adaptive Privacy-Aware AI Assistant for Personal Documents

> **Adaptive Privacy-Aware AI Assistant for Personal Documents Using Local Intelligence and Dynamic Data Protection**

A full-stack, local-first, privacy-preserving document intelligence platform combining **FastAPI**, **React + Tailwind CSS**, **SQLite + SQLAlchemy**, **AES-256-GCM encryption**, **Microsoft Presidio PII detection**, **FAISS + Sentence Transformers (`all-MiniLM-L6-v2`)**, and **local Ollama (Llama 3.2)** inference.

---

## Core Architecture & Features

- **100% Local AI Processing**: Document parsing, embeddings, vector retrieval, PII redaction, and LLM inference run locally without transmitting personal documents to external cloud AI APIs.
- **Adaptive Privacy Engine (`backend/app/privacy/engine.py`)**:
  - Detects `NAME`, `EMAIL`, `PHONE_NUMBER`, `ADDRESS`, `BANK_ACCOUNT`, and `GOVERNMENT_ID` using Microsoft Presidio + custom structured recognizers.
  - Calculates **Sensitivity Score** = `MIN(100, Sum of detected entity weights)` using configurable weights (`Name: 5`, `Email: 10`, `Phone Number: 15`, `Address: 20`, `Bank Account: 30`, `Government ID: 30`).
  - Classifies risk: **Low (0–30)**, **Medium (31–60)**, **High (61–100)**.
  - Applies dynamic policy modes (`low`, `medium`, `high`, `custom`) and optional reversible tokenization prior to LLM inference.
- **Security & Encryption (`backend/app/security/`)**:
  - **AES-256-GCM** authenticated encryption at rest for uploaded documents and stored FAISS chunk metadata.
  - **bcrypt** password hashing and **JWT** bearer authentication with user-level document isolation and RBAC.
  - Comprehensive non-PII security audit logging (`AuditLogs` table).
- **Local RAG Pipeline (`backend/app/ai/`)**:
  - Extracts page-level text via PyMuPDF (with Tesseract OCR fallback for scanned PDFs), `python-docx`, and UTF-8 TXT.
  - Generates normalized embeddings via `all-MiniLM-L6-v2`, indexes in per-user FAISS CPU indices, applies active privacy masking to retrieved chunks, and queries local **Ollama (`llama3.2`)** with source/page citations.
  - Purges encrypted files and rebuilds/removes FAISS vectors upon document deletion.
- **Research Evaluation Suite (`backend/app/routes/evaluation.py`)**:
  - Computes real PII Precision, Recall, F1, Classification Accuracy, AES-256 encryption/decryption latency, embedding retrieval cosine similarity, and policy-mode masking comparison.

---

## Project Structure

```text
adaptive-privacy-ai/
├── frontend/                  # React 18 + Vite + Tailwind CSS + Recharts + Lucide
│   └── src/
│       ├── components/
│       ├── hooks/
│       ├── layouts/
│       ├── pages/
│       └── services/
├── backend/                   # FastAPI + SQLAlchemy + Presidio + FAISS + Cryptography
│   ├── app/
│   │   ├── ai/                # SentenceTransformers, FAISS store, Ollama client, RAG
│   │   ├── database/          # SQLite engine & session management
│   │   ├── document/          # PyMuPDF, python-docx, Tesseract OCR, chunker
│   │   ├── models/            # SQLAlchemy ORM tables
│   │   ├── privacy/           # Adaptive Privacy Engine & sensitivity scoring
│   │   ├── routes/            # Auth, Documents, Privacy, Chat, Dashboard, Security, Eval
│   │   ├── schemas/           # Pydantic v2 contracts
│   │   ├── security/          # AES-256-GCM, bcrypt, JWT, RBAC, audit helper
│   │   └── utils/
│   ├── storage/               # Encrypted uploads, FAISS indices, SQLite DB
│   ├── tests/                 # End-to-end pytest suite
│   ├── .env.example
│   └── requirements.txt
└── sample_data/               # 3 synthetic demo documents (Low, Medium, High sensitivity)
```

---

## Setup & Running Locally

### 1. Backend Setup

```powershell
cd adaptive-privacy-ai/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

Configure environment variables by copying `.env.example` to `.env` and setting secure `JWT_SECRET_KEY` and `AES_MASTER_KEY` values.

Start the FastAPI backend:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Local Ollama Setup (Optional for Live LLM Generation)

Install [Ollama](https://ollama.com/) and pull Llama 3.2 locally:

```powershell
ollama pull llama3.2:1b
ollama serve
```

> If Ollama is not running, the system does **not** fabricate AI responses—it executes retrieval and privacy masking locally and surfaces an explicit connection status message.

### 3. Frontend Setup

```powershell
cd adaptive-privacy-ai/frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173` in your browser.

---

## Running Automated Tests

```powershell
cd adaptive-privacy-ai/backend
.\.venv\Scripts\pytest.exe -v
```
