# Contributing to OpenOnco

Thank you for your interest in contributing to OpenOnco. Please review the scope, architecture boundaries, and data governance rules below before opening a pull request.

---

## Local Development Workflow

### Backend & Offline Research (`apps/api`)
- Runtime: **Python `3.12.10`** managed via **`uv`** (`requires-python = ">=3.11,<3.13"`).
- Sync environment:
  ```bash
  cd apps/api
  uv sync --extra research --extra dev
  ```
- Planned quality/security commands (once source and tests exist in `M1+`):
  ```bash
  uv run ruff check .
  uv run mypy app
  uv run pytest
  uv run bandit -r app
  uv run pip-audit
  ```

### Frontend (`apps/web`)
- Runtime: **Next.js `16.5.3`** (App Router, TypeScript, Tailwind CSS `4.3.3`) via **`npm`**.
- Install and verify:
  ```bash
  cd apps/web
  npm install
  npx tsc --noEmit
  npm run lint
  npm run build
  ```

### Database Configuration
- `DATABASE_URL` is configured via `.env` (copied from [.env.example](.env.example)).
- Native **PostgreSQL `18.6`** or temporary local SQLite can be used during early development. Docker Compose packaging is deferred to `v0.1.0` release polish (`M4`).

### Commit Conventions
Use **Conventional Commits** (`docs:`, `feat:`, `fix:`, `chore:`, `test:`, `refactor:`). Keep commits focused and logical.

---

## Strict Architectural Boundaries

1. **`apps/api` must never import from `research/`.**
   - Offline dataset preparation, training, and evaluation live exclusively in `research/`.
   - The serving API loads only validated artifacts referenced by `models/registry/*.manifest.json`.
2. **ML engines (`apps/api/app/engines/`) must not access patient ORM tables.**
   - Engines accept only anonymized domain schemas passed across the in-process anonymization boundary (see [docs/adr/003-in-process-anonymization-boundary.md](docs/adr/003-in-process-anonymization-boundary.md)).
3. **No speculative `V2.0–V5.0` directories or unused dependencies.**
   - Keep `v0.1.0` lean. Proposals for `V2.0–V5.0` belong in `docs/rfc/` or via the Research RFC issue template.

---

## Data, Clinical Rules & Benchmark Standards

- **No PHI / No Real Patient Data:** Never commit or upload real patient records, identifiers, or unstripped microscopy images.
- **Datasets:** Every candidate dataset must document upstream source URL, license verification, units, and patient/subject grouping keys before download or training. See [docs/datasets/DATA_PROVENANCE_AND_LICENSING.md](docs/datasets/DATA_PROVENANCE_AND_LICENSING.md) and use the Dataset Proposal issue template.
- **Clinical Reference Ranges & Rules:** Any draft CBC reference range or rule must include explicit units, peer-reviewed literature citations, and a `draft` / `research-only` label. Use the Clinical Rule Review issue template.
- **Benchmarks:** Never fabricate or estimate metrics. Entries in [docs/models/BENCHMARKS.md](docs/models/BENCHMARKS.md) must come from real offline runs with Git commit SHA, dataset SHA-256, split ID, and reproducible config path.
- **Status Labels:** Keep all documentation aligned with the 5-label taxonomy (`Implemented`, `In Development`, `Planned`, `Experimental`, `Future Research`).
