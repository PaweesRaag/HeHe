# Windows API agent

M3B Windows worker for the HEHE shared-folder queue. It validates manifests and payload hashes, maintains SQLite job/session mappings, uploads input files, calls the OpenAI Responses API, and writes JSON and Markdown responses.

Install with Python 3.10+:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest
```

Set `OPENAI_API_KEY` in the current process, then run:

```powershell
.\.venv\Scripts\python.exe -m hehe_agent.api_agent --root "$env:USERPROFILE\Desktop\hehe"
```

Add `--once` for one pass. The model constant is currently `gpt-6.2-sol`.

The orchestration test uses a fake API client and does not incur API charges. The first live request in the development environment was rejected because the API project had no credits; a successful live response is still unverified.
