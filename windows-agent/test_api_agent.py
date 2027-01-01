import hashlib
import importlib.util
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

# The tests exercise orchestration with a fake client; no API key or network is used.
stub = types.ModuleType("openai")
stub.OpenAI = object
sys.modules.setdefault("openai", stub)

MODULE_PATH = Path(__file__).parent / "hehe_agent" / "api_agent.py"
spec = importlib.util.spec_from_file_location("hehe_api_agent_test", MODULE_PATH)
agent = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = agent
spec.loader.exec_module(agent)


class FakeClient:
    def __init__(self):
        self.conversations = SimpleNamespace(create=self.create_conversation)
        self.files = SimpleNamespace(create=self.create_file)
        self.responses = SimpleNamespace(create=self.create_response)
        self.calls = []

    def create_conversation(self, metadata):
        self.calls.append(("conversation", metadata))
        return SimpleNamespace(id="conv_test_123")

    def create_file(self, file, purpose, expires_after):
        self.calls.append(("file", purpose, expires_after))
        return SimpleNamespace(id="file_test_123")

    def create_response(self, model, conversation, input):
        self.calls.append(("response", model, conversation, input))
        return SimpleNamespace(
            id="resp_test_123", output_text="Test analysis completed.",
            usage=SimpleNamespace(input_tokens=100, output_tokens=25, total_tokens=125),
        )


def test_api_job_create_and_save_response(tmp_path: Path):
    root = tmp_path / "shared"
    agent.layout(root)
    payload = root / "payloads" / "job_test" / "001_evidence.txt"
    payload.parent.mkdir(parents=True)
    payload.write_text("benign test evidence")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    job = {
        "schema_version": 1, "job_id": "job_test", "operation": "create",
        "session_id": "session_test", "created_at": "2027-01-01T00:00:00Z",
        "status": "pending", "instruction": "Analyze this test file.",
        "files": [{"name": "evidence.txt", "stored_name": "001_evidence.txt",
                    "relative_path": "payloads/job_test/001_evidence.txt",
                    "size_bytes": payload.stat().st_size, "sha256": digest}],
    }
    ready = root / "queue" / "processing" / "job_test.ready"
    ready.write_text(json.dumps(job))
    db = agent.connect(root / "state" / "hehe-agent.sqlite3")
    fake = FakeClient()
    agent.process(root, ready, db, fake)
    assert (root / "queue" / "completed" / "job_test.ready").exists()
    assert (root / "responses" / "job_test.md").exists()
    assert db.execute("SELECT status FROM jobs WHERE job_id='job_test'").fetchone()[0] == "completed"
    assert db.execute("SELECT openai_conversation_id FROM sessions WHERE session_id='session_test'").fetchone()[0] == "conv_test_123"
    assert any(call[0] == "response" and call[1] == agent.MODEL for call in fake.calls)
    db.close()
