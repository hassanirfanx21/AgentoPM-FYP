# ─── In plain words ────────────────────────────────────────────────────────────────────────────
# WHAT: Stage 1: turns the uploaded files (CSV, Excel, TXT, DOCX, PDF) into clean feedback items,
#       usage rows and the architecture (HLD) text.
# WHY: Everything the AI sees later starts here, so this is where personal data is masked and
#      prompt-injection attempts are quarantined BEFORE any model reads the text. No AI is used
#      for parsing, so it is cheap and repeatable.
# WORKS WITH: Uses parsers.py to read files, services/guardrails.py to mask/scan text,
#             schema_mapper.py as a rare fallback; hands FeedbackItems to Stage 2.
# ───────────────────────────────────────────────────────────────────────────────────────────────
"""
node.py — Module 2: Multi-Format Ingestion Engine (Stage 1 Orchestrator)
========================================================================================
Lead Owner: Abdul Hadi Saqib (Backend Lead)
Subsystem: Pipeline Stage 1 (Multi-Format Ingestion)
Standards Alignment:
  - Pakistan Draft PDPB 2023 / PECA (Data Minimization & Ingestion Hygiene)
  - OWASP LLM01 & LLM02 (Pre-sanitization boundary)
  - Zero AI Principle (Deterministic document parsing, no LLM cost or stochasticity)

Purpose:
--------
Extracts structured and unstructured customer submissions across disparate enterprise formats:
  - CSV / Excel: Tabular support tickets & product telemetry usage rows.
  - TXT / Transcripts: Double-newline speaker-segmented customer interview transcripts.
  - DOCX / Word: Paragraph-level discovery notes & meeting minutes.
  - PDF: PyMuPDF architecture specifications & High-Level Design (HLD) documents.

How to Debug:
-------------
- Run parser directly: python -c "from src.pipeline.stage1_ingestion.parsers import parse_file; print(parse_file('tests/sample_data/sample_feedback.csv'))"
========================================================================================
"""

import logging
import os
from src.pipeline.state import PipelineState
from src.pipeline.stage1_ingestion.parsers import parse_file
from src.models.feedback import IngestionResult
from src.services.progress import update_stage


logger = logging.getLogger(__name__)


def run_ingestion(state: PipelineState) -> dict:
    """
    Stage 1 node function.
    
    LangGraph calls this with the current state.
    We return a dict with only the fields we want to update.
    
    Args:
        state: Current pipeline state (has uploaded_files, project_name, etc.)

    Returns:
        dict with 'ingestion_result' and 'current_stage' fields
    """
    run_id = state.get("run_id", "")
    update_stage(run_id, "stage1_ingestion", "running", "Stage 1: Ingesting & parsing customer feedback...")

    logger.info("=" * 60)
    logger.info("STAGE 1 — INGESTION: Starting...")
    logger.info("=" * 60)

    # Get the uploaded file paths from state
    uploaded_files = state.get("uploaded_files", [])

    if not uploaded_files:
        logger.warning("No files uploaded! Creating empty ingestion result.")
        update_stage(run_id, "stage1_complete", "running", "Stage 1: Completed with warnings (no files).")
        return {
            "ingestion_result": IngestionResult(
                warnings=["No files were uploaded"]
            ),
            "current_stage": "stage1_complete"
        }
    
    # Parse all uploaded files
    result = IngestionResult()
    sources = set()
    
    for file_path in uploaded_files:
        logger.info(f"  Parsing: {file_path}")
        try:
            # parse_file detects type and returns the right objects
            parsed = parse_file(file_path)
            
            # Add parsed items to our result
            result.feedback_items.extend(parsed.get("feedback_items", []))
            result.usage_data.extend(parsed.get("usage_data", []))
            result.documents.extend(parsed.get("documents", []))
            sources.add(parsed.get("source_type", "unknown"))
            
        except Exception as e:
            warning = f"Could not parse '{os.path.basename(file_path)}': {type(e).__name__}"
            logger.error(warning)
            result.warnings.append(warning)
            
    # OWASP LLM01 & LLM02 Guardrail: Sanitize & mask all ingested customer feedback text
    from src.services.guardrails import (
        MAX_FEEDBACK_ITEMS_PER_RUN,
        MAX_FEEDBACK_TEXT_CHARS,
        check_input_safety,
        mask_pii,
    )
    sanitized_items = []
    quarantined = 0
    truncated = 0
    for item in result.feedback_items:
        is_safe, reason = check_input_safety(item.text)
        if not is_safe:
            # High-confidence prompt injection: quarantined, never analysed or sent to an LLM
            quarantined += 1
            logger.warning(f"  ⚠️  [Security Guardrail] Quarantined feedback item: {reason}")
            continue
        # LLM10: bound the size of each item
        if len(item.text) > MAX_FEEDBACK_TEXT_CHARS:
            item.text = item.text[:MAX_FEEDBACK_TEXT_CHARS]
            truncated += 1
        # PII / secret anonymization (Pakistan PECA / PDPB 2023 & OWASP LLM02)
        item.text = mask_pii(item.text)
        sanitized_items.append(item)
    if quarantined:
        result.warnings.append(
            f"Security: {quarantined} feedback item(s) looked like prompt-injection attacks and were excluded."
        )
    if truncated:
        result.warnings.append(f"{truncated} very long feedback item(s) were truncated.")
    if len(sanitized_items) > MAX_FEEDBACK_ITEMS_PER_RUN:
        result.warnings.append(
            f"Only the first {MAX_FEEDBACK_ITEMS_PER_RUN} of {len(sanitized_items)} feedback items were analysed."
        )
        sanitized_items = sanitized_items[:MAX_FEEDBACK_ITEMS_PER_RUN]
    result.feedback_items = sanitized_items

    # Also mask PII in any ingested raw discovery documents
    for doc in result.documents:
        doc.content = mask_pii(doc.content)
    
    # Check for dedicated Project Context (HLD) upload or document items
    project_context_doc = state.get("project_context_doc")
    project_name = state.get("project_name", "Default Project")
    run_id = state.get("run_id", "default_run")
    project_id = state.get("project_id")

    from src.services.database import save_hld_document, get_latest_hld_document

    if project_context_doc:
        logger.info(f"  Parsing Project Context (HLD) Document: {project_context_doc}")
        try:
            parsed_context = parse_file(project_context_doc)
            hld_text = ""
            for doc in parsed_context.get("documents", []):
                hld_text += doc.content + "\n\n"
            if hld_text.strip():
                result.has_project_context = True
                result.project_context_text = hld_text.strip()
                logger.info("  ✅ Project Context (HLD) successfully loaded!")
                
                # Persist to Supabase database table `project_hld_docs`
                save_hld_document(
                    run_id=run_id,
                    project_name=project_name,
                    file_path=str(project_context_doc),
                    hld_text=hld_text.strip(),
                    metadata={"source": "stage1_upload"},
                    project_id=project_id
                )
        except Exception as e:
            logger.error(f"  ❌ Failed to parse Project Context file: {e}")
            result.warnings.append("The architecture (HLD) document could not be parsed.")
            
    # Fallback 1: check if any ingested document is an HLD/spec doc
    if not result.has_project_context and result.documents:
        combined_docs = "\n\n".join(f"[{doc.title}]\n{doc.content}" for doc in result.documents)
        if combined_docs.strip():
            result.has_project_context = True
            result.project_context_text = combined_docs.strip()
            logger.info("  ✅ Project Context loaded from uploaded context documents!")
            save_hld_document(
                run_id=run_id,
                project_name=project_name,
                file_path="inlined_documents",
                hld_text=combined_docs.strip(),
                metadata={"source": "inlined_documents"},
                project_id=project_id
            )

    # Fallback 2: load latest stored HLD from Supabase database if available
    if not result.has_project_context:
        stored_hld = get_latest_hld_document(project_id=project_id)
        if stored_hld:
            result.has_project_context = True
            result.project_context_text = stored_hld
            logger.info("  ✅ Loaded latest HLD Architecture Document from Supabase Database!")

    # Fill in summary stats
    result.total_feedback_count = len(result.feedback_items)
    result.total_usage_features = len(result.usage_data)
    result.total_documents = len(result.documents)
    result.sources_used = list(sources)
    
    logger.info(f"  ✅ Ingestion complete!")
    logger.info(f"     Feedback items: {result.total_feedback_count}")
    logger.info(f"     Usage features: {result.total_usage_features}")
    logger.info(f"     Documents: {result.total_documents}")
    logger.info(f"     HLD Context Loaded: {result.has_project_context}")
    logger.info(f"     Sources: {result.sources_used}")
    
    if result.warnings:
        logger.warning(f"     ⚠️  Warnings: {result.warnings}")
    
    update_stage(
        run_id,
        "stage1_complete",
        "running",
        f"Stage 1 Ingestion Complete: {result.total_feedback_count} feedback items, {result.total_documents} documents loaded."
    )

    return {
        "ingestion_result": result,
        "current_stage": "stage1_complete"
    }
