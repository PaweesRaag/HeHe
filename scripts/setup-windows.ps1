# HEHE Windows host setup
[CmdletBinding()]
param([string]$SharedRoot = (Join-Path $env:USERPROFILE "Desktop\hehe"), [switch]$RunWorker)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$AgentDir = Join-Path $RepoRoot "windows-agent"
$VenvDir = Join-Path $AgentDir ".venv"
$Python = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path (Join-Path $AgentDir "hehe_agent\api_agent.py"))) { throw "Run from a HEHE repository checkout." }
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Install Python 3.10+ with the Python Launcher, then rerun." }
$Version = & py -3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$Parts = $Version.Trim().Split('.')
if ([int]$Parts[0] -lt 3 -or ([int]$Parts[0] -eq 3 -and [int]$Parts[1] -lt 10)) { throw "Python 3.10+ required; found $Version." }
Write-Host "[HEHE] Preparing shared queue: $SharedRoot" -ForegroundColor Cyan
@("queue\pending","queue\processing","queue\completed","queue\failed","payloads","responses","state") | ForEach-Object { New-Item -ItemType Directory -Force -Path (Join-Path $SharedRoot $_) | Out-Null }
if (-not (Test-Path $Python)) { & py -3 -m venv $VenvDir }
& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $AgentDir "requirements.txt") pytest
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& $Python -m py_compile (Join-Path $AgentDir "hehe_agent\api_agent.py")
if ($LASTEXITCODE -ne 0) { throw "Syntax check failed." }
Push-Location $AgentDir
try { & $Python -m pytest -q; if ($LASTEXITCODE -ne 0) { throw "Worker tests failed." } } finally { Pop-Location }
Write-Host "[HEHE] Setup complete. No API key was saved." -ForegroundColor Green
Write-Host "Ensure this path maps to the same VirtualBox shared folder mounted in Kali at /media/sf_Desktop."
if ($RunWorker) {
    if (-not $env:OPENAI_API_KEY) {
        $Secure = Read-Host "OpenAI API key (hidden input)" -AsSecureString
        $Bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
        try { $env:OPENAI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Bstr) }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Bstr) }
    }
    if (-not $env:OPENAI_API_KEY) { throw "OPENAI_API_KEY was not provided." }
    Write-Warning "Starting worker may submit queued jobs and incur API charges. Press Ctrl+C to stop."
    & $Python -m hehe_agent.api_agent --root $SharedRoot
} else {
    Write-Host "To start later, set OPENAI_API_KEY in this PowerShell window, then run:"
    Write-Host ('& "{0}" -m hehe_agent.api_agent --root "{1}"' -f $Python,$SharedRoot)
    Write-Host "Or rerun setup with -RunWorker to enter the key securely and start."
}
