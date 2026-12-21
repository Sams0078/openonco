# RFC: V5.0 — Unified Open Research Platform & Operations

- **Status:** `Future Research` (no `k8s/`, `terraform/`, or KMS code on disk in `v0.1.0`)
- **Target Release:** `V5.0`

## Motivation
Once `V1.0–V4.0` research engines mature, institutional labs may need stronger operational isolation, enterprise key management, and reproducible cross-site benchmark sharing while preserving local-first privacy.

## Proposed Research Scope
1. **Selective Worker Extraction:**
   - Extract dedicated GPU inference or RAG indexing workers **only** if concrete triggers in [PLATFORM_EVOLUTION.md](../architecture/PLATFORM_EVOLUTION.md) (GPU contention, memory footprint, or RAG throughput) are met.
2. **Enterprise Key Management & Automated Rotation:**
   - Extend `v1.0.0` `key_version` AES-256-GCM envelopes to support external KMS / Vault integration and automated background key rotation.
3. **Collaborative Open Benchmark Registry:**
   - Standardized manifest exchange and reproducible evaluation harness allowing external research labs to submit verified, non-PHI aggregate benchmark results against shared schemas.

## Entry Criteria
- Proven institutional adoption needs and completion of `v1.0.0` security hardening (`M5`).
