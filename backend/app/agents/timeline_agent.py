"""
Timeline Agent - Extracts structured health events from medical reports
"""
import re
from datetime import date
from typing import Optional

# ---------------------------------------------------------------------------
# Event categorization keyword sets
# ---------------------------------------------------------------------------

_BLOOD_TEST_KEYWORDS = frozenset([
    "blood test", "blood work", "blood panel", "blood count", "cbc",
    "complete blood count", "blood glucose", "fasting glucose", "glucose tolerance",
    "lipid panel", "cholesterol", "triglycerides", "hba1c", "hemoglobin a1c",
    "glycated hemoglobin", "urinalysis", "urine test", "urine culture",
    "liver function", "lft", "alt", "ast", "bilirubin", "creatinine", "egfr",
    "kidney function", "thyroid", "tsh", "t3", "t4", "psa", "prostate specific",
    "culture and sensitivity", "blood culture", "sputum culture",
    "basic metabolic", "comprehensive metabolic", "bmp", "cmp",
    "ecg", "ekg", "electrocardiograph", "biopsy", "pathology", "histolog",
    "bone density", "dexa", "densitometry",
])

_IMAGING_KEYWORDS = frozenset([
    "x-ray", "xray", "x ray", "radiograph", "mri", "magnetic resonance",
    "ct scan", "computed tomography", "cat scan", "ultrasound", "sonograph",
    "echocardiograph", "pet scan", "positron emission", "mammograph",
    "colonoscopy", "endoscopy", "bronchoscopy", "imaging", "scan", "radiology",
])

_SURGERY_KEYWORDS = frozenset([
    "surgery", "surgical", "operation", "procedure", "incision", "resection",
    "appendectomy", "cholecystectomy", "bypass", "transplant", "implant",
    "laparoscop", "arthroscop", "anesthesia", "anaesthesia", "post-op",
    "pre-op", "postoperative", "preoperative", "operating room", "or ",
    "suture", "stitches", "wound closure", "excision", "biopsy excision",
])

_MEDICATION_KEYWORDS = frozenset([
    "prescribed", "prescription", "medication", "medicine", "drug", "tablet",
    "capsule", "injection", "infusion", "dosage", "dose", "mg", "mcg",
    "started on", "discontinued", "refill", "pharmacy", "rx",
])

_VISIT_KEYWORDS = frozenset([
    "visit", "appointment", "consultation", "admitted", "admission",
    "discharged", "discharge", "follow-up", "followup", "follow up",
    "clinic", "hospital", "outpatient", "inpatient", "emergency room",
    "er visit", "urgent care", "checkup", "check-up", "check up",
    "referred", "referral", "seen by", "seen at", "doctor", "physician",
    "specialist", "ward", "department",
])

from dateutil.parser import parse as dateutil_parse, ParserError

# ---------------------------------------------------------------------------
# Medical entity patterns
# ---------------------------------------------------------------------------

# Common lab/diagnostic test names
_TEST_PATTERNS = [
    re.compile(
        r"\b((?:complete\s+)?blood\s+(?:count|panel|test|work)|CBC)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b((?:basic|comprehensive)\s+metabolic\s+panel|BMP|CMP)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(lipid\s+panel|cholesterol\s+test|triglycerides?\s+test)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(thyroid\s+(?:function\s+)?(?:test|panel)|TSH|T3|T4)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(hemoglobin\s+A1[Cc]|HbA1[Cc]|glycated\s+hemoglobin)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(urinalysis|urine\s+(?:test|culture|analysis))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b((?:chest\s+)?[Xx]-?ray|radiograph(?:y)?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(MRI|magnetic\s+resonance\s+imaging)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(CT\s+scan|computed\s+tomography|CAT\s+scan)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(ultrasound|sonograph(?:y|ic)?|echocardiograph(?:y)?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(ECG|EKG|electrocardiograph(?:y|am)?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(biopsy|pathology\s+report|histolog(?:y|ical))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(blood\s+glucose|fasting\s+glucose|glucose\s+tolerance\s+test|GTT)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(creatinine|eGFR|kidney\s+function\s+test)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(liver\s+function\s+(?:test|panel)|LFT|ALT|AST|bilirubin)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(PSA|prostate\s+specific\s+antigen)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(mammograph(?:y|am)|colonoscopy|endoscopy|bronchoscopy)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(bone\s+density|DEXA\s+scan|densitometry)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(PET\s+scan|positron\s+emission\s+tomography)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(culture\s+and\s+sensitivity|blood\s+culture|sputum\s+culture)\b",
        re.IGNORECASE,
    ),
]

# Medication patterns: generic drug names, common brand names, and dosage forms
_MEDICATION_PATTERNS = [
    # Explicit "prescribed/taking/medication: <drug>" context
    re.compile(
        r"(?:prescribed|taking|medication[s]?|drug[s]?|rx)[:\s]+([A-Za-z][A-Za-z\s\-]+?)"
        r"(?:\s+\d+\s*(?:mg|mcg|g|ml|units?|IU))?(?=[,.\n;]|\s{2}|$)",
        re.IGNORECASE,
    ),
    # Dosage pattern: "DrugName NNmg" or "DrugName NN mcg"
    re.compile(
        r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)\s+\d+\s*(?:mg|mcg|g|ml|units?|IU)\b",
    ),
    # Common drug names (curated list)
    re.compile(
        r"\b(metformin|lisinopril|atorvastatin|simvastatin|amlodipine|omeprazole|"
        r"levothyroxine|albuterol|metoprolol|losartan|gabapentin|sertraline|"
        r"fluoxetine|escitalopram|citalopram|paroxetine|venlafaxine|duloxetine|"
        r"amoxicillin|azithromycin|ciprofloxacin|doxycycline|trimethoprim|"
        r"prednisone|prednisolone|dexamethasone|hydrocortisone|"
        r"warfarin|aspirin|clopidogrel|apixaban|rivaroxaban|"
        r"insulin|glipizide|glimepiride|sitagliptin|empagliflozin|"
        r"furosemide|hydrochlorothiazide|spironolactone|"
        r"ibuprofen|naproxen|acetaminophen|paracetamol|tramadol|"
        r"pantoprazole|esomeprazole|ranitidine|famotidine|"
        r"montelukast|cetirizine|loratadine|fexofenadine|"
        r"atenolol|carvedilol|bisoprolol|ramipril|enalapril|"
        r"rosuvastatin|pravastatin|fenofibrate|ezetimibe|"
        r"tamsulosin|finasteride|sildenafil|tadalafil|"
        r"zolpidem|alprazolam|lorazepam|clonazepam|diazepam|"
        r"risperidone|quetiapine|olanzapine|aripiprazole|"
        r"donepezil|memantine|rivastigmine|"
        r"alendronate|risedronate|calcium|vitamin\s+[dD]|"
        r"heparin|enoxaparin|dabigatran|"
        r"adalimumab|etanercept|infliximab|methotrexate|"
        r"salbutamol|salmeterol|tiotropium|fluticasone|budesonide)\b",
        re.IGNORECASE,
    ),
]

# Hospital / clinic / facility patterns
_HOSPITAL_PATTERNS = [
    re.compile(
        r"\b([A-Z][A-Za-z\s\-\'\.]{2,50}?"
        r"(?:Hospital|Medical\s+Center|Health\s+System|Clinic|Infirmary|"
        r"Medical\s+Group|Healthcare|Health\s+Care|Institute|Centre|"
        r"Polyclinic|Dispensary|Sanatorium|Sanitarium))\b",
    ),
    re.compile(
        r"\b((?:St\.?\s+|Saint\s+|Mount\s+|Mt\.?\s+)?[A-Z][A-Za-z\s\-\'\.]{2,40}?"
        r"(?:General\s+Hospital|University\s+Hospital|Children[\'s]*\s+Hospital|"
        r"Memorial\s+Hospital|Regional\s+Hospital|Community\s+Hospital|"
        r"Veterans?\s+(?:Affairs\s+)?(?:Medical\s+Center|Hospital)))\b",
    ),
    # "admitted to / referred to / discharged from <Facility>"
    re.compile(
        r"(?:admitted\s+to|referred\s+to|discharged\s+from|transferred\s+to|"
        r"visit(?:ed)?\s+(?:at|to)|seen\s+at)\s+([A-Z][A-Za-z\s\-\'\.]{2,60}?"
        r"(?:Hospital|Clinic|Center|Centre|Medical|Health|Institute))",
        re.IGNORECASE,
    ),
]

# Month name mapping for European/US long-form dates
_MONTH_NAMES = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec"
)

# Regex patterns for supported date formats
_PATTERNS = [
    # ISO: 2024-01-15
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
    # US numeric: 01/15/2024
    re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b"),
    # Long-form: January 15, 2024  or  15 January 2024
    re.compile(
        r"\b(\d{1,2}\s+(?:" + _MONTH_NAMES + r")\s+\d{4})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b((?:" + _MONTH_NAMES + r")\s+\d{1,2},?\s+\d{4})\b",
        re.IGNORECASE,
    ),
]


def _try_parse(raw: str, dayfirst: bool) -> Optional[date]:
    """Attempt to parse a raw date string; return None on failure."""
    try:
        return dateutil_parse(raw, dayfirst=dayfirst, yearfirst=False).date()
    except (ParserError, ValueError, OverflowError):
        return None


class TimelineAgent:
    """
    Extracts and categorizes health events:
    - Dates (multiple formats)
    - Test names
    - Medications
    - Hospital visits
    - Event categorization
    """

    def __init__(self):
        """Initialize timeline agent"""
        pass

    def extract_dates(self, text: str) -> list[date]:
        """
        Extract dates from medical report text supporting multiple formats.

        Supported formats:
          - ISO:      YYYY-MM-DD          (e.g. 2024-01-15)
          - US num:   MM/DD/YYYY          (e.g. 01/15/2024)
          - EU num:   DD/MM/YYYY          (e.g. 15/01/2024)
          - US long:  Month DD, YYYY      (e.g. January 15, 2024)
          - EU long:  DD Month YYYY       (e.g. 15 January 2024)

        Ambiguous numeric dates (MM/DD vs DD/MM) are resolved by trying both
        interpretations and keeping all valid results.

        Returns a deduplicated, chronologically sorted list of date objects.
        """
        if not text:
            return []

        found: set[date] = set()

        for pattern in _PATTERNS:
            for match in pattern.finditer(text):
                raw = match.group(1)

                # ISO format: parse with yearfirst=True, dayfirst=False
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
                    d = _try_parse(raw, dayfirst=False)
                    if d:
                        found.add(d)
                    continue

                # Numeric slash format: try both MM/DD and DD/MM
                if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", raw):
                    for dayfirst in (False, True):
                        d = _try_parse(raw, dayfirst=dayfirst)
                        if d:
                            found.add(d)
                    continue

                # Long-form (unambiguous month name): try dayfirst=True first
                for dayfirst in (True, False):
                    d = _try_parse(raw, dayfirst=dayfirst)
                    if d:
                        found.add(d)
                        break

        return sorted(found)

    def extract_test_names(self, text: str) -> list[str]:
        """
        Extract medical test names from report text.

        Returns a deduplicated list of test names found, preserving original
        casing of the first occurrence of each unique (case-insensitive) match.
        """
        if not text:
            return []

        seen: dict[str, str] = {}  # lower -> original
        for pattern in _TEST_PATTERNS:
            for match in pattern.finditer(text):
                raw = match.group(1).strip()
                key = raw.lower()
                if key not in seen:
                    seen[key] = raw

        return list(seen.values())

    def extract_medications(self, text: str) -> list[str]:
        """
        Extract medication names from report text.

        Applies context-aware patterns first (prescribed/taking/medication:),
        then dosage-form patterns, then a curated drug-name list.

        Returns a deduplicated list of medication names (case-normalised to
        title-case for readability).
        """
        if not text:
            return []

        candidates: list[str] = []
        for pattern in _MEDICATION_PATTERNS:
            for match in pattern.finditer(text):
                raw = match.group(1).strip()
                if len(raw) < 3 or raw.isdigit():
                    continue
                candidates.append(raw)

        # Deduplicate: prefer shorter (more specific) names; drop any candidate
        # whose lower-case form contains another candidate as a substring.
        seen: dict[str, str] = {}
        for raw in candidates:
            key = raw.lower()
            # Check if this key is already subsumed by a shorter existing key
            subsumed = any(
                existing != key and existing in key
                for existing in seen
            )
            if subsumed:
                continue
            # Remove any existing keys that are substrings of this new key
            # (i.e. this new key is more specific — keep the shorter one instead)
            longer_keys = [k for k in seen if key in k and k != key]
            # If new key is shorter, drop the longer ones
            for lk in longer_keys:
                del seen[lk]
            if key not in seen:
                seen[key] = raw.title() if raw.islower() else raw

        return list(seen.values())

    def extract_hospitals(self, text: str) -> list[str]:
        """
        Extract hospital and clinic names from report text.

        Returns a deduplicated list of facility names found.
        """
        if not text:
            return []

        seen: dict[str, str] = {}
        for pattern in _HOSPITAL_PATTERNS:
            for match in pattern.finditer(text):
                # Last group contains the facility name
                raw = match.group(match.lastindex).strip()
                # Filter out very short or all-lowercase matches (likely false positives)
                if len(raw) < 5:
                    continue
                key = raw.lower()
                if key not in seen:
                    seen[key] = raw

        return list(seen.values())

    def extract_entities(self, text: str) -> dict:
        """
        Extract all medical entities from report text in one pass.

        Returns:
            {
                "test_names":  list[str],
                "medications": list[str],
                "hospitals":   list[str],
            }
        """
        return {
            "test_names": self.extract_test_names(text),
            "medications": self.extract_medications(text),
            "hospitals": self.extract_hospitals(text),
        }

    def categorize_event(self, text: str, entities: dict | None = None) -> str:
        """
        Determine the event type for a medical report or text snippet.

        Categories (in priority order):
          - imaging    : radiology, scans, MRI, CT, X-ray, ultrasound, etc.
          - surgery    : surgical procedures, operations, post/pre-op notes
          - blood_test : lab tests, blood work, urinalysis, ECG, biopsy, etc.
          - medication : prescription notes, drug changes, dosage records
          - visit      : clinic/hospital visits, admissions, consultations
          - other      : fallback when no category matches

        Args:
            text:     Raw report text (or description snippet).
            entities: Optional pre-extracted entities dict with keys
                      ``test_names``, ``medications``, ``hospitals``.
                      If None, entities are extracted from ``text``.

        Returns:
            One of: ``"imaging"``, ``"surgery"``, ``"blood_test"``,
            ``"medication"``, ``"visit"``, ``"other"``.
        """
        if not text:
            return "other"

        lower = text.lower()

        if entities is None:
            entities = self.extract_entities(text)

        test_names_lower = [t.lower() for t in entities.get("test_names", [])]
        medications_lower = [m.lower() for m in entities.get("medications", [])]
        hospitals_lower = [h.lower() for h in entities.get("hospitals", [])]

        def _hits(keyword_set: frozenset) -> int:
            """Count how many keywords from the set appear in the text."""
            return sum(1 for kw in keyword_set if kw in lower)

        # --- Imaging (highest specificity) ---
        imaging_score = _hits(_IMAGING_KEYWORDS)
        # Boost if extracted test names look like imaging
        imaging_test_boost = sum(
            1 for t in test_names_lower
            if any(kw in t for kw in ("mri", "ct", "x-ray", "xray", "ultrasound",
                                       "scan", "mammograph", "pet", "radiograph",
                                       "sonograph", "echocardiograph", "colonoscopy",
                                       "endoscopy", "bronchoscopy"))
        )
        imaging_score += imaging_test_boost * 2

        # --- Surgery ---
        surgery_score = _hits(_SURGERY_KEYWORDS)

        # --- Blood test ---
        blood_test_score = _hits(_BLOOD_TEST_KEYWORDS)
        # Boost if extracted test names are present (strong signal)
        blood_test_score += len(test_names_lower) * 2

        # --- Medication ---
        medication_score = _hits(_MEDICATION_KEYWORDS)
        # Boost if medications were extracted
        medication_score += len(medications_lower) * 2

        # --- Visit ---
        visit_score = _hits(_VISIT_KEYWORDS)
        # Boost if hospitals were extracted
        visit_score += len(hospitals_lower) * 2

        scores = {
            "imaging": imaging_score,
            "surgery": surgery_score,
            "blood_test": blood_test_score,
            "medication": medication_score,
            "visit": visit_score,
        }

        best_type = max(scores, key=lambda k: scores[k])
        if scores[best_type] == 0:
            return "other"

        return best_type

    async def store_timeline_events(
        self,
        events: list[dict],
        db,
    ) -> list:
        """
        Persist extracted timeline events to the PostgreSQL timeline_events table.

        Each event dict must contain:
            - event_date  (date)
            - event_type  (str)
            - description (str)
            - user_id     (str | UUID)
            - report_id   (str | UUID | None)
            - metadata    (dict | None)  [optional]

        Duplicate detection: an event is considered a duplicate when the same
        (user_id, report_id, event_date, event_type) combination already exists
        in the database.  Duplicates are skipped silently.

        Args:
            events: List of event dicts as described above.
            db:     AsyncSession to use for persistence.

        Returns:
            List of persisted TimelineEvent ORM instances (new ones only).
        """
        import uuid as _uuid
        from sqlalchemy import select
        from app.models.timeline_event import TimelineEvent

        stored: list[TimelineEvent] = []

        for event in events:
            user_id = event["user_id"]
            report_id = event.get("report_id")
            event_date = event["event_date"]
            event_type = event["event_type"]
            description = event["description"]
            metadata = event.get("metadata")

            # Normalise UUIDs
            if isinstance(user_id, str):
                user_id = _uuid.UUID(user_id)
            if isinstance(report_id, str):
                report_id = _uuid.UUID(report_id)

            # Duplicate check
            dup_query = select(TimelineEvent).where(
                TimelineEvent.user_id == user_id,
                TimelineEvent.event_date == event_date,
                TimelineEvent.event_type == event_type,
            )
            if report_id is not None:
                dup_query = dup_query.where(TimelineEvent.report_id == report_id)

            dup_result = await db.execute(dup_query)
            if dup_result.scalar_one_or_none() is not None:
                continue  # already stored — skip

            timeline_event = TimelineEvent(
                user_id=user_id,
                report_id=report_id,
                event_date=event_date,
                event_type=event_type,
                description=description,
                event_metadata=metadata,
            )
            db.add(timeline_event)
            stored.append(timeline_event)

        if stored:
            await db.commit()
            for te in stored:
                await db.refresh(te)

        return stored

    async def extract_timeline_events(
        self,
        report_id: str,
        user_id: str,
        db=None,
    ) -> list[date]:
        """
        Extract timeline events from processed report.

        Queries the report text, extracts dates and entities, categorizes each
        date as a timeline event, stores them in the database, and updates the
        report's report_date field.

        Args:
            report_id: UUID of report to process
            user_id:   UUID of user who owns the report
            db:        Optional AsyncSession; if provided, queries the report
                       text from PostgreSQL and updates report_date.

        Returns:
            List of extracted dates (sorted, deduplicated).
        """
        if db is None:
            return []

        from sqlalchemy import select
        from app.models.report import Report

        result = await db.execute(select(Report).where(Report.id == report_id))
        report = result.scalar_one_or_none()
        if report is None:
            return []

        text = report.extracted_text or ""
        dates = self.extract_dates(text)

        if dates:
            report.report_date = dates[0]
            await db.commit()

        # Build and store timeline events for each extracted date
        if dates and text:
            entities = self.extract_entities(text)
            event_type = self.categorize_event(text, entities)
            description = text[:500].strip() if text else ""

            events = [
                {
                    "user_id": user_id,
                    "report_id": report_id,
                    "event_date": d,
                    "event_type": event_type,
                    "description": description,
                    "metadata": {
                        "test_names": entities.get("test_names", []),
                        "medications": entities.get("medications", []),
                        "hospitals": entities.get("hospitals", []),
                    },
                }
                for d in dates
            ]
            await self.store_timeline_events(events, db)

        return dates
