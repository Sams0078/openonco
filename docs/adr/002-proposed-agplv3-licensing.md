# ADR-002: Proposed GNU AGPL-3.0 Licensing

- **Status:** Proposed (pending formal legal and upstream compatibility review)
- **Date:** 2026-12-21

## Context
OpenOnco is an open-source research platform for blood-cancer screening research. Because medical research software can be deployed as a hosted network service without distributing binaries, permissive licenses allow proprietary forks to withhold safety, evaluation, and bias fixes.

## Decision
Adopt **GNU Affero General Public License v3.0 (`AGPL-3.0`)** (present in [LICENSE](../../LICENSE)) as the **proposed license** for OpenOnco, while explicitly noting that formal legal review and dependency/dataset license compatibility verification must be completed before broader institutional release (`v1.0.0` / `M5`).

## Consequences
- **Positive:** Encourages reciprocal sharing of improvements, bug fixes, and safety mitigations even when deployed over a network.
- **Negative / Trade-offs:** Some commercial or institutional adopters restrict `AGPL-3.0` software; every third-party dependency and dataset license must be audited for compatibility before distribution.
- **Guardrail:** Never distribute third-party datasets inside the repository; upstream dataset licenses remain governed by their respective owners (see [DATA_PROVENANCE_AND_LICENSING.md](../datasets/DATA_PROVENANCE_AND_LICENSING.md)).
