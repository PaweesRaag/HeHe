# Kali CLI

Install from this directory:

```bash
python3 -m venv ~/.venvs/hehe
source ~/.venvs/hehe/bin/activate
pip install .
hehe --help
```

The CLI supports `-n FILE...` to create a new logical session, `-s FILE...` to append to the active session, `-p/--prompt` for inline instructions, and `--prompt-file` for UTF-8 prompt files. It also supports queue status and local session management.
