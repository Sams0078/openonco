# RFC: V4.0 — Medical Literature RAG and Citation Verification

- **Status:** `Future Research` (no RAG code, LLM clients, or `pgvector` setup in `v0.1.0`)
- **Target Release:** `V4.0`

## Motivation
Researchers reviewing abnormal hematology or morphology outputs often need rapid lookup of peer-reviewed hematology literature. Standard LLM retrieval pipelines risk hallucinated citations, outdated/retracted papers, or license-violating full-text scraping.

## Proposed Research Scope
1. **Source Verification & License Gating:**
   - Index only open-access, license-verified medical literature with canonical **DOI / PMID** identifiers (e.g., PubMed Central Open Access subset).
   - Reject unverified web scrapes and non-redistributable paywalled full text.
2. **Retraction & Errata Checks:**
   - Cross-check indexed papers against retraction/correction metadata before retrieval; exclude or flag retracted sources automatically.
3. **Vector Storage Evaluation (`pgvector`):**
   - Evaluate PostgreSQL `pgvector` inside the existing PostgreSQL deployment before considering any standalone vector database (see [ADR-006](../adr/006-postgres-and-pgvector-strategy.md)).
4. **Claim-to-Passage Citation Validation & Abstention:**
   - Every generated research summary statement must map to a verifiable retrieved passage with DOI/PMID and section/page span.
   - If supporting evidence is absent, conflicting, or below verification thresholds, the system must explicitly abstain with **`INSUFFICIENT_EVIDENCE`** rather than fabricating an answer.

## Entry Criteria
- `v1.0.0` security hardening complete.
- Automated citation-grounding and abstention evaluation suite defined before enabling any UI integration.
