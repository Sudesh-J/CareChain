# Requirements Document

## Introduction

The AI-Powered Universal Health Record Management System is a production-grade healthcare platform that enables users to securely store, organize, and understand their medical records through AI-powered explanations. The system uses a multi-agent architecture to process multimodal medical documents (PDFs, images, MRI scans), extract structured health data, build chronological timelines, and provide informational explanations through Retrieval Augmented Generation (RAG). The system strictly prohibits medical diagnosis or treatment advice, focusing solely on educational explanations of existing medical records.

## Glossary

- **System**: The AI-Powered Universal Health Record Management System
- **User**: A registered person using the system (Patient or Doctor role)
- **Patient**: A user role with access to their own medical records
- **Doctor**: A user role with potential access to patient records (with permission)
- **Medical_Report**: A document containing medical information (PDF, image, or MRI scan)
- **Ingestion_Agent**: AI agent responsible for document upload, file type detection, OCR, text extraction, and storage
- **Timeline_Agent**: AI agent that extracts structured data and maintains chronological health timeline
- **RAG_Agent**: AI agent that handles question-answering using Retrieval Augmented Generation
- **Critic_Agent**: AI agent that validates AI outputs, detects hallucinations, and prevents medical advice
- **Orchestrator**: Component that coordinates all AI agents and workflow
- **Health_Timeline**: Chronological sequence of medical events extracted from reports
- **Emergency_QR**: QR code providing read-only access to critical health information
- **Vector_Database**: FAISS database storing document embeddings for semantic search
- **JWT_Token**: JSON Web Token used for authentication
- **RAG**: Retrieval Augmented Generation - technique combining document retrieval with LLM generation

## Requirements

### Requirement 1: User Registration

**User Story:** As a new user, I want to register an account with my role, so that I can access the health record system.

#### Acceptance Criteria

1. WHEN a user submits registration with name, email, password, and role, THE System SHALL create a new user account
2. THE System SHALL validate that the email address is unique
3. THE System SHALL hash the password before storage
4. THE System SHALL support two roles: Patient and Doctor
5. WHEN registration is successful, THE System SHALL return a confirmation message
6. IF the email already exists, THEN THE System SHALL return an error message

### Requirement 2: User Authentication

**User Story:** As a registered user, I want to log in securely, so that I can access my medical records.

#### Acceptance Criteria

1. WHEN a user submits valid credentials, THE System SHALL generate a JWT_Token
2. THE System SHALL validate email and password against stored credentials
3. THE JWT_Token SHALL include user ID and role information
4. THE JWT_Token SHALL expire after a defined period
5. IF credentials are invalid, THEN THE System SHALL return an authentication error
6. THE System SHALL use secure password comparison to prevent timing attacks

### Requirement 3: Role-Based Access Control

**User Story:** As a system administrator, I want role-based access control, so that users can only access authorized resources.

#### Acceptance Criteria

1. WHEN a user makes an API request, THE System SHALL verify the JWT_Token
2. THE System SHALL enforce that Patients can only access their own medical records
3. THE System SHALL enforce that Doctors can access patient records only with explicit permission
4. IF a JWT_Token is invalid or expired, THEN THE System SHALL return an authorization error
5. THE System SHALL reject requests that lack required role permissions

### Requirement 4: Medical Report Upload

**User Story:** As a patient, I want to upload my medical reports, so that I can store and organize my health records.

#### Acceptance Criteria

1. WHEN a user uploads a file, THE System SHALL accept PDF, JPG, PNG, and DICOM formats
2. THE System SHALL validate file type and size before processing
3. THE System SHALL store uploaded files securely in AWS S3
4. THE System SHALL create a database record linking the file to the user
5. WHEN upload is successful, THE System SHALL trigger the Ingestion_Agent
6. IF the file format is unsupported, THEN THE System SHALL return a format error
7. IF the file exceeds size limits, THEN THE System SHALL return a size error

### Requirement 5: Document Text Extraction

**User Story:** As a patient, I want my uploaded documents to be automatically processed, so that the text content is available for AI analysis.

#### Acceptance Criteria

1. WHEN a PDF Medical_Report is uploaded, THE Ingestion_Agent SHALL extract text using pdfplumber
2. WHEN an image Medical_Report is uploaded, THE Ingestion_Agent SHALL extract text using Tesseract OCR
3. THE Ingestion_Agent SHALL clean and normalize extracted text
4. THE Ingestion_Agent SHALL store extracted text in the PostgreSQL database
5. THE Ingestion_Agent SHALL handle extraction errors gracefully
6. IF text extraction fails, THEN THE Ingestion_Agent SHALL log the error and notify the user

### Requirement 6: Document Embedding Generation

**User Story:** As a system, I want to generate embeddings for medical report text, so that semantic search can be performed for RAG.

#### Acceptance Criteria

1. WHEN text is extracted from a Medical_Report, THE Ingestion_Agent SHALL split text into chunks
2. THE Ingestion_Agent SHALL generate embeddings using Sentence Transformers
3. THE Ingestion_Agent SHALL store embeddings in the FAISS Vector_Database
4. THE Ingestion_Agent SHALL link each embedding to its source report and text chunk
5. THE System SHALL maintain chunk size between 200 and 500 tokens with 50 token overlap

### Requirement 7: Health Timeline Construction

**User Story:** As a patient, I want an automatic chronological timeline of my health events, so that I can see my medical history at a glance.

#### Acceptance Criteria

1. WHEN a Medical_Report is processed, THE Timeline_Agent SHALL extract dates from the report
2. THE Timeline_Agent SHALL extract test names, hospital visits, and medications
3. THE Timeline_Agent SHALL categorize events by type (blood test, imaging, surgery, medication, visit)
4. THE Timeline_Agent SHALL store timeline events in chronological order
5. THE Timeline_Agent SHALL update the Health_Timeline when new reports are added
6. WHEN a user requests their timeline, THE System SHALL return events sorted by date

### Requirement 8: Timeline Data Extraction

**User Story:** As a patient, I want structured data extracted from my reports, so that my timeline is accurate and comprehensive.

#### Acceptance Criteria

1. THE Timeline_Agent SHALL extract report dates with at least 90% accuracy
2. THE Timeline_Agent SHALL identify medical test types from report content
3. THE Timeline_Agent SHALL extract medication names and dosages
4. THE Timeline_Agent SHALL identify hospital or clinic names
5. THE Timeline_Agent SHALL handle multiple date formats (ISO, US, European)
6. IF critical data cannot be extracted, THEN THE Timeline_Agent SHALL flag the report for manual review

### Requirement 9: AI Question Answering

**User Story:** As a patient, I want to ask questions about my medical reports, so that I can understand my health information better.

#### Acceptance Criteria

1. WHEN a user submits a question, THE RAG_Agent SHALL retrieve relevant text chunks from the Vector_Database
2. THE RAG_Agent SHALL rank retrieved chunks by semantic similarity
3. THE RAG_Agent SHALL send the top 5 relevant chunks with the question to the LLM
4. THE RAG_Agent SHALL use Gemini 2.5 Flash API for response generation
5. THE RAG_Agent SHALL generate explanations grounded in the retrieved document content
6. THE System SHALL return the AI-generated explanation to the user within 5 seconds

### Requirement 10: RAG Retrieval Pipeline

**User Story:** As a system, I want accurate document retrieval, so that AI explanations are based on relevant medical records.

#### Acceptance Criteria

1. WHEN a question is received, THE RAG_Agent SHALL generate a query embedding
2. THE RAG_Agent SHALL perform similarity search in the FAISS Vector_Database
3. THE RAG_Agent SHALL retrieve chunks with similarity score above 0.7
4. THE RAG_Agent SHALL include source report metadata with retrieved chunks
5. IF no relevant chunks are found, THEN THE RAG_Agent SHALL inform the user that no relevant information exists

### Requirement 11: AI Safety Validation

**User Story:** As a system administrator, I want AI outputs validated for safety, so that the system never provides medical diagnosis or treatment advice.

#### Acceptance Criteria

1. WHEN the RAG_Agent generates a response, THE Critic_Agent SHALL validate the output
2. THE Critic_Agent SHALL detect and block medical diagnosis statements
3. THE Critic_Agent SHALL detect and block treatment recommendations
4. THE Critic_Agent SHALL detect and block medication dosage advice
5. THE Critic_Agent SHALL verify that responses are grounded in source documents
6. IF unsafe content is detected, THEN THE Critic_Agent SHALL replace the response with a safe disclaimer
7. THE Critic_Agent SHALL flag responses containing phrases like "you should", "I recommend", "you have", "diagnosis"

### Requirement 12: Hallucination Detection

**User Story:** As a patient, I want AI explanations to be factually grounded, so that I receive accurate information about my records.

#### Acceptance Criteria

1. THE Critic_Agent SHALL compare generated responses against source document chunks
2. THE Critic_Agent SHALL detect statements not supported by retrieved documents
3. THE Critic_Agent SHALL calculate a grounding score for each response
4. IF the grounding score is below 0.8, THEN THE Critic_Agent SHALL reject the response
5. THE Critic_Agent SHALL request regeneration with stronger grounding constraints
6. THE System SHALL log all hallucination detection events for monitoring

### Requirement 13: Emergency QR Code Generation

**User Story:** As a patient, I want to generate an emergency QR code, so that medical personnel can access my critical health information quickly.

#### Acceptance Criteria

1. WHEN a user requests an Emergency_QR, THE System SHALL generate a unique encrypted access token
2. THE Emergency_QR SHALL encode a URL containing the encrypted token
3. THE System SHALL generate a QR code image from the URL
4. THE Emergency_QR SHALL provide read-only access to critical health data
5. THE System SHALL include blood group, allergies, current medications, and emergency contacts
6. THE Emergency_QR access token SHALL expire after 1 year

### Requirement 14: Emergency Profile Access

**User Story:** As emergency medical personnel, I want to scan a QR code to access critical patient information, so that I can provide appropriate emergency care.

#### Acceptance Criteria

1. WHEN an Emergency_QR is scanned, THE System SHALL validate the encrypted token
2. THE System SHALL return blood group, allergies, medications, and emergency contacts
3. THE System SHALL not require authentication for Emergency_QR access
4. THE System SHALL log all emergency profile access events with timestamp
5. IF the token is expired or invalid, THEN THE System SHALL return an access error
6. THE System SHALL not expose full medical history through Emergency_QR

### Requirement 15: Agent Orchestration

**User Story:** As a system, I want coordinated agent workflow, so that document processing and AI operations execute reliably.

#### Acceptance Criteria

1. WHEN a Medical_Report is uploaded, THE Orchestrator SHALL invoke the Ingestion_Agent
2. WHEN text extraction completes, THE Orchestrator SHALL invoke the Timeline_Agent
3. WHEN a user asks a question, THE Orchestrator SHALL invoke the RAG_Agent then the Critic_Agent
4. THE Orchestrator SHALL handle agent failures gracefully
5. THE Orchestrator SHALL maintain execution state for each workflow
6. IF an agent fails, THEN THE Orchestrator SHALL retry up to 3 times before reporting failure

### Requirement 16: Secure File Storage

**User Story:** As a patient, I want my medical files stored securely, so that my health information remains private.

#### Acceptance Criteria

1. THE System SHALL store all Medical_Report files in AWS S3
2. THE System SHALL encrypt files at rest using AES-256
3. THE System SHALL generate unique file paths to prevent enumeration attacks
4. THE System SHALL enforce access control on S3 bucket
5. THE System SHALL use signed URLs with expiration for file access
6. THE System SHALL not expose direct S3 URLs to users

### Requirement 17: Patient Data Isolation

**User Story:** As a patient, I want my data isolated from other patients, so that my privacy is protected.

#### Acceptance Criteria

1. THE System SHALL enforce user_id filtering on all database queries
2. THE System SHALL prevent cross-patient data access through API manipulation
3. THE System SHALL isolate embeddings by user in the Vector_Database
4. WHEN performing similarity search, THE System SHALL filter results by user_id
5. THE System SHALL audit all data access attempts
6. IF unauthorized access is attempted, THEN THE System SHALL log the event and deny access

### Requirement 18: Database Schema Implementation

**User Story:** As a developer, I want a well-structured database schema, so that data relationships are maintained correctly.

#### Acceptance Criteria

1. THE System SHALL implement a Users table with id, name, email, password_hash, and role columns
2. THE System SHALL implement a Reports table with id, user_id, file_path, report_type, upload_date, and summary columns
3. THE System SHALL implement an Embeddings table with id, report_id, vector, and text_chunk columns
4. THE System SHALL implement a Timeline_Events table with id, user_id, event_date, event_type, and description columns
5. THE System SHALL enforce foreign key constraints between tables
6. THE System SHALL create indexes on user_id and date columns for query performance

### Requirement 19: API Endpoint Implementation

**User Story:** As a frontend developer, I want well-defined REST APIs, so that I can build the user interface.

#### Acceptance Criteria

1. THE System SHALL implement POST /signup endpoint accepting name, email, password, and role
2. THE System SHALL implement POST /login endpoint returning JWT_Token
3. THE System SHALL implement POST /upload-report endpoint accepting multipart file upload
4. THE System SHALL implement GET /timeline endpoint returning chronological health events
5. THE System SHALL implement POST /ask-ai endpoint accepting question and returning AI explanation
6. THE System SHALL implement GET /emergency-profile endpoint accepting token and returning critical health data
7. THE System SHALL return appropriate HTTP status codes (200, 400, 401, 403, 500)

### Requirement 20: LLM Integration

**User Story:** As a system, I want integration with Gemini 2.5 Flash API, so that high-quality AI explanations can be generated.

#### Acceptance Criteria

1. THE RAG_Agent SHALL use Gemini 2.5 Flash API for text generation
2. THE System SHALL include system prompts that prohibit medical diagnosis and treatment advice
3. THE System SHALL set temperature to 0.3 for consistent, factual responses
4. THE System SHALL limit response length to 500 tokens
5. THE System SHALL handle API rate limits with exponential backoff
6. IF the LLM API is unavailable, THEN THE System SHALL return a service unavailable error

### Requirement 21: Document Processing Pipeline

**User Story:** As a patient, I want automatic document processing, so that I don't need to manually enter information from my reports.

#### Acceptance Criteria

1. WHEN a Medical_Report is uploaded, THE System SHALL automatically detect file type
2. THE System SHALL route PDFs to pdfplumber extraction
3. THE System SHALL route images to Tesseract OCR extraction
4. THE System SHALL execute extraction, embedding generation, and timeline update in sequence
5. THE System SHALL update processing status in the database
6. WHEN processing completes, THE System SHALL notify the user

### Requirement 22: Frontend User Interface

**User Story:** As a patient, I want an intuitive web interface, so that I can easily manage my health records.

#### Acceptance Criteria

1. THE System SHALL provide a Next.js frontend with responsive design
2. THE System SHALL implement authentication pages for signup and login
3. THE System SHALL implement a dashboard showing Health_Timeline
4. THE System SHALL implement a report upload interface with drag-and-drop
5. THE System SHALL implement a chat interface for asking questions about reports
6. THE System SHALL implement an emergency QR code generation and display page
7. THE System SHALL use Tailwind CSS for consistent styling

### Requirement 23: Deployment Infrastructure

**User Story:** As a DevOps engineer, I want containerized deployment, so that the system can be deployed reliably to AWS.

#### Acceptance Criteria

1. THE System SHALL provide Docker containers for frontend, backend, and databases
2. THE System SHALL use Docker Compose for local development orchestration
3. THE System SHALL deploy to AWS EC2 instances
4. THE System SHALL use AWS RDS for PostgreSQL database
5. THE System SHALL use AWS S3 for file storage
6. THE System SHALL use Nginx as reverse proxy
7. THE System SHALL implement health check endpoints for monitoring

### Requirement 24: Round-Trip Document Processing

**User Story:** As a system validator, I want to verify document processing accuracy, so that text extraction quality is maintained.

#### Acceptance Criteria

1. THE System SHALL implement a test suite for document processing
2. FOR ALL supported file formats, uploading a document then retrieving its text SHALL preserve content accuracy above 95%
3. THE System SHALL measure OCR accuracy on test image datasets
4. THE System SHALL log extraction quality metrics
5. IF extraction accuracy falls below 90%, THEN THE System SHALL alert administrators

### Requirement 25: Embedding Quality Validation

**User Story:** As a system validator, I want to verify embedding quality, so that semantic search returns relevant results.

#### Acceptance Criteria

1. THE System SHALL implement a test suite for RAG retrieval
2. FOR ALL test questions with known relevant documents, the RAG_Agent SHALL retrieve the correct document in the top 5 results
3. THE System SHALL measure retrieval precision and recall
4. THE System SHALL achieve minimum 80% recall at top-5 retrieval
5. IF retrieval quality degrades, THEN THE System SHALL alert administrators

