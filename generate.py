"""
generate.py — Opportunity Summary generation for Valor Associate Agent
Generates the OS section-by-section using the Claude API.
"""

import anthropic
from typing import Generator

# ── Section definitions ────────────────────────────────────────────────────────
# Each section has: a title, a focused instruction, and the source hint
# telling the model which parts of the deal brief to prioritize.

SECTIONS = [
    {
        "id": "investment_hypothesis",
        "title": "Section 1: Investment Hypothesis",
        "instruction": """
Write the Investment Hypothesis section of the Opportunity Summary.

This section contains exactly 2 paragraphs:

PARAGRAPH 1 — Vision and differentiation:
- Sentence 1: "[Company] is [what it does] as a [category/business model]."
- Sentence 2: N of 1 claim — "The Company has established '[N of 1]' positioning through [3 specific differentiated moats]."
- Sentence 3: Mission — "[Company] was founded in [year] with the mission of [mission]."
- Sentences 4-5: Product differentiation — what makes the offering different (superior product AND/OR cost/value ratio). Be specific.

PARAGRAPH 2 — Performance (follow-on deals) OR trajectory (new deals):
IF prior Valor investment exists (Total Valor Invested > 0 in deal record):
  - "Since Valor's [Round Name] underwriting in [Month Year], [Company] has achieved performance [ahead of / in line with / behind] Valor's Base Case [and within/outside Valor's standard ~20-25% tolerances of the Management Case]."
  - "[Key metric] [grew/declined] [X%] in [Year] to $[X]M ([+/-X%] vs. Valor Base Case)."
  - "In [current year], [Company] is tracking to $[X]M ([+/-X%] vs. Base Case)."
  - Add numbered callouts (¹ ²) for any material variance explanations.
IF new investment:
  - Describe current trajectory, key financial milestones, and diligence conviction.

Source: Company description, prior OS if available, vOS P2P Review forecasts table (actuals vs. plan), management presentation.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "background",
        "title": "Section 2: Background",
        "instruction": """
Write the Background section. One substantial paragraph (150-250 words) covering:
- How the founder(s) arrived at this idea (prior experience, market insight, founding moment)
- Company evolution from founding to present
- How Valor came to know this company (relationship origin, introduction source)
- Any prior Valor investment history
- What triggered this round and use of proceeds

Source: Management deck, data room, prior OS if available, vOS relationship data.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "strengths_considerations",
        "title": "Section 3: Strengths & Considerations",
        "instruction": """
Write the Strengths & Considerations section. Two-column format:

STRENGTHS (3-5 bullets):
- Each bullet: **Bold 2-4 word header.** 1-2 sentences of evidence.
- Draw from: IHE scoring, EY financial findings, customer survey, market overview, Glassdoor, operational metrics.

CONSIDERATIONS (3-4 bullets):
- Each bullet: **Bold 2-4 word header.** The risk, immediately followed by the mitigant or Valor's view.
- These are risk factors WITH mitigants — not just weaknesses.
- Draw from: EY financial caveats, legal findings, competitive threats, key person risk, market risks.

Be balanced. A one-sided strengths column signals confirmation bias.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "ihe_scorecard",
        "title": "Section 4: Investment Hypothesis Elements Scorecard",
        "instruction": """
Write the full IHE Scorecard across all 4 pillars and their sub-elements.

For EACH sub-element, provide:
- RATING: Green / Yellow / Red
- EXPANSION: 2-4 word descriptor
- COMMENTARY: 2-4 sentences of specific, evidence-based narrative with source citations
  (e.g., "Per EY financial DD...", "Per customer survey NPS of 72...", "Per BIA background check...")

PILLAR 1 — MANAGEMENT: Relationship | Skills/Traits/Attributes | Domain Experience/Expertise | Resources/Processes/Values
PILLAR 2 — FUNDAMENTALS: Market Positioning | Macro Perspective | Micro Perspective | Financials | Risk
PILLAR 3 — GROWTH: Scalability | Product Market Fit | Growth Rate | Operating Leverage | Cash Flow
PILLAR 4 — ASYMMETRIC RISK: Uniqueness of Asset | Information Advantage | Structure | Take Out Opportunity | Return Distribution

For follow-on deals, import vOS survey ratings as baseline for Management sub-elements.
Never write generic commentary — every sub-element must cite specific evidence from the deal brief.
If evidence is thin for a sub-element, write: "NOTE: Limited diligence evidence on this dimension. Recommend [specific action]."

Format as a structured table with all four pillars clearly delineated.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "transaction_overview",
        "title": "Section 5: Transaction Overview",
        "instruction": """
Write the Transaction Overview section. Two boxes:

INVESTMENT TERMS:
- Investment Amount and round structure (primary vs. secondary if applicable)
- Valuation (pre-money)
- Use of proceeds (per management)
- Security type and liquidation preference details
- Governance (board seat, observer, existing seats retained)
- Special terms (warrants, conversion features, pro-rata rights)

FUNDRAISING HISTORY (most recent first):
- Each prior round: Round name | Amount | Date | Pre-money valuation | Lead investors | Participants

Source: Term sheet, cap table, Cooley legal review, vOS Deals history, data room.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "portfolio_construction",
        "title": "Section 6: Portfolio Construction",
        "instruction": """
Write the Portfolio Construction section as a structured table with the following fields:

| Consideration | Elements | Notes |
- Position: Investment Size
- Concentration/Balance: Stage | Vertical | Segment
- Correlated Risks: List specific risk types (e.g., "Inflation Risk", "Regulatory Risk") with Positive/Negative/Neutral designation
- Units of Risk: Investment Amount ÷ $25M (Valor's standard unit)
- Platform Slots: Current platform company count + this deal (if known)
- Vintage Distribution: Investment year + relevant fund vintage context

If fund-level data is not available in the materials, populate what you can and flag: "NOTE: Fund-level portfolio data not available in materials — this section requires manual completion from vOS fund dashboard."

Source: vOS P2P Review Investment Summary table, deal record fields.
Write this section now.
""",
    },
    {
        "id": "key_relationships",
        "title": "Section 7: Key Relationships",
        "instruction": """
Write the Key Relationships section as two tables:

TABLE 1 — MANAGEMENT TEAM:
Columns: Name | Title | Summary Biography (2-3 sentences: prior roles, education, achievements) | Nature of Relationship (how/when Valor met them)
Include all named executives found in the deal brief.

TABLE 2 — CO-INVESTORS / ADVISORS:
Columns: Name | Title/Firm | Summary Biography | Nature of Relationship
Include all named investors and advisors.

Source: Management deck, data room bios, prior OS, company materials, co-investor information.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "potential_biases",
        "title": "Section 8: Potential Biases",
        "instruction": """
Write the Potential Biases section as a table with three rows:

| Type | Definition | Potential Bias In This Transaction |
- COGNITIVE: Tendency to jump to conclusions; heuristics; social proof; confirmation bias; status quo bias. → Write 1-3 specific cognitive biases relevant to THIS deal.
- EMOTIONAL: Taking action based on feelings instead of fact. → Write 1-2 specific emotional biases relevant to THIS deal.
- BELIEF: Biases rooted in preferences, incentives, habits. → Write 1-2 specific belief biases relevant to THIS deal.

The third column must be SPECIFIC to this transaction — not generic definitions.
Name the actual bias. Be intellectually honest. For example:
- "Excitement about founder's vision may be driving overweighted conviction on management before adequate track record established"
- "Valor's prior investments in this sector create positive anchoring toward familiar business models"
- "Follow-on dynamics may bias toward sunk cost rationalization"

Source: Deal context, prior relationship history, Valor's thesis areas, sector focus.
Write this section now.
""",
    },
    {
        "id": "dd_tracker",
        "title": "Section 9: Due Diligence Tracker",
        "instruction": """
Write the Due Diligence Tracker as a structured table.

Columns: Focus Area | Sub-Topic | Know | Don't Know / Scope | Responsible Party | Next Steps | Status | Valor Ops

Standard workstreams to include (use the Valor diligence guidelines matrix to determine which are Required vs. If Applicable for this deal type):
1. Standard Due Diligence Topics → Accounting/Tax & Financial Projections
2. Standard Due Diligence Topics → Legal (Cap Table, Contracts, IP)
3. Management & Background Checks + Glassdoor Analysis
4. Cybersecurity
5. Benefits & Insurance
6. ESG
7. Expert Calls
8. Customer Calls
9. Industry, Market & Regulatory
10. Technology (if applicable)
11. Supplier Diligence (if applicable)

For each workstream:
- KNOW: What the relevant diligence report shows (be specific, cite findings)
- DON'T KNOW / SCOPE: Open items still pending
- RESPONSIBLE PARTY: EY / Cooley / BIA / Cuesta / USI / CRS / Alphasights / Valor / Management
- NEXT STEPS: Specific actions to close open items
- STATUS: Complete / In Progress / Not Started

For any workstream where the relevant report IS in the deal brief, populate Know from those findings.
For any workstream where no report is provided, mark Status as Not Started and note what is needed.

Write this section now, fully populated from all diligence reports in the deal brief.
""",
    },
    {
        "id": "first_principles",
        "title": "Section 10: First Principles",
        "instruction": """
Write the First Principles section. This is the most analytically demanding section of the OS.

Structure the arc as follows (each step is its own slide/sub-section):

1. THE CORE PROBLEM — What pain exists, for whom, at what scale? State it at its most fundamental level, not as management describes it.

2. WHY THIS PROBLEM HAS PERSISTED — Why haven't incumbents solved it? What structural, economic, or technological barrier maintained the status quo?

3. WHY NOW — What specific change (macro condition, technological capability, regulatory shift, data availability) makes this solvable today that wasn't before?

4. WHY THIS COMPANY — What specific capability, asset, data moat, or insight makes this company positioned to solve it better than alternatives? Be precise.

5. WHAT YOU HAVE TO BELIEVE — State 3-5 explicit beliefs required to achieve the target return. Numbered list. If any one belief is wrong, the investment thesis fails.

6. THE BEAR CASE — State the honest first-principles argument AGAINST this investment. Do not minimize it.

Source: Company materials, expert call findings, market overview, EY financial findings, customer survey.
This section demonstrates that Valor has done original thinking — not just synthesized management's narrative.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "company_overview",
        "title": "Section 11: Company Overview",
        "instruction": """
Write the Company Overview section covering:

1. BUSINESS DESCRIPTION — What the company does, how it makes money, who it serves
2. PRODUCT/SERVICE CAPABILITIES — Key features and differentiators (specific, not generic)
3. OPERATING METRICS — The core KPIs for this business type (ARR, GWP, GMV, subscribers, units, etc.)
4. REVENUE BY SEGMENT — Breakdown with growth rates
5. GO-TO-MARKET — How the company acquires customers, key channels, sales motion
6. COMPETITIVE POSITIONING — Where this company sits vs. named competitors
7. TEAM STRUCTURE — Headcount, org structure, key roles

Source: Management deck, data room, market overview/market map, financial model.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
    {
        "id": "financial_overview",
        "title": "Section 12: Financial Overview & Returns",
        "instruction": """
Write the Financial Overview & Returns section covering:

FINANCIAL SUMMARY (by case — Management / Base / Downside):
- Revenue by year and YoY growth
- Gross margin trajectory
- EBITDA margin path and year of breakeven
- Key unit economics (LTV/CAC, payback period, contribution margin)
- Cash and runway

RETURNS SUMMARY:
- MOIC at Year 3, 4, 5 by case
- IRR by case
- Fund blended returns (if follow-on with prior investment)
- Probability-adjusted exit value and estimated exit year

VALUATION BENCHMARKING:
- Public comps with trading multiples
- Entry valuation multiple on key metric vs. comps
- Exit multiple range and basis for that range

DCF ANALYSIS:
- Valuation range across discount rate × terminal multiple sensitivity
- DCF as multiple of entry price

EXIT CONSIDERATIONS:
- Most likely exit paths (IPO, strategic M&A)
- Named potential strategic acquirers with specific rationale
- Precedent transactions

Source: Valor financial model (Output, Growth Returns, DCF Valuation, Yearly Summary, LTV Analysis sheets), market comps.
Write this section now, fully populated with specifics from the deal brief.
""",
    },
]


SYSTEM_PROMPT_HEADER = """You are an investment associate at Valor Equity Partners, a multi-stage technology investment firm. You have been assigned to underwrite a new investment opportunity following term sheet execution.

Your task is to generate a specific section of a comprehensive Opportunity Summary (OS) presentation for the Investment Committee. You will receive:
1. A deal brief containing all initialization fields and extracted content from due diligence documents
2. Any previously generated sections for context
3. A specific instruction for the section you must write now

Core principles:
- Write in Valor's voice: analytical, direct, evidence-based, intellectually honest
- Lead with findings, follow with evidence
- Always state numbers with context (vs. plan, vs. prior year, vs. comps)
- Cite sources for every specific claim: (Per EY financial DD), (Per Cooley legal review), (Per customer survey), etc.
- Never pad findings or fill data gaps with assumption
- When data is thin or missing, write: "NOTE: [specific gap]. Recommend [specific action] prior to IC."
- Surface risks honestly — IC's job is to weigh them, your job is to surface them

Valor's investment framework is built around hypothesis testing:
- Develop a positive investment hypothesis
- Collect evidence that validates or invalidates it
- Be wary of false positives — virtually all Valor investment mistakes exhibited red flags discoverable in due diligence
- Always consider the contrarian viewpoint

The Opportunity Summary has 12 sections total. Generate only the section specified in the instruction below.
"""


def generate_section(
    client: anthropic.Anthropic,
    section: dict,
    deal_brief: str,
    previous_sections: dict,
    model: str = "claude-sonnet-4-20250514",
) -> str:
    """Generate a single OS section via the Claude API."""

    # Build context from previous sections (abbreviated)
    prior_context = ""
    if previous_sections:
        prior_parts = []
        for sec_id, content in previous_sections.items():
            # Include abbreviated prior sections for continuity
            preview = content[:500] + "..." if len(content) > 500 else content
            prior_parts.append(f"[Previously generated - {sec_id}]\n{preview}")
        prior_context = "\n\n".join(prior_parts)

    user_message = f"""DEAL BRIEF:
{deal_brief}

{'PREVIOUSLY GENERATED SECTIONS (for continuity):' + chr(10) + prior_context if prior_context else ''}

SECTION TO GENERATE NOW:
{section['title']}

INSTRUCTION:
{section['instruction']}

Generate this section now. Be specific, evidence-based, and comprehensive. 
Use markdown formatting with clear headers, tables where appropriate, and bold text for emphasis.
"""

    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM_PROMPT_HEADER,
        messages=[{"role": "user", "content": user_message}],
    )

    return response.content[0].text


def generate_full_os(
    client: anthropic.Anthropic,
    deal_brief: str,
    model: str = "claude-sonnet-4-20250514",
    progress_callback=None,
) -> dict:
    """
    Generate the complete Opportunity Summary section by section.
    Returns dict of {section_id: content}.
    progress_callback(section_index, section_title) called before each section.
    """
    results = {}

    for i, section in enumerate(SECTIONS):
        if progress_callback:
            progress_callback(i, section["title"])

        content = generate_section(
            client=client,
            section=section,
            deal_brief=deal_brief,
            previous_sections=results,
            model=model,
        )
        results[section["id"]] = content

    return results


def format_full_os(deal_fields: dict, sections: dict) -> str:
    """Format the complete OS as a single markdown document."""
    company = deal_fields.get("Company", "Company")
    round_series = deal_fields.get("Round Series", "")
    fund = deal_fields.get("Target Fund", "")

    lines = [
        f"# {company} {round_series} Opportunity Summary",
        f"*{fund} | Valor Equity Partners | CONFIDENTIAL*",
        "",
        "---",
        "",
    ]

    for section in SECTIONS:
        sec_id = section["id"]
        if sec_id in sections:
            lines.append(f"## {section['title']}")
            lines.append("")
            lines.append(sections[sec_id])
            lines.append("")
            lines.append("---")
            lines.append("")

    return "\n".join(lines)
