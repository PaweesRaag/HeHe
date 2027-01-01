from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openai import OpenAI

# Fixed model for every HEHE job. Change only as a deliberate project-wide decision.
MODEL = "gpt-6.2-sol"
MAX_REQUEST_BYTES = 50 * 1024 * 1024
FILE_EXPIRY_SECONDS = 30 * 24 * 60 * 60
DEFAULT_INSTRUCTION = (
    "Analyze the attached file(s). Summarize their contents, explain their purpose, "
    "identify notable findings or issues, and ground conclusions in the provided material."
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def layout(root: Path) -> None:
    for name in ("queue/pending", "queue/processing", "queue/completed", "queue/failed", "payloads", "responses", "state"):
        (root / name).mkdir(parents=True, exist_ok=True)


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=30)
    db.execute("""CREATE TABLE IF NOT EXISTS jobs(
        job_id TEXT PRIMARY KEY, session_id TEXT, operation TEXT, status TEXT,
        created_at TEXT, updated_at TEXT, detail TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS sessions(
        session_id TEXT PRIMARY KEY, mock_conversation_id TEXT, created_at TEXT)""")
    columns = {row[1] for row in db.execute("PRAGMA table_info(sessions)")}
    if "openai_conversation_id" not in columns:
        db.execute("ALTER TABLE sessions ADD COLUMN openai_conversation_id TEXT")
    db.commit()
    return db


def validate(root: Path, manifest_path: Path) -> dict[str, Any]:
    try:
        job = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"invalid manifest JSON: {exc}") from exc
    required = ("schema_version", "job_id", "operation", "session_id", "created_at", "status", "files")
    missing = [key for key in required if key not in job]
    if missing:
        raise ValueError("missing manifest fields: " + ", ".join(missing))
    if job["schema_version"] != 1 or job["operation"] not in {"create", "append"} or job["status"] != "pending":
        raise ValueError("unsupported schema, operation, or manifest status")
    if not str(job["job_id"]).startswith("job_") or not str(job["session_id"]).startswith("session_"):
        raise ValueError("invalid job/session identifier")
    if not isinstance(job["files"], list) or not job["files"]:
        raise ValueError("files must be a non-empty array")
    total = 0
    for item in job["files"]:
        for key in ("name", "stored_name", "relative_path", "size_bytes", "sha256"):
            if key not in item:
                raise ValueError(f"file entry missing {key}")
        rel = Path(item["relative_path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("unsafe payload path")
        payload = (root / rel).resolve()
        try:
            payload.relative_to(root.resolve())
        except ValueError as exc:
            raise ValueError("payload path escapes HEHE root") from exc
        if not payload.is_file():
            raise ValueError(f"payload missing: {rel}")
        size = payload.stat().st_size
        if size != int(item["size_bytes"]):
            raise ValueError(f"size mismatch: {item['stored_name']}")
        if sha256(payload).lower() != str(item["sha256"]).lower():
            raise ValueError(f"SHA-256 mismatch: {item['stored_name']}")
        total += size
    if total > MAX_REQUEST_BYTES:
        raise ValueError(f"combined files exceed the Responses API 50 MiB input-file limit ({total} bytes)")
    job["instruction"] = str(job.get("instruction") or DEFAULT_INSTRUCTION).strip()
    if not job["instruction"]:
        raise ValueError("instruction is empty")
    return job


def claim(root: Path) -> Path | None:
    candidates = list((root / "queue/pending").glob("*.ready"))

    def order(path: Path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return (data.get("created_at", ""), 0 if data.get("operation") == "create" else 1, path.name)
        except Exception:
            return ("9999", 9, path.name)

    for source in sorted(candidates, key=order):
        destination = root / "queue/processing" / source.name
        try:
            os.replace(source, destination)
            return destination
        except (FileNotFoundError, PermissionError):
            continue
    return None


def ensure_conversation(db: sqlite3.Connection, client: OpenAI, job: dict[str, Any]) -> str:
    sid = job["session_id"]
    row = db.execute("SELECT openai_conversation_id FROM sessions WHERE session_id=?", (sid,)).fetchone()
    if job["operation"] == "create":
        if row and row[0]:
            return row[0]
        conversation = client.conversations.create(metadata={"hehe_session_id": sid})
        conv_id = conversation.id
        db.execute(
            "INSERT INTO sessions(session_id,mock_conversation_id,created_at,openai_conversation_id) VALUES(?,?,?,?) "
            "ON CONFLICT(session_id) DO UPDATE SET openai_conversation_id=excluded.openai_conversation_id",
            (sid, None, now(), conv_id),
        )
        db.commit()
        return conv_id
    if not row or not row[0]:
        raise ValueError("APPEND received before CREATE/session mapping")
    return row[0]


def upload_inputs(client: OpenAI, root: Path, job: dict[str, Any]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    content: list[dict[str, str]] = [{"type": "input_text", "text": job["instruction"]}]
    uploaded: list[dict[str, str]] = []
    for item in job["files"]:
        path = (root / item["relative_path"]).resolve()
        with path.open("rb") as stream:
            remote = client.files.create(
                file=stream,
                purpose="user_data",
                expires_after={"anchor": "created_at", "seconds": FILE_EXPIRY_SECONDS},
            )
        content.append({"type": "input_file", "file_id": remote.id})
        uploaded.append({"name": item["name"], "file_id": remote.id})
    return content, uploaded


def save_result(root: Path, job: dict[str, Any], conversation_id: str, response: Any, uploaded: list[dict[str, str]]) -> dict[str, Any]:
    usage = getattr(response, "usage", None)
    usage_data = None
    if usage is not None:
        usage_data = {
            "input_tokens": getattr(usage, "input_tokens", None),
            "output_tokens": getattr(usage, "output_tokens", None),
            "total_tokens": getattr(usage, "total_tokens", None),
        }
    record = {
        "job_id": job["job_id"], "session_id": job["session_id"],
        "operation": job["operation"], "model": MODEL,
        "conversation_id": conversation_id, "response_id": response.id,
        "created_at": now(), "usage": usage_data, "uploaded_files": uploaded,
        "output_text": response.output_text or "",
    }
    out = root / "responses"
    (out / f"{job['job_id']}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / f"{job['job_id']}.md").write_text(
        f"# HEHE response — {job['job_id']}\n\n"
        f"- Session: `{job['session_id']}`\n- Conversation: `{conversation_id}`\n"
        f"- Response: `{response.id}`\n- Model: `{MODEL}`\n\n---\n\n{record['output_text']}\n",
        encoding="utf-8",
    )
    return record


def process(root: Path, path: Path, db: sqlite3.Connection, client: OpenAI) -> None:
    job_id = path.stem
    request_started = False
    try:
        job = validate(root, path)
        job_id, sid = job["job_id"], job["session_id"]
        previous = db.execute("SELECT status FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if previous and previous[0] in {"completed", "needs_review", "submitting"}:
            raise ValueError(f"job already has terminal/ambiguous state '{previous[0]}'; refusing duplicate submission")
        unresolved = db.execute(
            "SELECT job_id FROM jobs WHERE session_id=? AND status='needs_review' LIMIT 1", (sid,)
        ).fetchone()
        if unresolved and unresolved[0] != job_id:
            raise ValueError(f"session has unresolved submission {unresolved[0]}; review it before continuing")
        db.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status='validating',updated_at=excluded.updated_at,detail=NULL",
            (job_id, sid, job["operation"], "validating", job["created_at"], now(), None),
        )
        db.commit()
        conversation_id = ensure_conversation(db, client, job)
        db.execute("UPDATE jobs SET status='uploading',updated_at=? WHERE job_id=?", (now(), job_id))
        db.commit()
        content, uploaded = upload_inputs(client, root, job)
        db.execute("UPDATE jobs SET status='submitting',updated_at=? WHERE job_id=?", (now(), job_id))
        db.commit()
        request_started = True
        response = client.responses.create(
            model=MODEL,
            conversation=conversation_id,
            input=[{"role": "user", "content": content}],
        )
        record = save_result(root, job, conversation_id, response, uploaded)
        detail = {"conversation_id": conversation_id, "response_id": response.id, "usage": record["usage"]}
        db.execute("UPDATE jobs SET status='completed',updated_at=?,detail=? WHERE job_id=?", (now(), json.dumps(detail), job_id))
        db.commit()
        shutil.move(str(path), str(root / "queue/completed" / path.name))
        usage = record["usage"] or {}
        print(f"[OK] {job_id} -> {MODEL} | conversation={conversation_id} | tokens={usage.get('total_tokens', 'n/a')}")
    except Exception as exc:
        status = "needs_review" if request_started else "failed"
        try:
            db.execute(
                "INSERT INTO jobs VALUES(?,?,? ,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,updated_at=excluded.updated_at,detail=excluded.detail",
                (job_id, "unknown", "unknown", status, now(), now(), str(exc)),
            )
            db.commit()
        except sqlite3.Error:
            pass
        if path.exists():
            shutil.move(str(path), str(root / "queue/failed" / path.name))
        print(f"[{status.upper()}] {job_id}: {exc}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="HEHE Windows API agent (M3B)")
    parser.add_argument("--root", default=str(Path.home() / "Desktop" / "hehe"))
    parser.add_argument("--poll", type=float, default=1.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.poll <= 0:
        parser.error("--poll must be greater than zero")
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY environment variable is not set")
    root = Path(args.root).expanduser().resolve()
    layout(root)
    db = connect(root / "state" / "hehe-agent.sqlite3")
    client = OpenAI(max_retries=0, timeout=180.0)
    print("HEHE Windows Agent (M3B / OpenAI API mode)")
    print(f"Root: {root}\nModel: {MODEL}\nAPI key: configured (value hidden)")
    try:
        while True:
            path = claim(root)
            if path:
                process(root, path, db, client)
                continue
            if args.once:
                break
            time.sleep(args.poll)
    except KeyboardInterrupt:
        print("\nStopping agent...")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
