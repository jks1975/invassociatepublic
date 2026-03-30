"""
app.py — Valor Investment Associate Agent
A Streamlit application for generating Opportunity Summary presentations
from due diligence documents using the Claude API.

Usage:
    streamlit run app.py
"""

import streamlit as st
import anthropic
import tempfile
import os
import time
from pathlib import Path
from datetime import datetime

from extract import extract_text, build_deal_brief, TYPE_CHAR_LIMITS
from generate import generate_full_os, format_full_os, SECTIONS

# ── Page config ────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Valor Associate Agent",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ─────────────────────────────────────────────────────────────────

st.markdown("""
<style>
    .main-header { font-size: 1.8rem; font-weight: 700; color: #1a1a2e; margin-bottom: 0.2rem; }
    .sub-header { font-size: 0.95rem; color: #666; margin-bottom: 2rem; }
    .section-badge {
        background: #f0f4ff; border-left: 3px solid #4a6cf7;
        padding: 0.5rem 1rem; margin: 0.5rem 0; border-radius: 0 4px 4px 0;
        font-size: 0.85rem; color: #333;
    }
    .complete-badge {
        background: #f0fff4; border-left: 3px solid #22c55e;
        padding: 0.5rem 1rem; margin: 0.5rem 0; border-radius: 0 4px 4px 0;
        font-size: 0.85rem; color: #333;
    }
    .warning-box {
        background: #fffbeb; border: 1px solid #f59e0b;
        padding: 0.75rem 1rem; border-radius: 6px; margin: 1rem 0;
        font-size: 0.85rem;
    }
    .stButton button { width: 100%; }
</style>
""", unsafe_allow_html=True)

# ── Document types ─────────────────────────────────────────────────────────────

DOC_TYPES = list(TYPE_CHAR_LIMITS.keys())

# ── Sidebar: Configuration ─────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### ⚡ Valor Associate Agent")
    st.markdown("*Investment Underwriting Assistant*")
    st.divider()

    # API Key
    st.markdown("**Anthropic API Key**")
    api_key = st.text_input(
        "API Key",
        type="password",
        placeholder="sk-ant-...",
        help="Your Anthropic API key. Never shared or stored.",
        label_visibility="collapsed",
    )

    st.divider()

    # Model selection
    st.markdown("**Model**")
    model = st.selectbox(
        "Model",
        options=[
            "claude-sonnet-4-20250514",
            "claude-opus-4-20250514",
        ],
        label_visibility="collapsed",
        help="Sonnet is faster and more cost-efficient. Opus produces higher-quality output for complex deals.",
    )

    st.divider()

    # Section selection
    st.markdown("**Sections to Generate**")
    all_sections = st.checkbox("Generate all 12 sections", value=True)
    if not all_sections:
        selected_sections = st.multiselect(
            "Select sections",
            options=[s["title"] for s in SECTIONS],
            default=[s["title"] for s in SECTIONS[:4]],
            label_visibility="collapsed",
        )
    else:
        selected_sections = [s["title"] for s in SECTIONS]

    st.divider()
    st.markdown("""
    <div style="font-size: 0.75rem; color: #888;">
    Generation time: ~45-60 seconds per section<br>
    Full OS (~12 sections): ~10-12 minutes
    </div>
    """, unsafe_allow_html=True)


# ── Main layout ────────────────────────────────────────────────────────────────

st.markdown('<div class="main-header">Valor Associate Agent</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Generate a complete Opportunity Summary from your due diligence documents.</div>', unsafe_allow_html=True)

# ── Tab layout ─────────────────────────────────────────────────────────────────

tab1, tab2, tab3 = st.tabs(["📋 Deal Setup", "📄 Documents", "📊 Generate OS"])

# ── TAB 1: Deal Initialization ─────────────────────────────────────────────────

with tab1:
    st.markdown("### Deal Initialization")
    st.markdown("Fill in the term sheet fields. These will be passed directly to the agent.")

    col1, col2 = st.columns(2)

    with col1:
        deal_name = st.text_input("Name (deal codename or company)", placeholder="e.g., Project Nirvana")
        company = st.text_input("Company (legal entity name)", placeholder="e.g., Nirvana Insurance Technologies Inc.")
        stage = st.selectbox("Stage", ["", "Venture", "Growth", "VOF", "Other"])
        round_series = st.selectbox(
            "Round Series",
            ["", "Seed", "Series A", "Series B", "Series B-1", "Series B-2",
             "Series C", "Series D", "Series E", "Convertible Note", "Secondary", "Other"]
        )
        investment_type = st.selectbox(
            "Investment Type",
            ["", "Growth Lead", "Growth Non-Lead", "Venture Lead", "Venture Non-Lead",
             "Convertible Note Lead", "Convertible Note Non-Lead"]
        )
        lead_type = st.selectbox("Lead Type", ["", "Lead", "Non-Lead", "Co-Lead"])

    with col2:
        target_fund = st.text_input("Target Fund", placeholder="e.g., Fund VII / VOF II")
        investment_amount = st.text_input("Investment Amount", placeholder="e.g., $25M primary + $10M secondary")
        target_close = st.text_input("Target Close Date", placeholder="e.g., Q1 2025")
        partners = st.text_input("Partner(s) Assigned", placeholder="e.g., Jon Shulkin, Vivek Pattipati")
        monitoring_lead = st.text_input("Monitoring Service Lead", placeholder="e.g., Jake Benedict")
        team_assigned = st.text_input("Team Assigned", placeholder="e.g., Leah Lam, Noa Attias")
        total_invested = st.text_input(
            "Total Valor Invested (prior rounds)",
            placeholder="e.g., $24M (leave blank if new investment)",
            help="Total capital deployed in prior rounds. If blank, treated as new investment."
        )

    # Store in session state
    st.session_state["deal_fields"] = {
        "Name": deal_name,
        "Company": company,
        "Stage": stage,
        "Round Series": round_series,
        "Investment Type": investment_type,
        "Lead Type": lead_type,
        "Target Fund": target_fund,
        "Investment Amount": investment_amount,
        "Target Close Date": target_close,
        "Partners Assigned": partners,
        "Monitoring Service Lead": monitoring_lead,
        "Team Assigned": team_assigned,
        "Total Valor Invested": total_invested,
    }

    # Deal type detection
    is_followon = bool(total_invested and total_invested.strip() and total_invested.strip() not in ["0", "$0", "N/A", "n/a"])
    deal_type_label = "Follow-On Investment" if is_followon else "New Investment"
    st.markdown(f"**Detected deal type:** `{deal_type_label}` {'(performance-to-plan section will be included)' if is_followon else '(new investment template)'}")


# ── TAB 2: Document Upload ─────────────────────────────────────────────────────

with tab2:
    st.markdown("### Upload Due Diligence Documents")
    st.markdown("Upload all available documents. Label each with its document type so the agent knows how to parse it.")

    uploaded_files = st.file_uploader(
        "Drop files here (PDF, PPTX, XLSX, DOCX)",
        type=["pdf", "pptx", "xlsx", "docx", "xls", "ppt"],
        accept_multiple_files=True,
        help="Upload all available DD documents. You can upload up to 20 files.",
    )

    if uploaded_files:
        st.markdown(f"**{len(uploaded_files)} file(s) uploaded.** Assign a type to each:")
        st.markdown("")

        doc_assignments = []

        for i, file in enumerate(uploaded_files):
            col_name, col_type = st.columns([2, 3])
            with col_name:
                st.markdown(f"**{file.name}**")
                st.markdown(f"<small>{file.size / 1024:.0f} KB</small>", unsafe_allow_html=True)
            with col_type:
                # Auto-suggest document type based on filename
                default_type = _suggest_doc_type(file.name)
                doc_type = st.selectbox(
                    f"Type for {file.name}",
                    options=DOC_TYPES,
                    index=DOC_TYPES.index(default_type) if default_type in DOC_TYPES else 0,
                    key=f"doctype_{i}",
                    label_visibility="collapsed",
                )
            doc_assignments.append({"file": file, "type": doc_type})

        st.session_state["doc_assignments"] = doc_assignments
        st.success(f"✓ {len(uploaded_files)} files ready. Proceed to Generate OS tab.")
    else:
        st.markdown("""
        <div class="warning-box">
        ℹ️ No files uploaded yet. You can still generate a partial OS from deal fields alone,
        but quality will be significantly better with DD documents attached.
        </div>
        """, unsafe_allow_html=True)
        st.session_state["doc_assignments"] = []


def _suggest_doc_type(filename: str) -> str:
    """Suggest a document type based on filename keywords."""
    name = filename.lower()
    if "ey" in name and ("tax" in name or "fiscal" in name):
        return "EY Tax Due Diligence Report"
    if "ey" in name or "financial" in name and "key finding" in name:
        return "EY Financial Due Diligence Report"
    if "cooley" in name or "legal" in name or "red flag" in name:
        return "Legal DD Report (Cooley or other)"
    if "cuesta" in name or "tech" in name and "diligence" in name:
        return "Technology DD Report (Cuesta)"
    if "crs" in name or "insurance" in name or "casualty" in name:
        return "Insurance DD Report (CRS)"
    if "usi" in name or "benefit" in name:
        return "Benefits DD Report (USI)"
    if "bia" in name or "background" in name:
        return "Background Check Report (BIA)"
    if "glassdoor" in name:
        return "Glassdoor Summary"
    if "customer" in name or "survey" in name or "call" in name:
        return "Customer Survey / Call Notes"
    if "expert" in name:
        return "Expert Call Notes"
    if "supplier" in name or "vendor" in name:
        return "Supplier Diligence Report"
    if "market" in name and "overview" in name:
        return "Market Overview"
    if "opportunity" in name or "os_" in name or "_os" in name:
        return "Opportunity Summary (Prior Round)"
    if "model" in name or "valu" in name or ".xlsx" in name or ".xls" in name:
        return "Financial Model (Excel)"
    if "p2p" in name or "portfolio" in name:
        return "vOS P2P Review"
    if "vos" in name or "board" in name and "survey" in name:
        return "vOS Board Survey"
    if "deck" in name or "presentation" in name or "mgmt" in name:
        return "Management Presentation / Deck"
    return "Other"


# ── TAB 3: Generate ────────────────────────────────────────────────────────────

with tab3:
    st.markdown("### Generate Opportunity Summary")

    # Pre-flight checks
    checks = []
    if not api_key:
        checks.append("❌ API key not provided (enter in sidebar)")
    else:
        checks.append("✅ API key provided")

    deal_fields = st.session_state.get("deal_fields", {})
    has_company = bool(deal_fields.get("Company") or deal_fields.get("Name"))
    if has_company:
        company_label = deal_fields.get("Company") or deal_fields.get("Name")
        checks.append(f"✅ Deal record: {company_label}")
    else:
        checks.append("⚠️ No company name entered (recommended)")

    doc_assignments = st.session_state.get("doc_assignments", [])
    if doc_assignments:
        checks.append(f"✅ {len(doc_assignments)} document(s) uploaded")
    else:
        checks.append("⚠️ No documents uploaded (OS will be lower quality)")

    for check in checks:
        st.markdown(check)

    st.divider()

    # Generate button
    can_generate = bool(api_key)
    if st.button(
        "🚀 Generate Opportunity Summary",
        disabled=not can_generate,
        type="primary",
        use_container_width=True,
    ):
        _run_generation(
            api_key=api_key,
            model=model,
            deal_fields=deal_fields,
            doc_assignments=doc_assignments,
            selected_sections=selected_sections,
        )

    # Show previous output if exists
    if "generated_os" in st.session_state and st.session_state["generated_os"]:
        st.divider()
        st.markdown("### Generated Opportunity Summary")

        # Download button
        company_name = deal_fields.get("Company") or deal_fields.get("Name") or "Company"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        filename = f"{company_name.replace(' ', '_')}_OS_{timestamp}.md"

        st.download_button(
            label="⬇️ Download as Markdown",
            data=st.session_state["generated_os"],
            file_name=filename,
            mime="text/markdown",
            use_container_width=True,
        )

        # Display sections
        for section in SECTIONS:
            sec_id = section["id"]
            if sec_id in st.session_state.get("sections_dict", {}):
                with st.expander(f"📄 {section['title']}", expanded=False):
                    st.markdown(st.session_state["sections_dict"][sec_id])


def _run_generation(api_key, model, deal_fields, doc_assignments, selected_sections):
    """Extract documents, build deal brief, generate OS section by section."""

    client = anthropic.Anthropic(api_key=api_key)

    # Step 1: Extract documents
    with st.status("📂 Extracting documents...", expanded=True) as status:
        documents = []
        for assignment in doc_assignments:
            file = assignment["file"]
            doc_type = assignment["type"]
            st.write(f"Extracting: {file.name} ({doc_type})")

            # Save to temp file
            suffix = Path(file.name).suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(file.getvalue())
                tmp_path = tmp.name

            try:
                text = extract_text(tmp_path, doc_type)
                documents.append({
                    "type": doc_type,
                    "filename": file.name,
                    "text": text,
                })
            finally:
                os.unlink(tmp_path)

        deal_brief = build_deal_brief(deal_fields, documents)
        brief_tokens_est = len(deal_brief) // 4
        st.write(f"✓ Deal brief assembled: ~{brief_tokens_est:,} tokens")
        status.update(label=f"✓ {len(documents)} documents extracted", state="complete")

    # Step 2: Generate sections
    sections_to_generate = [s for s in SECTIONS if s["title"] in selected_sections]
    total = len(sections_to_generate)
    sections_dict = {}

    progress_bar = st.progress(0, text="Starting generation...")
    section_status = st.empty()
    output_container = st.container()

    for i, section in enumerate(sections_to_generate):
        section_status.markdown(
            f'<div class="section-badge">⚙️ Generating ({i+1}/{total}): {section["title"]}</div>',
            unsafe_allow_html=True
        )
        progress_bar.progress((i) / total, text=f"Generating section {i+1} of {total}...")

        try:
            content = generate_section_with_retry(
                client=client,
                section=section,
                deal_brief=deal_brief,
                previous_sections=sections_dict,
                model=model,
            )
            sections_dict[section["id"]] = content

            with output_container:
                with st.expander(f"✅ {section['title']}", expanded=False):
                    st.markdown(content)

        except Exception as e:
            sections_dict[section["id"]] = f"[Generation failed for this section: {str(e)}]"
            st.error(f"Section failed: {section['title']} — {str(e)}")

    progress_bar.progress(1.0, text="✓ Generation complete")
    section_status.markdown(
        f'<div class="complete-badge">✅ All {total} sections generated</div>',
        unsafe_allow_html=True
    )

    # Assemble and store
    full_os = format_full_os(deal_fields, sections_dict)
    st.session_state["generated_os"] = full_os
    st.session_state["sections_dict"] = sections_dict

    st.success(f"✅ Opportunity Summary complete — {total} sections generated. Download below.")
    st.rerun()


def generate_section_with_retry(client, section, deal_brief, previous_sections, model, retries=2):
    """Generate a section with simple retry logic."""
    from generate import generate_section
    for attempt in range(retries + 1):
        try:
            return generate_section(client, section, deal_brief, previous_sections, model)
        except anthropic.RateLimitError:
            if attempt < retries:
                time.sleep(30)
            else:
                raise
        except anthropic.APIError as e:
            if attempt < retries:
                time.sleep(10)
            else:
                raise


# ── Footer ─────────────────────────────────────────────────────────────────────

st.divider()
st.markdown(
    "<div style='text-align: center; color: #aaa; font-size: 0.75rem;'>"
    "Valor Associate Agent · Confidential · For internal use only"
    "</div>",
    unsafe_allow_html=True
)
