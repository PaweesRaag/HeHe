#!/usr/bin/env bash
set -Eeuo pipefail
REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SHARED_ROOT="${HEHE_SHARED_DIR:-/media/sf_Desktop/hehe}"
VENV_DIR="${HOME}/.venvs/hehe"
fail() { echo "[HEHE] ERROR: $*" >&2; exit 1; }
[[ -d "$REPO_ROOT/kali-cli/hehe_cli" ]] || fail "Run from a HEHE repository checkout."
[[ $EUID -ne 0 ]] || fail "Do not run with sudo."
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3,10))'; then
  sudo apt-get update
  sudo apt-get install -y python3 python3-venv python3-pip git
fi
if [[ ! -d /media/sf_Desktop ]] || ! mountpoint -q /media/sf_Desktop; then
  echo "[HEHE] Mount a VirtualBox shared folder named Desktop at /media/sf_Desktop, then rerun."
  if getent group vboxsf >/dev/null 2>&1 && ! id -nG "$USER" | tr ' ' '\n' | grep -qx vboxsf; then
    sudo usermod -aG vboxsf "$USER"
    echo "[HEHE] Added you to vboxsf; log out/in before rerunning."
  fi
  exit 1
fi
mkdir -p "$SHARED_ROOT"/{queue/pending,queue/processing,queue/completed,queue/failed,payloads,responses,state}
mkdir -p "$(dirname "$VENV_DIR")"
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install "$REPO_ROOT/kali-cli"
"$VENV_DIR/bin/hehe" --help >/dev/null
echo "[HEHE] Kali setup complete. CLI: $VENV_DIR/bin/hehe"
echo "[HEHE] Shared queue: $SHARED_ROOT"
echo "Add to ~/.bashrc: export PATH=\"$VENV_DIR/bin:\$PATH\""
echo 'Example: hehe -n ~/evidence.pcap -p "Summarize this capture."'
