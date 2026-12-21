# Changelog

All notable changes to OpenOnco will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Bootstrap (`59c97d4`):** Initialized `v0.1.0` modular monolith directory skeleton, repository hygiene files (`.gitignore`, `.editorconfig`, `.env.example`, `data/README.md`, `models/README.md`, `models/registry/README.md`), `apps/api` Python `3.12.10` + `uv` environment (`torch 2.11.0+cu128`), and clean `apps/web` `Next.js 16.5.3` starter scaffold with `recharts`, `lucide-react`, and `zod`.
- **`M0` (In Development):** Added root governance documentation (`README.md`, `ROADMAP.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`), architecture and security specifications, 6 ADRs, JSON Schema Draft 2020-12 model manifest schema (`models/manifest.schema.json`), dataset and model governance docs, reproducibility/leakage standards, `V2.0–V5.0` RFCs, and GitHub issue/PR templates.
