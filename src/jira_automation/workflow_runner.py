"""Workflow runner with progress callbacks for UI/CLI."""

from typing import Any, Callable

from jira_automation.agents.crew_def import run_crew


def run_jira_workflow(
    ticket_description: str,
    ticket_number_override: str = "",
    on_step_start: Callable[[str, str], None] | None = None,
    on_step_end: Callable[[str, Any], None] | None = None,
    on_progress: Callable[[str], None] | None = None,
):
    """
    Run the full Jira automation workflow with optional progress callbacks.

    - on_step_start(step_name, message): called when a step begins
    - on_step_end(step_name, result): called when a step completes
    - on_progress(message): generic progress message (e.g. for streaming)
    """
    steps = [
        ("parse", "Agent 1: Parsing Jira ticket..."),
        ("search", "Agent 2: Searching test suite..."),
    ]

    def _notify(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    if on_progress:
        on_progress("Starting Jira Automation workflow.")
    if on_step_start:
        on_step_start("workflow", "Starting crew kickoff...")

    try:
        result, task_outputs = run_crew(ticket_description, ticket_number_override)
    except Exception as e:
        if on_step_end:
            on_step_end("workflow", {"error": str(e)})
        raise

    if on_step_end:
        on_step_end("workflow", {"result": str(result), "task_outputs": task_outputs})

    summary = _build_summary(result, task_outputs)
    if on_progress:
        on_progress(summary)
    return result, task_outputs, summary


def _build_summary(crew_result: Any, task_outputs: dict) -> str:
    """Build a human-readable summary of the run."""
    lines = ["=== Workflow Summary ==="]
    if task_outputs.get("parse"):
        out = task_outputs["parse"]
        if hasattr(out, "pydantic") and out.pydantic:
            p = out.pydantic
            lines.append(f"Ticket: {getattr(p, 'ticket_number', 'N/A')}")
            lines.append(f"Modules: {getattr(p, 'modules', [])}")
            lines.append(f"Needs clarification: {getattr(p, 'needs_clarification', False)}")
        else:
            lines.append(f"Parse output: {getattr(out, 'raw', out)}")
    if task_outputs.get("search"):
        out = task_outputs["search"]
        if hasattr(out, "pydantic") and out.pydantic:
            paths = getattr(out.pydantic, "test_file_paths", [])
            lines.append(f"Test paths found: {len(paths)}")
        else:
            lines.append(f"Search output: {getattr(out, 'raw', out)}")
    lines.append("=== End Summary ===")
    return "\n".join(lines)
