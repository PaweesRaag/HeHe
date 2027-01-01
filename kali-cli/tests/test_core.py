import json
from pathlib import Path

from hehe_cli.core import create_job, load_state


def test_same_creates_then_appends(tmp_path: Path):
    source_a = tmp_path / "a.txt"
    source_b = tmp_path / "b.txt"
    source_a.write_text("alpha")
    source_b.write_text("beta")
    shared = tmp_path / "shared"
    state_file = tmp_path / "state.json"

    first = create_job([str(source_a)], mode="same", shared_dir=shared, state_file=state_file)
    second = create_job([str(source_b)], mode="same", shared_dir=shared, state_file=state_file)

    assert first["operation"] == "create"
    assert second["operation"] == "append"
    assert first["session_id"] == second["session_id"]
    assert (shared / "queue/pending" / f"{first['job_id']}.ready").exists()
    assert (shared / first["files"][0]["relative_path"]).read_text() == "alpha"


def test_new_preserves_active_session(tmp_path: Path):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("a")
    b.write_text("b")
    shared = tmp_path / "shared"
    state_file = tmp_path / "state.json"

    first = create_job([str(a)], mode="same", shared_dir=shared, state_file=state_file)
    second = create_job([str(b)], mode="new", shared_dir=shared, state_file=state_file)
    third = create_job([str(a)], mode="same", shared_dir=shared, state_file=state_file)

    assert second["operation"] == "create"
    assert second["session_id"] != first["session_id"]
    assert third["session_id"] == first["session_id"]
    assert load_state(state_file)["active_session_id"] == first["session_id"]


def test_explicit_new_session_first_same_job_is_create(tmp_path: Path):
    from hehe_cli.core import ensure_session, save_state

    source = tmp_path / "first.txt"
    source.write_text("first")
    state_file = tmp_path / "state.json"
    state = load_state(state_file)
    sid, created = ensure_session(state, activate=True)
    assert created is True
    save_state(state, state_file)

    job = create_job([str(source)], mode="same", shared_dir=tmp_path / "shared", state_file=state_file)
    assert job["operation"] == "create"
    assert job["session_id"] == sid


def test_instruction_is_written_to_manifest(tmp_path: Path):
    source = tmp_path / "evidence.txt"
    source.write_text("evidence")
    shared = tmp_path / "shared"
    job = create_job(
        [str(source)], mode="new", shared_dir=shared,
        state_file=tmp_path / "state.json", prompt="Review this evidence carefully.",
    )
    manifest_path = shared / "queue/pending" / f"{job['job_id']}.ready"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["instruction"] == "Review this evidence carefully."
