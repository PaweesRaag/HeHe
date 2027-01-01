from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_DIR = Path.home() / ".config" / "hehe"
STATE_FILE = APP_DIR / "state.json"
DEFAULT_SHARED_DIR = Path("/media/sf_Desktop/hehe")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_state(state_file: Path = STATE_FILE) -> dict[str, Any]:
    if not state_file.exists():
        return {"version": 1, "active_session_id": None, "sessions": {}}
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            raise ValueError("invalid state structure")
        data.setdefault("version", 1)
        data.setdefault("active_session_id", None)
        return data
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Cannot read HEHE state file {state_file}: {exc}") from exc


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def save_state(state: dict[str, Any], state_file: Path = STATE_FILE) -> None:
    atomic_write_json(state_file, state)


def ensure_session(state: dict[str, Any], *, activate: bool) -> tuple[str, bool]:
    """Return (session_id, is_new). Create a logical session if required."""
    active = state.get("active_session_id")
    if active and active in state["sessions"] and activate:
        session = state["sessions"][active]
        return active, session.get("status") == "awaiting_first_job"
    session_id = new_id("session")
    state["sessions"][session_id] = {
        "session_id": session_id,
        "created_at": utc_now(),
        "last_job_id": None,
        "status": "awaiting_first_job",
    }
    if activate:
        state["active_session_id"] = session_id
    return session_id, True


def validate_sources(raw_paths: list[str]) -> list[Path]:
    if not raw_paths:
        raise ValueError("Provide at least one file.")
    sources: list[Path] = []
    for raw in raw_paths:
        path = Path(raw).expanduser()
        try:
            resolved = path.resolve(strict=True)
        except FileNotFoundError as exc:
            raise ValueError(f"File not found: {raw}") from exc
        if not resolved.is_file():
            raise ValueError(f"Not a regular file: {raw}")
        if not os.access(resolved, os.R_OK):
            raise ValueError(f"File is not readable: {raw}")
        sources.append(resolved)
    return sources


def create_job(
    raw_paths: list[str],
    *,
    mode: str,
    shared_dir: Path = DEFAULT_SHARED_DIR,
    state_file: Path = STATE_FILE,
    prompt: str | None = None,
) -> dict[str, Any]:
    """Copy payloads, verify hashes, then atomically publish a .ready manifest."""
    if mode not in {"same", "new"}:
        raise ValueError("mode must be 'same' or 'new'")
    sources = validate_sources(raw_paths)
    shared_dir = shared_dir.expanduser().resolve()
    queue_dir = shared_dir / "queue" / "pending"
    payload_root = shared_dir / "payloads"
    queue_dir.mkdir(parents=True, exist_ok=True)
    payload_root.mkdir(parents=True, exist_ok=True)

    state = load_state(state_file)
    if mode == "same":
        session_id, is_new_session = ensure_session(state, activate=True)
        operation = "create" if is_new_session else "append"
    else:
        session_id, _ = ensure_session(state, activate=False)
        operation = "create"

    job_id = new_id("job")
    job_payload_dir = payload_root / job_id
    job_payload_dir.mkdir(parents=True, exist_ok=False)
    file_records: list[dict[str, Any]] = []

    try:
        for index, source in enumerate(sources, start=1):
            safe_name = Path(source.name).name
            destination_name = f"{index:03d}_{safe_name}"
            destination = job_payload_dir / destination_name
            shutil.copy2(source, destination)
            source_hash = sha256_file(source)
            copied_hash = sha256_file(destination)
            if source_hash != copied_hash:
                raise IOError(f"SHA-256 mismatch after copying {source}")
            mime, _ = mimetypes.guess_type(source.name)
            file_records.append({
                "name": source.name,
                "stored_name": destination_name,
                "relative_path": f"payloads/{job_id}/{destination_name}",
                "size_bytes": destination.stat().st_size,
                "sha256": copied_hash,
                "mime_type": mime or "application/octet-stream",
            })

        manifest = {
            "schema_version": 1,
            "job_id": job_id,
            "operation": operation,
            "session_id": session_id,
            "created_at": utc_now(),
            "source_host": "kali",
            "status": "pending",
            "instruction": (prompt or "Analyze the attached file(s). Summarize their contents, explain their purpose, identify notable findings or issues, and ground conclusions in the provided material.").strip(),
            "files": file_records,
        }
        ready_path = queue_dir / f"{job_id}.ready"
        atomic_write_json(ready_path, manifest)

        state["sessions"][session_id]["last_job_id"] = job_id
        state["sessions"][session_id]["status"] = "queued"
        save_state(state, state_file)
        return manifest
    except Exception:
        shutil.rmtree(job_payload_dir, ignore_errors=True)
        raise


def read_status(shared_dir: Path = DEFAULT_SHARED_DIR) -> dict[str, int]:
    shared_dir = shared_dir.expanduser()
    counts: dict[str, int] = {}
    for name, relative in {
        "pending": "queue/pending",
        "processing": "queue/processing",
        "completed": "queue/completed",
        "failed": "queue/failed",
    }.items():
        folder = shared_dir / relative
        counts[name] = len(list(folder.glob("*.json"))) + len(list(folder.glob("*.ready"))) if folder.exists() else 0
    return counts
