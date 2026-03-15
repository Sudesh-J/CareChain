# Design Document: AI-Powered Universal Health Record Management System

## Overview

The AI-Powered Universal Health Record Management System is a production-grade healthcare platform built on a multi-agent architecture that processes multimodal medical documents, extracts structured health data, and provides AI-powered explanations through Retrieval Augmented Generation (RAG). The system prioritizes security, privacy, and safety by strictly prohibiting medical diagnosis or treatment advice.

### Core Capabilities

- Secure user authentication with role-based access control (Patient/Doctor roles)
- Multimodal document ingestion (PDF, images, DICOM) with OCR and text extraction
- Automated health timeline construction from medical reports
- RAG-powered question answering grounded in user's medical records
- AI safety validation to prevent medical advice and detect hallucinations
- Emergency QR code generation for critical health information access
- HIPAA-aligned security architecture with encryption and data isolation

### Key Design Principles

1. **Multi-Agent Architecture**: Specialized AI agents (Ingestion, Timeline, RAG, Critic) coordinated by an Orchestrator
2. **Safety-First AI**: Critic agent validates all AI outputs to prevent medical diagnosis and hallucinations
3. **Privacy by Design**: User data isolation, encryption at rest, role-based access control
4. **Semantic Search**: FAISS vector database enables accurate document retrieval for RAG
5. **Production-Ready**: Containerized deployment, monitoring, error handling, and scalability

## Architecture

### System Architecture Diagram

```mermaid
graph TB
    subgraph "Frontend Layer"
        UI[Next.js Frontend]
    end
    
    subgraph "API Layer"
        API[FastAPI Backend]
        Auth[JWT Authentication]
    end
    
    subgraph "Agent Layer"
        Orch[Orchestrator]
        IA[Ingestion Agent]
        TA[Timeline Agent]
        RA[RAG Agent]
        CA[Critic Agent]
    end
    
    subgraph "Data Layer"
        PG[(PostgreSQL)]
        FAISS[(FAISS Vector DB)]
        S3[AWS S3]
    end
    
    subgraph "External Services"
        Gemini[Gemini 2.5 Flash API]
        ST[Sentence Transformers]
    end
    
    UI --> API
    API --> Auth
    API --> Orch
    Orch --> IA
    Orch --> TA
    Orch --> RA
    RA --> CA
    IA --> PG
    IA --> FAISS
    IA --> S3
    TA --> PG
    RA --> FAISS
    RA --> Gemini
    IA --> ST
    CA --> Gemini
```

### High-Level Architecture

The system follows a layered architecture with clear separation of concerns:

1. **Frontend Layer**: Next.js application providing user interface
2. **API Layer**: FastAPI backend exposing REST endpoints with JWT authentication
3. **Agent Layer**: Specialized AI agents orchestrated for document processing and Q&A
4. **Data Layer**: PostgreSQL for structured data, FAISS for embeddings, S3 for files
5. **External Services**: Gemini API for LLM, Sentence Transformers for embeddings

### Multi-Agent Architecture

The system employs five specialized agents coordinated by an orchestrator:

**Orchestrator**
- Coordinates workflow between agents
- Manages execution state and error handling
- Implements retry logic (up to 3 attempts)
- Routes requests to appropriate agents based on operation type

**Ingestion Agent**
- Detects file type (PDF, image, DICOM)
- Extracts text using pdfplumber (PDF) or Tesseract OCR (images)
- Cleans and normalizes extracted text
- Generates embeddings using Sentence Transformers (all-MiniLM-L6-v2)
- Stores embeddings in FAISS vector database
- Chunks text into 200-500 tokens with 50 token overlap

**Timeline Agent**
- Extracts dates, test names, medications, hospital visits from reports
- Categorizes events (blood test, imaging, surgery, medication, visit)
- Maintains chronological health timeline in PostgreSQL
- Handles multiple date formats (ISO, US, European)
- Flags reports for manual review when critical data extraction fails

**RAG Agent**
- Generates query embeddings for user questions
- Performs similarity search in FAISS (retrieves chunks with score > 0.7)
- Ranks retrieved chunks by semantic similarity
- Sends top 5 chunks with question to Gemini 2.5 Flash
- Generates explanations grounded in retrieved documents
- Returns responses within 5 seconds

**Critic Agent**
- Validates RAG agent outputs for safety
- Detects medical diagnosis statements, treatment recommendations, dosage advice
- Blocks unsafe phrases ("you should", "I recommend", "you have", "diagnosis")
- Verifies responses are grounded in source documents
- Calculates grounding score (rejects if < 0.8)
- Replaces unsafe content with safe disclaimers
- Logs all safety violations for monitoring

## Components and Interfaces

### Component Interaction Flow

**Document Upload Flow**
```mermaid
sequenceDiagram
    participant User
    participant API
    participant Orch as Orchestrator
    participant IA as Ingestion Agent
    participant TA as Timeline Agent
    participant S3
    participant PG as PostgreSQL
    participant FAISS
    
    User->>API: POST /upload-report (file)
    API->>API: Validate JWT, file type, size
    API->>S3: Store file
    API->>Orch: Trigger ingestion workflow
    Orch->>IA: Process document
    IA->>IA: Detect file type
    IA->>IA: Extract text (pdfplumber/Tesseract)
    IA->>IA: Generate embeddings
    IA->>FAISS: Store embeddings
    IA->>PG: Store report metadata & text
    Orch->>TA: Extract timeline events
    TA->>PG: Query report text
    TA->>TA: Extract dates, tests, medications
    TA->>PG: Store timeline events
    TA->>Orch: Timeline updated
    Orch->>API: Processing complete
    API->>User: Success response
```

**Question Answering Flow**
```mermaid
sequenceDiagram
    participant User
    participant API
    participant Orch as Orchestrator
    participant RA as RAG Agent
    participant CA as Critic Agent
    participant FAISS
    participant Gemini
    participant PG as PostgreSQL
    
    User->>API: POST /ask-ai (question)
    API->>API: Validate JWT
    API->>Orch: Route to RAG workflow
    Orch->>RA: Process question
    RA->>RA: Generate query embedding
    RA->>FAISS: Similarity search (user_id filter)
    FAISS->>RA: Top 5 chunks (score > 0.7)
    RA->>PG: Fetch source metadata
    RA->>Gemini: Generate response (chunks + question)
    Gemini->>RA: AI explanation
    RA->>Orch: Response generated
    Orch->>CA: Validate response
    CA->>CA: Check for medical advice
    CA->>CA: Verify grounding (score > 0.8)
    CA->>Orch: Validation result
    Orch->>API: Final response
    API->>User: AI explanation
```

### API Specifications

**Authentication Endpoints**

```
POST /signup
Request Body:
{
  "name": "string",
  "email": "string",
  "password": "string",
  "role": "Patient" | "Doctor"
}
Response: 201 Created
{
  "message": "User registered successfully",
  "user_id": "uuid"
}
Errors: 400 (email exists), 422 (validation error)
```

```
POST /login
Request Body:
{
  "email": "string",
  "password": "string"
}
Response: 200 OK
{
  "access_token": "jwt_token_string",
  "token_type": "bearer",
  "user_id": "uuid",
  "role": "Patient" | "Doctor"
}
Errors: 401 (invalid credentials)
```

**Medical Report Endpoints**

```
POST /upload-report
Headers: Authorization: Bearer <jwt_token>
Request: multipart/form-data
  - file: binary (PDF, JPG, PNG, DICOM)
  - report_type: string (optional)
Response: 202 Accepted
{
  "report_id": "uuid",
  "status": "processing",
  "message": "Report uploaded successfully"
}
Errors: 400 (invalid format/size), 401 (unauthorized), 413 (file too large)
```

```
GET /reports
Headers: Authorization: Bearer <jwt_token>
Query Parameters:
  - limit: int (default 20)
  - offset: int (default 0)
Response: 200 OK
{
  "reports": [
    {
      "report_id": "uuid",
      "upload_date": "ISO8601",
      "report_type": "string",
      "summary": "string",
      "processing_status": "completed" | "processing" | "failed"
    }
  ],
  "total": int
}
```

**Timeline Endpoints**

```
GET /timeline
Headers: Authorization: Bearer <jwt_token>
Query Parameters:
  - start_date: ISO8601 (optional)
  - end_date: ISO8601 (optional)
  - event_type: string (optional filter)
Response: 200 OK
{
  "events": [
    {
      "event_id": "uuid",
      "event_date": "ISO8601",
      "event_type": "blood_test" | "imaging" | "surgery" | "medication" | "visit",
      "description": "string",
      "report_id": "uuid"
    }
  ]
}
```

**AI Question Answering Endpoints**

```
POST /ask-ai
Headers: Authorization: Bearer <jwt_token>
Request Body:
{
  "question": "string",
  "report_ids": ["uuid"] (optional - filter to specific reports)
}
Response: 200 OK
{
  "answer": "string",
  "sources": [
    {
      "report_id": "uuid",
      "report_date": "ISO8601",
      "relevance_score": float
    }
  ],
  "grounding_score": float
}
Errors: 400 (invalid question), 404 (no relevant documents), 503 (LLM unavailable)
```

**Emergency Profile Endpoints**

```
POST /generate-emergency-qr
Headers: Authorization: Bearer <jwt_token>
Response: 200 OK
{
  "qr_code_url": "string (base64 image)",
  "access_token": "encrypted_string",
  "expires_at": "ISO8601"
}
```

```
GET /emergency-profile
Query Parameters:
  - token: encrypted_string
Response: 200 OK
{
  "blood_group": "string",
  "allergies": ["string"],
  "current_medications": ["string"],
  "emergency_contacts": [
    {
      "name": "string",
      "phone": "string",
      "relationship": "string"
    }
  ]
}
Errors: 401 (invalid/expired token)
```

## Data Models

### Database Schema

**PostgreSQL Schema**

```sql
-- Users table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL CHECK (role IN ('Patient', 'Doctor')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_users_email ON users(email);

-- Reports table
CREATE TABLE reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    file_path VARCHAR(500) NOT NULL,
    report_type VARCHAR(100),
    upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    report_date DATE,
    extracted_text TEXT,
    summary TEXT,
    processing_status VARCHAR(50) DEFAULT 'processing' 
        CHECK (processing_status IN ('processing', 'completed', 'failed')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_reports_user_id ON reports(user_id);
CREATE INDEX idx_reports_upload_date ON reports(upload_date);
CREATE INDEX idx_reports_report_date ON reports(report_date);

-- Timeline events table
CREATE TABLE timeline_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    report_id UUID REFERENCES reports(id) ON DELETE SET NULL,
    event_date DATE NOT NULL,
    event_type VARCHAR(50) NOT NULL 
        CHECK (event_type IN ('blood_test', 'imaging', 'surgery', 'medication', 'visit', 'other')),
    description TEXT NOT NULL,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_timeline_user_id ON timeline_events(user_id);
CREATE INDEX idx_timeline_event_date ON timeline_events(event_date);
CREATE INDEX idx_timeline_event_type ON timeline_events(event_type);

-- Embeddings table (metadata only, vectors stored in FAISS)
CREATE TABLE embeddings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id UUID NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    text_chunk TEXT NOT NULL,
    chunk_index INT NOT NULL,
    faiss_index INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_embeddings_report_id ON embeddings(report_id);
CREATE INDEX idx_embeddings_faiss_index ON embeddings(faiss_index);

-- Emergency profiles table
CREATE TABLE emergency_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blood_group VARCHAR(10),
    allergies JSONB,
    current_medications JSONB,
    emergency_contacts JSONB,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_emergency_profiles_user_id ON emergency_profiles(user_id);

-- Emergency access tokens table
CREATE TABLE emergency_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    encrypted_token VARCHAR(500) UNIQUE NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_emergency_tokens_encrypted_token ON emergency_tokens(encrypted_token);
CREATE INDEX idx_emergency_tokens_expires_at ON emergency_tokens(expires_at);

-- Audit log table
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50),
    resource_id UUID,
    ip_address INET,
    user_agent TEXT,
    status VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_logs_user_id ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_created_at ON audit_logs(created_at);
CREATE INDEX idx_audit_logs_action ON audit_logs(action);
```

### FAISS Vector Database Structure

**Index Configuration**
- Index Type: IndexFlatL2 (exact search for accuracy)
- Dimension: 384 (all-MiniLM-L6-v2 embedding size)
- Distance Metric: L2 (Euclidean distance)
- User Isolation: Separate FAISS index per user or metadata filtering

**Vector Storage Format**
```python
{
    "faiss_index": int,           # Position in FAISS index
    "user_id": str,               # For filtering
    "report_id": str,             # Source report
    "chunk_index": int,           # Position in original document
    "text_chunk": str,            # Original text
    "embedding": np.array(384)    # Vector representation
}
```

**Retrieval Strategy**
1. Generate query embedding using same Sentence Transformer model
2. Filter by user_id to enforce data isolation
3. Perform similarity search with k=10 initial retrieval
4. Filter results by similarity threshold (> 0.7)
5. Return top 5 chunks with highest scores
6. Include source metadata (report_id, report_date) for citation

### Data Flow Patterns

**Write Path (Document Ingestion)**
1. User uploads file → API validates → S3 storage
2. Orchestrator triggers Ingestion Agent
3. Text extraction (pdfplumber/Tesseract) → PostgreSQL
4. Text chunking (200-500 tokens, 50 overlap)
5. Embedding generation (Sentence Transformers) → FAISS
6. Metadata storage → PostgreSQL embeddings table
7. Timeline Agent extracts events → PostgreSQL timeline_events
8. Status update → reports.processing_status = 'completed'

**Read Path (Question Answering)**
1. User submits question → API validates JWT
2. RAG Agent generates query embedding
3. FAISS similarity search (filtered by user_id)
4. Retrieve top 5 chunks with metadata from PostgreSQL
5. Construct prompt with chunks + question
6. Gemini API generates response
7. Critic Agent validates (safety + grounding)
8. Return response with source citations

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: User Registration Creates Account

*For any* valid registration data (name, email, password, role), submitting registration should create a new user account with hashed password and return a confirmation message.

**Validates: Requirements 1.1, 1.3, 1.5**

### Property 2: Email Uniqueness Enforcement

*For any* email address already in the system, attempting to register with that email should fail and return an error message.

**Validates: Requirements 1.2, 1.6**

### Property 3: Role Validation

*For any* registration attempt, only "Patient" and "Doctor" roles should be accepted; any other role value should be rejected.

**Validates: Requirements 1.4**

### Property 4: JWT Generation and Structure

*For any* valid login credentials, the system should generate a JWT token containing user ID, role information, and an expiration timestamp.

**Validates: Requirements 2.1, 2.3, 2.4**

### Property 5: Authentication Validation

*For any* login attempt, the system should validate credentials using secure constant-time comparison and return an error for invalid credentials.

**Validates: Requirements 2.2, 2.5, 2.6**

### Property 6: JWT Verification on API Requests

*For any* API request to protected endpoints, the system should verify the JWT token and reject requests with invalid or expired tokens.

**Validates: Requirements 3.1, 3.4**

### Property 7: Patient Data Isolation

*For any* patient user, all database queries and API requests should only return data belonging to that user; cross-patient data access should be prevented.

**Validates: Requirements 3.2, 17.1, 17.2, 17.4**

### Property 8: Doctor Permission Enforcement

*For any* doctor user attempting to access patient records, access should only be granted if explicit permission exists.

**Validates: Requirements 3.3**

### Property 9: Role-Based Authorization

*For any* API request, the system should enforce role-based permissions and reject requests lacking required permissions.

**Validates: Requirements 3.5**

### Property 10: File Format Validation

*For any* file upload, the system should accept only PDF, JPG, PNG, and DICOM formats, rejecting unsupported formats with an error.

**Validates: Requirements 4.1, 4.6**

### Property 11: File Size Validation

*For any* file upload, the system should validate file size before processing and reject oversized files with an error.

**Validates: Requirements 4.2, 4.7**

### Property 12: Document Upload and Storage

*For any* successfully uploaded file, the system should store it in S3, create a database record linking it to the user, and trigger the Ingestion Agent.

**Validates: Requirements 4.3, 4.4, 4.5**

### Property 13: Text Extraction by File Type

*For any* PDF document, text extraction should use pdfplumber; for any image document, text extraction should use Tesseract OCR.

**Validates: Requirements 5.1, 5.2, 21.2, 21.3**

### Property 14: Text Extraction and Storage

*For any* uploaded document, extracted text should be cleaned, normalized, and stored in PostgreSQL with graceful error handling.

**Validates: Requirements 5.3, 5.4, 5.5, 5.6**

### Property 15: Embedding Generation Pipeline

*For any* extracted text, the system should split it into chunks (200-500 tokens with 50 token overlap), generate embeddings using Sentence Transformers, and store them in FAISS with metadata linking to source report.

**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

### Property 16: Timeline Event Extraction

*For any* processed medical report, the Timeline Agent should extract dates, test names, medications, hospital visits, categorize events by type, and store them chronologically.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

### Property 17: Timeline Chronological Ordering

*For any* timeline request, events should be returned sorted by date in chronological order.

**Validates: Requirements 7.6**

### Property 18: Multi-Format Date Parsing

*For any* date in ISO, US, or European format within a medical report, the Timeline Agent should correctly parse and extract it.

**Validates: Requirements 8.5**

### Property 19: Extraction Failure Flagging

*For any* report where critical data cannot be extracted, the Timeline Agent should flag it for manual review.

**Validates: Requirements 8.6**

### Property 20: RAG Retrieval Pipeline

*For any* user question, the RAG Agent should generate a query embedding, perform similarity search in FAISS (filtered by user_id), retrieve chunks with score > 0.7, and send the top 5 chunks to the LLM.

**Validates: Requirements 9.1, 9.2, 9.3, 10.1, 10.2, 10.3**

### Property 21: Response Grounding

*For any* AI-generated explanation, it should be grounded in retrieved document content with source metadata included.

**Validates: Requirements 9.5, 10.4**

### Property 22: No Relevant Documents Handling

*For any* question where no chunks with similarity score > 0.7 are found, the system should inform the user that no relevant information exists.

**Validates: Requirements 10.5**

### Property 23: Critic Agent Safety Validation

*For any* RAG-generated response, the Critic Agent should validate it and detect/block medical diagnosis statements, treatment recommendations, and medication dosage advice.

**Validates: Requirements 11.1, 11.2, 11.3, 11.4**

### Property 24: Unsafe Phrase Detection

*For any* response containing phrases like "you should", "I recommend", "you have", or "diagnosis", the Critic Agent should flag and block it.

**Validates: Requirements 11.7**

### Property 25: Unsafe Content Replacement

*For any* response detected as unsafe, the Critic Agent should replace it with a safe disclaimer.

**Validates: Requirements 11.6**

### Property 26: Grounding Score Validation

*For any* generated response, the Critic Agent should calculate a grounding score by comparing against source documents, reject responses with score < 0.8, and request regeneration.

**Validates: Requirements 11.5, 12.1, 12.2, 12.3, 12.4, 12.5**

### Property 27: Hallucination Detection Logging

*For any* hallucination detection event, the system should log it for monitoring purposes.

**Validates: Requirements 12.6**

### Property 28: Emergency QR Generation

*For any* emergency QR request, the system should generate a unique encrypted access token, encode it in a URL, generate a QR code image, and set expiration to 1 year.

**Validates: Requirements 13.1, 13.2, 13.3, 13.6**

### Property 29: Emergency Profile Data Completeness

*For any* emergency profile access, the system should return blood group, allergies, current medications, and emergency contacts (read-only).

**Validates: Requirements 13.4, 13.5, 14.2**

### Property 30: Emergency Access Without Authentication

*For any* valid emergency QR token, access should be granted without requiring user authentication, but full medical history should not be exposed.

**Validates: Requirements 14.3, 14.6**

### Property 31: Emergency Access Validation and Logging

*For any* emergency QR scan, the system should validate the token, log the access event with timestamp, and return an error for expired/invalid tokens.

**Validates: Requirements 14.1, 14.4, 14.5**

### Property 32: Orchestrator Workflow Coordination

*For any* document upload, the Orchestrator should invoke Ingestion Agent then Timeline Agent in sequence; for any question, it should invoke RAG Agent then Critic Agent in sequence.

**Validates: Requirements 15.1, 15.2, 15.3**

### Property 33: Orchestrator Retry Logic

*For any* agent failure, the Orchestrator should retry up to 3 times before reporting failure, while maintaining execution state.

**Validates: Requirements 15.4, 15.5, 15.6**

### Property 34: Secure File Storage

*For any* uploaded medical report file, it should be stored in AWS S3 with AES-256 encryption at rest, unique non-enumerable file path, and access via signed URLs with expiration (never direct URLs).

**Validates: Requirements 16.1, 16.2, 16.3, 16.5, 16.6**

### Property 35: S3 Access Control

*For any* S3 file access attempt, access control should be enforced based on user identity.

**Validates: Requirements 16.4**

### Property 36: Vector Database User Isolation

*For any* embedding stored in FAISS, it should be isolated by user, and similarity searches should filter results by user_id.

**Validates: Requirements 17.3**

### Property 37: Data Access Auditing

*For any* data access attempt, the system should audit it; for any unauthorized access attempt, it should log the event and deny access.

**Validates: Requirements 17.5, 17.6**

### Property 38: Foreign Key Referential Integrity

*For any* related data across tables (reports to users, timeline events to users/reports, embeddings to reports), foreign key constraints should be enforced to maintain referential integrity.

**Validates: Requirements 18.5**

### Property 39: HTTP Status Code Compliance

*For any* API response, appropriate HTTP status codes should be returned (200 for success, 400 for bad request, 401 for unauthorized, 403 for forbidden, 500 for server error).

**Validates: Requirements 19.7**

### Property 40: LLM Configuration

*For any* LLM API call, the system should use Gemini 2.5 Flash, include safety prompts prohibiting medical advice, set temperature to 0.3, and limit response length to 500 tokens.

**Validates: Requirements 20.1, 20.2, 20.3, 20.4**

### Property 41: LLM API Error Handling

*For any* LLM API rate limit error, the system should apply exponential backoff; for any API unavailability, it should return a service unavailable error.

**Validates: Requirements 20.5, 20.6**

### Property 42: Document Processing Pipeline

*For any* uploaded document, the system should automatically detect file type, route to appropriate extraction tool, execute extraction → embedding generation → timeline update in sequence, update processing status, and notify the user upon completion.

**Validates: Requirements 21.1, 21.4, 21.5, 21.6**

### Property 43: Text Extraction Accuracy

*For any* supported file format (PDF, JPG, PNG, DICOM), uploading a document then retrieving its extracted text should preserve content accuracy above 95%.

**Validates: Requirements 24.2**

### Property 44: Extraction Quality Monitoring

*For any* text extraction, quality metrics should be logged; if accuracy falls below 90%, administrators should be alerted.

**Validates: Requirements 24.4, 24.5**

### Property 45: RAG Retrieval Accuracy

*For any* test question with known relevant documents, the RAG Agent should retrieve the correct document in the top 5 results with minimum 80% recall.

**Validates: Requirements 25.2, 25.4**

### Property 46: Retrieval Quality Monitoring

*For any* retrieval quality degradation, the system should alert administrators.

**Validates: Requirements 25.5**

## Error Handling

### Error Categories

**Authentication Errors (401)**
- Invalid credentials during login
- Missing or malformed JWT token
- Expired JWT token
- Token signature verification failure

**Authorization Errors (403)**
- Patient attempting to access another patient's records
- Doctor attempting to access records without permission
- Role-based permission violations

**Validation Errors (400)**
- Invalid email format during registration
- Duplicate email during registration
- Unsupported file format during upload
- File size exceeds limits
- Missing required fields in API requests
- Invalid date formats in timeline queries

**Not Found Errors (404)**
- No relevant documents found for RAG query
- Report ID does not exist
- User ID does not exist
- Timeline event not found

**Service Errors (503)**
- Gemini API unavailable
- FAISS vector database connection failure
- S3 storage service unavailable
- PostgreSQL database connection failure

**Processing Errors (500)**
- Text extraction failure (OCR/PDF parsing)
- Embedding generation failure
- Timeline extraction failure
- Unexpected agent failures
- Database constraint violations

### Error Handling Strategies

**Retry with Exponential Backoff**
- LLM API rate limits: retry with exponential backoff (1s, 2s, 4s, 8s)
- Transient network failures: retry up to 3 times
- Agent execution failures: Orchestrator retries up to 3 times

**Graceful Degradation**
- If Timeline Agent fails to extract dates: flag report for manual review, continue processing
- If OCR quality is low: log warning, store extracted text anyway, alert if below 90%
- If no relevant documents found: return informative message instead of error

**Circuit Breaker Pattern**
- If Gemini API fails repeatedly: open circuit, return cached responses or service unavailable
- If FAISS search fails: fall back to PostgreSQL full-text search
- Monitor failure rates and automatically disable failing components

**Error Logging and Monitoring**
- All errors logged with timestamp, user_id, request_id, stack trace
- Critical errors (security violations, data corruption) trigger immediate alerts
- Error metrics tracked: rate, type, affected users
- Audit log for all authentication/authorization failures

**User-Facing Error Messages**
- Never expose internal implementation details or stack traces
- Provide actionable guidance: "File format not supported. Please upload PDF, JPG, PNG, or DICOM."
- For security errors: generic messages to prevent information leakage
- Include support contact for unrecoverable errors

**Data Integrity Protection**
- Database transactions for multi-step operations (upload + metadata creation)
- Rollback on failure to maintain consistency
- Foreign key constraints prevent orphaned records
- Validation before database writes

**Safety-Critical Error Handling**
- If Critic Agent fails: default to blocking the response (fail-safe)
- If grounding score cannot be calculated: reject the response
- If medical advice detected: always replace with disclaimer, never allow through
- Log all safety violations for review and model improvement

### Error Recovery Procedures

**Document Processing Failures**
1. Mark report status as 'failed' in database
2. Log detailed error information
3. Notify user with actionable message
4. Allow user to retry upload
5. Admin dashboard shows failed processing for investigation

**RAG Pipeline Failures**
1. If retrieval fails: inform user no relevant documents found
2. If LLM fails: return service unavailable, suggest retry
3. If Critic Agent blocks response: return safe disclaimer
4. Log all failures for analysis

## Testing Strategy

### Dual Testing Approach

The system employs both unit testing and property-based testing for comprehensive coverage:

**Unit Tests**: Verify specific examples, edge cases, error conditions, and integration points
**Property Tests**: Verify universal properties across all inputs through randomization

Both approaches are complementary and necessary. Unit tests catch concrete bugs in specific scenarios, while property tests verify general correctness across a wide input space.

### Property-Based Testing Configuration

**Framework**: Hypothesis (Python) for backend testing
**Minimum Iterations**: 100 runs per property test (due to randomization)
**Tagging Convention**: Each property test must reference its design document property

Tag format: `# Feature: ai-health-record-system, Property {number}: {property_text}`

Example:
```python
@given(st.text(min_size=1), st.emails(), st.text(min_size=8))
def test_user_registration_creates_account(name, email, password):
    # Feature: ai-health-record-system, Property 1: User Registration Creates Account
    # For any valid registration data, submitting registration should create account
    ...
```

### Test Coverage by Component

**Authentication & Authorization (Properties 1-9)**
- Unit tests: specific login/signup scenarios, JWT expiration edge cases
- Property tests: all valid/invalid credential combinations, role-based access enforcement
- Security tests: timing attack resistance, token tampering detection

**Document Upload & Processing (Properties 10-15, 42-44)**
- Unit tests: specific file formats, size limits, S3 upload failures
- Property tests: all supported formats preserve content accuracy, extraction quality
- Integration tests: end-to-end upload → extraction → embedding → storage pipeline
- Performance tests: large file handling, concurrent uploads

**Timeline Extraction (Properties 16-19)**
- Unit tests: specific date formats, medical entity examples
- Property tests: date parsing across all formats, chronological ordering
- Accuracy tests: extraction accuracy on labeled medical report datasets
- Edge cases: reports with no dates, ambiguous dates, multiple date formats

**RAG Pipeline (Properties 20-22, 45-46)**
- Unit tests: specific questions and expected retrievals, empty result handling
- Property tests: retrieval accuracy across all questions, user isolation in search
- Integration tests: end-to-end question → retrieval → generation → response
- Performance tests: query latency under load, FAISS index performance

**AI Safety & Validation (Properties 23-27)**
- Unit tests: specific unsafe phrases, known medical advice patterns
- Property tests: all responses validated, grounding scores calculated correctly
- Adversarial tests: attempts to bypass safety filters, prompt injection attacks
- Regression tests: previously detected unsafe outputs remain blocked

**Emergency QR (Properties 28-31)**
- Unit tests: QR generation, token expiration, specific access scenarios
- Property tests: all tokens validate correctly, data completeness
- Security tests: token encryption strength, unauthorized access prevention
- Integration tests: QR generation → scanning → profile retrieval

**Orchestration & Error Handling (Properties 32-33, 41)**
- Unit tests: specific agent failure scenarios, retry logic
- Property tests: all workflows execute in correct sequence, retry limits enforced
- Chaos tests: random agent failures, network interruptions
- State management tests: workflow state persistence and recovery

**Data Isolation & Security (Properties 7, 34-37)**
- Unit tests: specific cross-user access attempts, SQL injection attempts
- Property tests: all queries filtered by user_id, all access audited
- Security tests: authorization bypass attempts, enumeration attacks
- Penetration tests: comprehensive security assessment

### Test Data Strategy

**Synthetic Medical Reports**
- Generate realistic medical reports with known entities (dates, tests, medications)
- Use templates with randomized values for property testing
- Include edge cases: malformed dates, missing information, unusual formats

**Anonymized Real Data**
- Use de-identified medical reports for accuracy testing (with proper consent/licensing)
- Measure extraction accuracy against human-labeled ground truth
- Test OCR on real scanned documents with varying quality

**Question-Answer Pairs**
- Curated dataset of medical questions with known relevant documents
- Use for RAG retrieval accuracy testing (recall@5, precision)
- Include questions with no relevant documents (negative cases)

**Adversarial Examples**
- Prompts attempting to elicit medical advice
- Inputs designed to bypass safety filters
- Malformed inputs to test error handling

### Testing Environments

**Local Development**
- Docker Compose with all services
- Mock LLM API for fast iteration
- Small test datasets for quick feedback

**Staging**
- Production-like infrastructure on AWS
- Real Gemini API integration
- Larger test datasets
- Performance and load testing

**Production**
- Continuous monitoring and alerting
- Canary deployments for risky changes
- A/B testing for model improvements
- Real-time error tracking

### Continuous Integration

**Pre-commit Hooks**
- Linting (black, flake8, mypy for Python)
- Unit tests for changed files
- Security scanning (bandit)

**CI Pipeline (GitHub Actions)**
- All unit tests (< 5 minutes)
- Property tests with 100 iterations (< 15 minutes)
- Integration tests (< 10 minutes)
- Security scans and dependency checks
- Code coverage reporting (target: > 80%)

**Nightly Builds**
- Extended property tests with 1000 iterations
- Full integration test suite
- Performance benchmarks
- Security penetration tests

### Monitoring and Observability

**Metrics to Track**
- API latency (p50, p95, p99)
- Error rates by endpoint and error type
- Document processing success/failure rates
- Text extraction accuracy scores
- RAG retrieval precision and recall
- Critic Agent block rate (safety violations)
- LLM API usage and costs

**Alerting Thresholds**
- Error rate > 5%: warning
- Error rate > 10%: critical
- API latency p95 > 10s: warning
- Extraction accuracy < 90%: warning
- Safety violation detected: immediate alert
- Unauthorized access attempt: immediate alert

**Logging Strategy**
- Structured JSON logs with correlation IDs
- Log levels: DEBUG (development), INFO (production), ERROR (always)
- Sensitive data (passwords, tokens) never logged
- Audit logs for all authentication, authorization, and data access events
- Retention: 90 days for application logs, 1 year for audit logs

### Quality Metrics

**Code Quality**
- Code coverage > 80%
- No critical security vulnerabilities
- All public APIs documented
- Type hints for all Python functions

**System Quality**
- Text extraction accuracy > 95%
- RAG retrieval recall@5 > 80%
- API availability > 99.5%
- Response time p95 < 5 seconds
- Zero medical advice incidents
