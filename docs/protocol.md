# Queue and manifest protocol

Each CLI submission creates a `*.ready` JSON manifest in `queue/pending/` and copies files into `payloads/<job-id>/`.

Important fields:

- `schema_version`: manifest schema version.
- `job_id`: unique job identifier.
- `operation`: `create` or `append`.
- `session_id`: HEHE logical session identifier.
- `status`: initially `pending`.
- `instruction`: prompt text supplied with `-p` or `--prompt-file`.
- `files`: original name, stored name, relative path, byte size, SHA-256 and MIME type.

The Windows worker atomically moves a pending manifest into `queue/processing/`, validates the manifest and payloads, then routes it to `completed/` on success or `failed/` on error.

A failure after a Responses API submission has begun may have an ambiguous outcome. The worker records `needs_review` in SQLite to avoid silently replaying the same job. Inspect the response and job state before retrying.
