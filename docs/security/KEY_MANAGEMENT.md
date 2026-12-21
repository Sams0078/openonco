# Key Management Specification

> **Status:** `Planned` (`M5` / `v1.0.0` application-level encryption; `V5.0` external KMS & automated rotation)

---

## Scope

In `v0.1.0` (`M1–M4`), OpenOnco runs in local non-PHI research mode and does not require `FIELD_ENCRYPTION_KEY_BASE64` to be active. Application-level field encryption is scheduled for **`v1.0.0` (`M5`)** using Python's `cryptography` library (`AESGCM`).

---

## AES-256-GCM Record Envelope (`v1.0.0`)

Encrypted fields will be stored as versioned envelopes containing:

| Field | Specification |
| --- | --- |
| `algorithm` | `AES-256-GCM` (256-bit / 32-byte symmetric key) |
| `key_version` | Integer or version tag (e.g., `v1`) identifying which key encrypted the record |
| `nonce` | 12-byte (96-bit) cryptographically random nonce generated per encryption call (`os.urandom(12)`); **never reused** with the same key |
| `ciphertext` | Encrypted payload bytes |
| `auth_tag` | 16-byte (128-bit) GCM authentication tag verifying integrity and authenticity |

Associated Authenticated Data (AAD) will bind the record context (such as table/record ID and `key_version`) so ciphertexts cannot be silently transplanted across rows.

---

## Local `.env` Handling Rules

- Copy [.env.example](../../.env.example) to `.env` locally; `.env`, `.env.local`, and `.env.*.local` are strictly gitignored.
- **Never** commit real keys, tokens, or database passwords to Git, issues, or PRs.
- When `FIELD_ENCRYPTION_KEY_BASE64` is enabled in `v1.0.0`, startup validation must verify that the decoded key is exactly **32 bytes** and fail closed if malformed.
- Do not log key material or derived secrets in `structlog` output or exception tracebacks.

---

## Deferred `V5.0` Key Management

External KMS integration (e.g., cloud KMS / HashiCorp Vault), envelope encryption with per-record DEKs, and automated online re-encryption/key-rotation jobs are **deferred to `V5.0`** (see [docs/rfc/v5-unified-platform-and-operations.md](../rfc/v5-unified-platform-and-operations.md)). Including `key_version` in `v1.0.0` ensures forward compatibility without premature infrastructure complexity.
