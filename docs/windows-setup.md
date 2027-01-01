# Windows worker setup

1. Install Python 3.10 or newer.
2. Ensure the VirtualBox shared directory is mounted at `%USERPROFILE%\Desktop\hehe` (or pass another path with `--root`).
3. Create a virtual environment and install dependencies:

```powershell
cd path\to\HeHe\windows-agent
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest
```

4. Set `OPENAI_API_KEY` in the current PowerShell process. For masked entry:

```powershell
$secureKey = Read-Host "Enter OpenAI API key" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
try {
    $env:OPENAI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}
```

5. Validate and test:

```powershell
.\.venv\Scripts\python.exe -m py_compile .\hehe_agent\api_agent.py
.\.venv\Scripts\python.exe -m pytest -q
```

6. Process one queued job:

```powershell
.\.venv\Scripts\python.exe -m hehe_agent.api_agent --root "$env:USERPROFILE\Desktop\hehe" --once
```

For continuous operation, omit `--once` and stop with Ctrl+C.

## Credentials and billing

The API is billed separately from a ChatGPT subscription. Ensure the API project has credits before submitting jobs. Disable automatic recharge if you intend to use prepaid credits only. Never commit keys or put them in manifests.
