"""Task definition and runner for the Jira ticket analyser agent. Config from task.yaml."""

from pathlib import Path

import yaml
from crewai import Crew, Process, Task

from jira_automation.models import JiraAnalyzerOutput

from agent.jira.jira_analyzer.agent import create_jira_analyzer_agent

_TASK_DIR = Path(__file__).resolve().parent


def _load_task_config() -> dict:
    """Load task description and expected_output from task.yaml."""
    path = _TASK_DIR / "task.yaml"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def create_analyzer_task(agent):
    """Create the Jira analyser task from task.yaml; injects guidance and ticket_description."""
    cfg = _load_task_config()
    description = (cfg.get("description") or "").strip()
    guidance = (cfg.get("guidance") or "").strip()
    if guidance:
        description = f"{description}\n\nContext / guidance to apply:\n{guidance}\n"
    description = f"{description}\nJira ticket description:\n{{ticket_description}}"
    return Task(
        description=description,
        expected_output=cfg.get("expected_output") or "Structured output: ticket_number, modules, matching_folders, available_portals, needs_clarification, clarification_message.",
        agent=agent,
        output_pydantic=JiraAnalyzerOutput,
    )


def run_jira_analyzer(
    ticket_description: str,
    pantheon_json_path: str = "",
    model: str | None = None,
) -> tuple[object, dict]:
    """
    Run the Jira analyser crew. Returns (crew result, task output dict with 'analyzer' key).
    Optional pantheon_json_path to override pantheonProject.json location.
    Optional model: OpenAI model name (e.g. gpt-4o, gpt-4o-mini).
    """
    agent = create_jira_analyzer_agent(model=model)
    task = create_analyzer_task(agent)
    crew = Crew(
        agents=[agent],
        tasks=[task],
        process=Process.sequential,
        verbose=True,
    )
    inputs = {"ticket_description": ticket_description}
    result = crew.kickoff(inputs=inputs)
    task_outputs = {}
    if hasattr(task, "output") and task.output:
        task_outputs["analyzer"] = task.output
    return result, task_outputs
