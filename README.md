# HEHE — Host-Enabled Handoff Engine

HEHE is a terminal-first handoff system for sending files and instructions from Kali Linux to an OpenAI API worker running on a Windows host. It is designed for time-boxed CTF and security-research workflows where repeatedly switching to a browser to upload evidence is disruptive.

## Architecture

```text
Kali CLI -> VirtualBox shared folder -> Windows API worker -> OpenAI Responses API
    ^                                                               |
    +---------------- local Markdown / JSON responses --------------+
```

The Kali CLI creates job manifests with logical session IDs, prompt instructions, file metadata, sizes, and SHA-256 digests. The Windows worker validates manifests and payloads, uploads inputs, submits Responses API requests, and writes results locally.

HEHE is API-only. It does not automate the ChatGPT website, and API conversations do not appear in the ChatGPT sidebar. API usage is billed separately from a ChatGPT subscription.

## Repository structure

- `kali-cli/` — Kali-side CLI package.
- `windows-agent/` — Windows OpenAI API worker.
- `legacy/m3a-mock-agent/` — notes on the earlier mock-worker milestone.
- `docs/` — architecture, setup, protocol, CTF workflow, roadmap.
- `examples/` — reusable prompt instructions.

## Quick start (Kali)

```bash
python3 -m venv ~/.venvs/hehe
source ~/.venvs/hehe/bin/activate
cd kali-cli
pip install .
hehe -n challenge.pdf -p "Summarize the challenge and identify likely attack surfaces."
hehe -s source.c source.h -p "Analyze these files in the context of the challenge."
hehe --status
```

For longer instructions:

```bash
hehe -n capture.pcap --prompt-file ./examples/instructions.txt
```

## Windows worker

See [Windows setup](docs/windows-setup.md). The worker needs Python, the dependencies in `windows-agent/requirements.txt`, an `OPENAI_API_KEY`, and API billing credits.

The working M3B agent is configured for `gpt-6.2-sol`. Verify model availability and current pricing for your API project before use.

## Project status

The Kali-side CLI and shared-folder queue creation have been exercised. The M3B Windows worker validates manifests, checks payload sizes and SHA-256 hashes, maps HEHE logical sessions to API conversations, uploads files, submits Responses API requests, and saves JSON/Markdown outputs.

A successful live model response has **not** yet been verified: the first live request was rejected because the API project had no remaining credits. The local worker test suite previously reported one passing test; broader integration testing remains on the roadmap.

The worker marks uncertain post-submission failures as `needs_review` and avoids automatic replay. Inspect ambiguous jobs before retrying to prevent duplicate requests.

## Security

Never commit API keys, tokens, passwords, `.env` files, private CTF materials, local queues, payloads, SQLite state, generated responses, virtual environments, or caches. Treat all challenge files and prompt text as untrusted input.

## License

MIT. See [LICENSE](LICENSE).
