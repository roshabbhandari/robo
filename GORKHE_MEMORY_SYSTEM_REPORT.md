# GORKHE Rover — Memory System Report

## Storage and consent behavior

- `backend/app/memory.py` stores memory records, FTS5 search rows, command
  history, feedback, and the persistent memory preference in SQLite.
- Persistent memory is **disabled by default**. While disabled, the AI chat
  path does not retrieve saved memories or automatically store chat turns.
- Dashboard-managed writes/imports require memory to be enabled and explicit
  consent. Users can inspect, add/edit, delete, export, and import saved
  records through the memory routes and Memory Studio.
- Secret-like strings are redacted before memory insertion; normalized
  same-type duplicates are deduplicated. Imported records do not gain verified
  status merely from being imported.
- Voice conversation turns and synthesized PCM are held in memory temporarily
  with configured/short retention; uploaded microphone audio is not written to
  disk by the voice pipeline.

## Boundaries and gaps

- The memory store is not associated with a QR/NFC-verified person. Saved
  profile preferences are not yet selectively scoped into AI context.
- Enabling memory is a global backend preference, not per-profile consent.
- Optional Chroma/vector retrieval depends on configuration and provider
  support; successful live embedding access is not verified.
- Dashboard source and API tests exist, but no browser end-to-end memory
  workflow has been run.
- This report does not claim database encryption or a physical-device privacy
  test.

## Verification

Focused API and store tests cover the disabled default, explicit preference,
consent-gated management, redaction/deduplication, and export/import behavior.
The latest complete suite totals are recorded in `GORKHE_SYSTEM_STATUS.md`.
Memory data must be included in protected backup handling; the existing
backup/restore workflow has separate limitations documented in
`GORKHE_FEATURE_INTEGRATION_MATRIX.md`.

## Sources

- `backend/app/memory.py`
- `backend/app/memory_service.py`
- `backend/app/main.py`
- `backend/app/models.py`
- `dashboard/index.html`
- `dashboard/app.js`
- `backend/tests/test_memory.py`
- `backend/tests/test_api.py`
