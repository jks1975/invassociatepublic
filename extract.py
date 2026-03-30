"""
extract.py — Document extraction for Valor Associate Agent
Extracts text from PDFs, PPTX, and XLSX files, applying
per-document-type limits to manage context window usage.
"""

import subprocess
import tempfile
import os
import pandas as pd
from pathlib import Path

# Token budget per document type (approximate chars, ~4 chars per token)
TYPE_CHAR_LIMITS = {
    "EY Financial Due Diligence Report":    80_000,
    "EY Tax Due Diligence Report":          20_000,
    "Legal DD Report (Cooley or other)":    20_000,
    "Technology DD Report (Cuesta)":        40_000,
    "Insurance DD Report (CRS)":            12_000,
    "Benefits DD Report (USI)":             10_000,
    "Background Check Report (BIA)":        15_000,
    "Glassdoor Summary":                    20_000,
    "Customer Survey / Call Notes":         25_000,
    "Expert Call Notes":                    20_000,
    "Supplier Diligence Report":            15_000,
    "Market Overview":                      40_000,
    "Opportunity Summary (Prior Round)":    60_000,
    "Financial Model (Excel)":              40_000,
    "Management Presentation / Deck":       40_000,
    "vOS P2P Review":                       15_000,
    "vOS Board Survey":                     10_000,
    "Other":                                20_000,
}

# For Excel models, only read these sheet names (others are too large/irrelevant)
EXCEL_KEY_SHEETS = [
    "Back Envelope", "Output", "Growth Returns", "DCF Valuation",
    "P2P", "Key assumptions", "Summary Cap Table", "Yearly Summary",
    "LTV analysis", "Multiples", "Series B-1 Mgmt Case", "Series B-1 Base Case",
    "Monthly financial summary",
]


def extract_text(file_path: str, doc_type: str) -> str:
    """
    Extract text from a document file.
    Returns a labelled string ready for inclusion in the deal brief.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    try:
        if suffix in (".xlsx", ".xlsm", ".xls"):
            raw = _extract_excel(file_path)
        elif suffix == ".pdf":
            raw = _extract_with_markitdown(file_path)
        elif suffix in (".pptx", ".ppt"):
            raw = _extract_with_markitdown(file_path)
        elif suffix in (".docx", ".doc"):
            raw = _extract_with_markitdown(file_path)
        else:
            raw = _extract_with_markitdown(file_path)
    except Exception as e:
        raw = f"[Extraction failed: {e}]"

    # Apply character limit for this document type
    limit = TYPE_CHAR_LIMITS.get(doc_type, 20_000)
    if len(raw) > limit:
        raw = raw[:limit] + f"\n\n[... document truncated at {limit:,} characters ...]"

    filename = path.name
    return f"=== {doc_type.upper()} | File: {filename} ===\n\n{raw}\n\n"


def _extract_with_markitdown(file_path: str) -> str:
    """Use markitdown CLI for PDF, PPTX, DOCX."""
    try:
        result = subprocess.run(
            ["python", "-m", "markitdown", file_path],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
        # Fallback for PDF
        return _extract_pdf_fallback(file_path)
    except Exception:
        return _extract_pdf_fallback(file_path)


def _extract_pdf_fallback(file_path: str) -> str:
    """PyPDF2 fallback for PDFs."""
    try:
        import PyPDF2
        text_parts = []
        with open(file_path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for i, page in enumerate(reader.pages):
                text = page.extract_text()
                if text and text.strip():
                    text_parts.append(f"[Page {i+1}]\n{text}")
        return "\n\n".join(text_parts) if text_parts else "[No text extracted from PDF]"
    except Exception as e:
        return f"[PDF extraction failed: {e}]"


def _extract_excel(file_path: str) -> str:
    """
    Extract key sheets from Excel financial models.
    Reads sheet names, prioritizes key sheets, returns structured text.
    """
    try:
        xl = pd.ExcelFile(file_path)
        all_sheets = xl.sheet_names

        # Determine which sheets to read
        priority_sheets = [s for s in all_sheets if any(
            key.lower() in s.lower() for key in EXCEL_KEY_SHEETS
        )]
        # Add first few sheets if nothing matched
        if not priority_sheets:
            priority_sheets = all_sheets[:8]
        # Cap at 12 sheets
        sheets_to_read = priority_sheets[:12]

        parts = [f"Excel workbook with {len(all_sheets)} sheets total.",
                 f"Sheets available: {', '.join(all_sheets[:30])}",
                 f"\nExtracting key sheets: {', '.join(sheets_to_read)}\n"]

        for sheet_name in sheets_to_read:
            try:
                df = pd.read_excel(xl, sheet_name=sheet_name, header=None)
                # Convert to readable text, skip fully empty rows
                rows = []
                for _, row in df.iterrows():
                    vals = [str(v) for v in row if pd.notna(v) and str(v).strip()]
                    if vals:
                        rows.append(" | ".join(vals[:10]))  # max 10 cols per row
                if rows:
                    sheet_text = "\n".join(rows[:80])  # max 80 rows per sheet
                    parts.append(f"\n--- Sheet: {sheet_name} ---\n{sheet_text}")
            except Exception as e:
                parts.append(f"\n--- Sheet: {sheet_name} --- [Error: {e}]")

        return "\n".join(parts)
    except Exception as e:
        return f"[Excel extraction failed: {e}]"


def build_deal_brief(deal_fields: dict, documents: list[dict]) -> str:
    """
    Assemble the complete deal brief from initialization fields
    and all extracted document content.

    documents: list of {"type": str, "text": str, "filename": str}
    """
    lines = ["=" * 70,
             "DEAL INITIALIZATION RECORD",
             "=" * 70]

    for key, val in deal_fields.items():
        if val:
            lines.append(f"{key}: {val}")

    lines.append("\n" + "=" * 70)
    lines.append("EXTRACTED DOCUMENT CONTENT")
    lines.append("=" * 70 + "\n")

    for doc in documents:
        lines.append(doc["text"])

    return "\n".join(lines)
