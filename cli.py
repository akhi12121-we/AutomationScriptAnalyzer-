#!/usr/bin/env python3
"""
Terminal interface for Jira Automation Crew.
Usage: uv run python cli.py "Jira ticket description here"
   or:  uv run python cli.py --file path/to/ticket.txt
"""

import argparse
import sys
from pathlib import Path

# Project root
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "src"))


def _progress(msg: str) -> None:
    print(f"  → {msg}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Jira Automation Crew from the terminal.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "ticket_description",
        nargs="?",
        default="",
        help="Jira ticket description text (or use --file).",
    )
    parser.add_argument(
        "--file",
        "-f",
        type=Path,
        help="Read ticket description from file.",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Only print final summary.",
    )
    args = parser.parse_args()

    if args.file:
        if not args.file.exists():
            print(f"Error: File not found: {args.file}", file=sys.stderr)
            return 1
        ticket_description = args.file.read_text(encoding="utf-8")
    else:
        ticket_description = args.ticket_description or ""

    if not ticket_description.strip():
        print("Error: Provide ticket description as argument or via --file.", file=sys.stderr)
        return 1

    if not args.quiet:
        print("Jira Automation Crew")
        print("=" * 50)
        _progress("Starting workflow...")

    try:
        from jira_automation.workflow_runner import run_jira_workflow

        result, task_outputs, summary = run_jira_workflow(
            ticket_description,
            on_progress=None if args.quiet else _progress,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print()
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
