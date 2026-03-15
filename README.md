# AI Health Record Management System

An AI-powered platform for managing personal medical records. Upload reports (PDF, JPG, PNG, DICOM), get a visual health timeline, ask questions via an AI chat assistant, and generate emergency QR codes with critical health info.

## Tech Stack

- **Backend**: FastAPI (Python 3.11+), PostgreSQL, SQLAlchemy, FAISS, Sentence Transformers, Gemini 2.5 Flash
- **Frontend**: Next.js 14, TypeScript, Tailwind CSS
- **Storage**: AWS S3

## Prerequisites

- Python 3.11+
- Node.js 18+
- PostgreSQL 14+
- Tesseract OCR ([install guide](https://github.com/tesseract-ocr/tesseract#installing-tesseract))
- AWS account (for S3 file storage)
- Google Gemini API key ([get one here](https://makersuite.google.com/app/apikey))

## Setup

### 1. Clone the repo

```bash
git clone <your-repo-url>
cd <repo-folder>
```

### 2. Backend

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and fill in: DATABASE_URL, SECRET_KEY, AWS_*, GEMINI_API_KEY
```

Generate a secret key:
```bash
openssl rand -hex 32
```

Run database migrations:
```bash
alembic upgrade head
```

Start the backend:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs available at `http://localhost:8000/docs`

### 3. Frontend

```bash
cd frontend
npm install
```

Create `frontend/.env.local`:
```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Start the frontend:
```bash
npm run dev
```

Open `http://localhost:3000`

## Environment Variables

See `backend/.env.example` for the full list. Key ones to set:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | JWT signing key (generate with `openssl rand -hex 32`) |
| `AWS_ACCESS_KEY_ID` | AWS credentials for S3 |
| `AWS_SECRET_ACCESS_KEY` | AWS credentials for S3 |
| `S3_BUCKET_NAME` | S3 bucket for file storage |
| `GEMINI_API_KEY` | Google Gemini API key for AI chat |

## Features

- **Upload**: PDF, JPG, PNG, DICOM medical reports (up to 50MB)
- **Timeline**: Auto-extracted health events with date filtering
- **AI Chat**: Ask questions about your records, grounded in your documents
- **Emergency QR**: Generate a QR code with critical health info for emergency access
