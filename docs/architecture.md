# Architecture

## Components

### Kali CLI

The Kali CLI resolves source files, copies them to `payloads/<job_id>/`, verifies SHA-256 hashes, and atomically publishes a manifest in `queue/pending/`.

### Shared transport

The shared directory is the transport boundary. Kali writes payloads and ready manifests. The Windows agent atomically moves each manifest to `queue/processing/`, then moves it to `queue/completed/` or `queue/failed/`.

### Windows API worker

The worker validates job data, persists state in SQLite, maps logical HEHE sessions to OpenAI Conversation IDs, uploads files with the `user_data` purpose, submits a Responses API request, and saves Markdown/JSON output.

### Legacy M3A mock worker

The mock worker records simulated submissions. It is useful for testing transport and session behavior without API calls. Do not run it alongside the API worker against the same queue root.

## Session mapping

HEHE session IDs are local logical identifiers, not ChatGPT web conversation IDs. The Windows SQLite database stores the corresponding API Conversation ID. A `create` job starts a conversation; an `append` job reuses the mapped conversation.

## Trust boundary

The worker treats payloads as data and does not execute them. It validates path traversal, resolved path containment, file length, and SHA-256 before upload. Treat challenge files as untrusted input.
