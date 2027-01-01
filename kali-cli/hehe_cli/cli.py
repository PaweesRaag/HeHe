from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core import (
    DEFAULT_SHARED_DIR, STATE_FILE, create_job, load_state,
    read_status, save_state, ensure_session,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hehe",
        description="Send files from Kali to an OpenAI API conversation through a shared-folder handoff.",
        epilog="Examples: hehe -s a.txt b.txt | hehe -n report.pdf | hehe --status",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("-s", dest="same", nargs="+", metavar="FILE", help="append files to the active conversation; create one if none is active")
    mode.add_argument("-n", dest="new", nargs="+", metavar="FILE", help="create a new conversation for these files; preserve the current active conversation")
    prompt_group = parser.add_mutually_exclusive_group()
    prompt_group.add_argument("-p", "--prompt", help="instruction to send with the file(s)")
    prompt_group.add_argument("--prompt-file", type=Path, help="read the instruction from a UTF-8 text file")
    parser.add_argument("--shared-dir", type=Path, default=DEFAULT_SHARED_DIR, help=f"shared transport directory (default: {DEFAULT_SHARED_DIR})")
    parser.add_argument("--status", action="store_true", help="show shared queue counts")
    parser.add_argument("--sessions", action="store_true", help="list locally tracked sessions")
    parser.add_argument("--switch", metavar="SESSION_ID", help="make an existing session active")
    parser.add_argument("--new-session", action="store_true", help="create and activate a logical session for the next -s submission")
    parser.add_argument("--close-session", action="store_true", help="clear the active session without deleting conversation history")
    parser.add_argument("--version", action="version", version=f"hehe {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.same or args.new:
            files = args.same or args.new
            mode = "same" if args.same else "new"
            prompt = args.prompt
            if args.prompt_file:
                prompt = args.prompt_file.expanduser().read_text(encoding="utf-8").strip()
                if not prompt:
                    raise ValueError("Prompt file is empty.")
            if prompt is not None and not prompt.strip():
                raise ValueError("Prompt cannot be empty.")
            manifest = create_job(files, mode=mode, shared_dir=args.shared_dir, prompt=prompt)
            print(f"[✓] Job queued: {manifest['job_id']}")
            print(f"    Operation : {manifest['operation'].upper()}")
            print(f"    Session   : {manifest['session_id']}")
            print(f"    Files     : {len(manifest['files'])}")
            print(f"    Transport : {args.shared_dir / 'queue' / 'pending' / (manifest['job_id'] + '.ready')}")
            return 0

        state = load_state()
        if args.status:
            counts = read_status(args.shared_dir)
            print("HEHE queue status")
            for key, value in counts.items():
                print(f"  {key:10} {value}")
            return 0
        if args.sessions:
            active = state.get("active_session_id")
            if not state["sessions"]:
                print("No sessions tracked yet.")
                return 0
            for sid, session in state["sessions"].items():
                marker = "*" if sid == active else " "
                print(f"{marker} {sid}  {session.get('status', 'unknown')}  {session.get('created_at', '')}")
            print("* = active session")
            return 0
        if args.switch:
            if args.switch not in state["sessions"]:
                raise ValueError(f"Unknown session: {args.switch}")
            state["active_session_id"] = args.switch
            save_state(state)
            print(f"[✓] Active session: {args.switch}")
            return 0
        if args.new_session:
            sid, _ = ensure_session(state, activate=True)
            save_state(state)
            print(f"[✓] Created and activated logical session: {sid}")
            print("    The Windows agent will create its API conversation when the first file is submitted.")
            return 0
        if args.close_session:
            state["active_session_id"] = None
            save_state(state)
            print("[✓] Active session cleared. Existing conversations are untouched.")
            return 0
        parser.print_help()
        return 0
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"hehe: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
