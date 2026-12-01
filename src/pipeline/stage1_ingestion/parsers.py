# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Reads each file type (CSV, Excel, TXT transcript, DOCX, PDF) and returns feedback items /
#       usage rows / document text.
# WHY: Real customer exports use different column names, so it tries many common names instead of
#      crashing on the first mismatch.
# WORKS WITH: Called by stage1_ingestion/node.py; falls back to schema_mapper.py when columns
#             cannot be recognised.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
parsers.py — File parsers for Stage 1 (Ingestion).

Handles all supported file formats:
- CSV files (feedback or usage data)
- TXT files (transcripts)
- DOCX files (transcripts)
- PDF files (existing PRDs/docs)

Each parser returns a dict with lists of the appropriate model objects.

Design principle: Be generous in what we accept.
If a CSV doesn't have a 'body' column, try 'text', 'description',
'comment', 'content', 'feedback', etc. Log a warning, don't crash.
"""

import os
import logging
import pandas as pd
from typing import Optional
from src.models.feedback import (
    FeedbackItem, UsageDataItem, DocumentItem,
    FeedbackType, DataSource
)

logger = logging.getLogger(__name__)

# ============================================================
# Column name mappings — what we look for in CSVs
# ============================================================

# These are common column names across Zendesk, Intercom, etc.
FEEDBACK_TEXT_COLUMNS = [
    "body", "text", "description", "comment", "content",
    "feedback", "message", "complaint", "review", "summary",
    "ticket_body", "issue_description", "user_feedback", "user feedback",
    "feedback note", "customer voice", "customer feedback", "feedback_text"
]

# Common column names for usage/analytics CSVs
USAGE_FEATURE_COLUMNS = [
    "feature_name", "feature", "event_name", "event",
    "action", "button", "page", "component"
]

USAGE_USERS_COLUMNS = ["unique_users", "users", "unique_user_count", "distinct_users", "user_count"]
USAGE_ERROR_COLUMNS = ["error_rate", "error rate", "failure_rate", "failure rate", "errors_rate"]

USAGE_COUNT_COLUMNS = [
    "event_count", "count", "usage_count", "total",
    "occurrences", "hits", "events", "sessions"
]


def parse_file(file_path: str) -> dict:
    """
    Auto-detect file type and parse it.
    
    Args:
        file_path: Path to the uploaded file
    
    Returns:
        dict with keys: feedback_items, usage_data, documents, source_type
    """
    # Get file extension
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == ".csv":
        return _parse_csv(file_path)
    elif ext in [".txt", ".md", ".markdown"]:
        return _parse_txt(file_path)
    elif ext == ".docx":
        return _parse_docx(file_path)
    elif ext == ".pdf":
        return _parse_pdf(file_path)
    elif ext in [".xlsx", ".xls"]:
        return _parse_excel(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")


# ============================================================
# CSV Parser (most common input format)
# ============================================================

def _parse_csv(file_path: str) -> dict:
    """
    Parse a CSV file. Tries to detect if it's feedback or usage data.
    
    Feedback CSV: Has a text/body column → creates FeedbackItems
    Usage CSV: Has feature_name + event_count columns → creates UsageDataItems
    """
    logger.info(f"    Parsing CSV: {file_path}")
    
    df = pd.read_csv(file_path)
    columns_lower = [c.lower().strip() for c in df.columns]
    
    # Map original columns to lowercase for easy matching
    col_map = {c.lower().strip(): c for c in df.columns}
    
    result = {
        "feedback_items": [],
        "usage_data": [],
        "documents": [],
        "source_type": "unknown"
    }
    
    # ── Try to detect as USAGE DATA first ───────────────────
    feature_col = _find_column(columns_lower, USAGE_FEATURE_COLUMNS)
    count_col = _find_column(columns_lower, USAGE_COUNT_COLUMNS)
    
    if feature_col and count_col:
        logger.info(f"    → Detected as USAGE DATA (feature: {feature_col}, count: {count_col})")
        result["source_type"] = "usage_data"
        
        for _, row in df.iterrows():
            try:
                def _opt(cols, cast):
                    col = _find_column(columns_lower, cols)
                    if not col:
                        return None
                    try:
                        raw = row[col_map[col]]
                        return None if raw != raw else cast(raw)   # NaN -> None
                    except (ValueError, TypeError, KeyError):
                        return None

                err = _opt(USAGE_ERROR_COLUMNS, float)
                if err is not None and err > 1:    # given as a percentage (e.g. 14.2)
                    err = err / 100.0
                item = UsageDataItem(
                    feature_name=str(row[col_map[feature_col]]).strip(),
                    event_count=int(float(row[col_map[count_col]])),
                    unique_users=_opt(USAGE_USERS_COLUMNS, lambda v: int(float(v))),
                    error_rate=err if err is None or 0 <= err <= 1 else None,
                )
                result["usage_data"].append(item)
            except (ValueError, KeyError) as e:
                logger.warning(f"    Skipping row: {e}")
        
        logger.info(f"    → Parsed {len(result['usage_data'])} usage data items")
        return result
    
    # ── Try to detect as FEEDBACK DATA ──────────────────────
    text_col = _find_column(columns_lower, FEEDBACK_TEXT_COLUMNS)
    
    if text_col:
        logger.info(f"    → Detected as FEEDBACK (text column: {text_col})")
        result["source_type"] = "tickets"
        
        for _, row in df.iterrows():
            text = str(row[col_map[text_col]]).strip()
            
            # Skip empty or NaN rows
            if not text or text.lower() == "nan" or len(text) < 3:
                continue
            
            # Try to find email column too
            email = _find_email_value(row, col_map, columns_lower)
            
            item = FeedbackItem(
                text=text,
                feedback_type=FeedbackType.TICKET,
                source=DataSource.CSV_UPLOAD,
                user_email=email,
                metadata={k: str(v) for k, v in row.to_dict().items() if k != col_map.get(text_col)}
            )
            result["feedback_items"].append(item)
        
        logger.info(f"    → Parsed {len(result['feedback_items'])} feedback items")
        return result
    
    # ── Couldn't detect — warn but don't crash ──────────────
    logger.warning(f"    ⚠️  Could not detect CSV type. Columns found: {list(df.columns)}")
    logger.warning(f"    Expected feedback columns: {FEEDBACK_TEXT_COLUMNS[:5]}")
    logger.warning(f"    Expected usage columns: {USAGE_FEATURE_COLUMNS[:3]} + {USAGE_COUNT_COLUMNS[:3]}")
    
    result["source_type"] = "unrecognized_csv"
    return result


# ============================================================
# TXT Parser (transcripts)
# ============================================================

def _parse_txt(file_path: str) -> dict:
    """
    Parse a plain text file as a transcript.
    
    For now, treats the entire file as one feedback item.
    TODO: Add semantic chunking (split by speaker turn or topic shift)
    """
    logger.info(f"    Parsing TXT: {file_path}")
    
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read().strip()
    
    if not content:
        return {"feedback_items": [], "usage_data": [], "documents": [], "source_type": "transcript"}
    
    # Check if this text file is a specification, HLD, or architecture document
    filename_lower = os.path.basename(file_path).lower()
    is_spec_doc = any(k in filename_lower for k in ["hld", "spec", "architecture", "design", "prd", "readme"]) or content.startswith("#")
    
    if is_spec_doc:
        doc_item = DocumentItem(
            title=os.path.basename(file_path),
            content=content,
            doc_type="spec" if "hld" in filename_lower or "spec" in filename_lower else "prd",
            source_file=file_path
        )
        logger.info(f"    → Detected as DOCUMENT / ARCHITECTURE SPEC ({len(content)} chars): {file_path}")
        return {
            "feedback_items": [],
            "usage_data": [],
            "documents": [doc_item],
            "source_type": "document"
        }
    
    # For short files, treat as single feedback item
    # For long files, split into paragraphs/chunks
    items = []
    
    if len(content) < 1000:
        # Short — one item
        items.append(FeedbackItem(
            text=content,
            feedback_type=FeedbackType.TRANSCRIPT,
            source=DataSource.MANUAL
        ))
    else:
        # Long — split by double newlines (paragraph boundaries)
        chunks = [c.strip() for c in content.split("\n\n") if c.strip() and len(c.strip()) > 20]
        for chunk in chunks:
            items.append(FeedbackItem(
                text=chunk,
                feedback_type=FeedbackType.TRANSCRIPT,
                source=DataSource.MANUAL
            ))
    
    logger.info(f"    → Parsed {len(items)} feedback chunks from transcript")
    
    return {
        "feedback_items": items,
        "usage_data": [],
        "documents": [],
        "source_type": "transcripts"
    }


# ============================================================
# DOCX Parser
# ============================================================

def _parse_docx(file_path: str) -> dict:
    """Parse a .docx file as a transcript or document."""
    logger.info(f"    Parsing DOCX: {file_path}")
    
    try:
        from docx import Document
    except ImportError:
        raise ImportError("python-docx is required for .docx files. Run: pip install python-docx")
    
    doc = Document(file_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    content = "\n\n".join(paragraphs)
    
    if not content:
        return {"feedback_items": [], "usage_data": [], "documents": [], "source_type": "document"}
    
    # If it looks like a structured document (has headings), treat as DocumentItem
    # Otherwise treat as transcript
    items = []
    for para in paragraphs:
        if len(para) > 20:  # Skip very short lines
            items.append(FeedbackItem(
                text=para,
                feedback_type=FeedbackType.TRANSCRIPT,
                source=DataSource.MANUAL
            ))
    
    logger.info(f"    → Parsed {len(items)} paragraphs from DOCX")
    
    return {
        "feedback_items": items,
        "usage_data": [],
        "documents": [],
        "source_type": "transcripts"
    }


# ============================================================
# PDF Parser
# ============================================================

def _parse_pdf(file_path: str) -> dict:
    """Parse a PDF file as an existing document (PRD, spec, etc.)."""
    logger.info(f"    Parsing PDF: {file_path}")
    
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise ImportError("PyMuPDF is required for .pdf files. Run: pip install PyMuPDF")
    
    doc = fitz.open(file_path)
    content = ""
    for page in doc:
        content += page.get_text() + "\n"
    doc.close()
    
    content = content.strip()
    filename = os.path.basename(file_path)
    
    document = DocumentItem(
        title=filename,
        content=content,
        doc_type="prd",
        source_file=file_path
    )
    
    logger.info(f"    → Parsed PDF document: {filename} ({len(content)} chars)")
    
    return {
        "feedback_items": [],
        "usage_data": [],
        "documents": [document],
        "source_type": "documents"
    }


# ============================================================
# Excel Parser
# ============================================================

def _parse_excel(file_path: str) -> dict:
    """Parse Excel file — same logic as CSV but reads from Excel."""
    logger.info(f"    Parsing Excel: {file_path}")
    
    # Read first sheet into a DataFrame, then save as temp CSV and reuse CSV parser
    df = pd.read_excel(file_path)
    
    # Create a temp CSV path (in same directory)
    temp_csv = file_path + ".temp.csv"
    df.to_csv(temp_csv, index=False)
    
    result = _parse_csv(temp_csv)
    
    # Clean up temp file
    try:
        os.remove(temp_csv)
    except OSError:
        pass
    
    return result


# ============================================================
# Helper functions
# ============================================================

def _find_column(columns: list[str], candidates: list[str]) -> Optional[str]:
    """
    Find the first matching column name from a list of candidates.
    Returns the matched column name (lowercase), or None.
    """
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def _find_email_value(row, col_map: dict, columns: list[str]) -> Optional[str]:
    """Try to extract an email from common email column names."""
    email_cols = ["user_email", "email", "requester", "customer_email", "submitter"]
    email_col = _find_column(columns, email_cols)
    if email_col:
        val = str(row[col_map[email_col]]).strip()
        if "@" in val:
            return val
    return None
