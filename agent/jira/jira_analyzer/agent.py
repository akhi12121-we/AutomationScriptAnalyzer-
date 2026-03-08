"""Jira ticket analyser agent: config from agent.yaml, tools wired here."""

from pathlib import Path

import yaml
from crewai import Agent

from jira_automation.tools import (
    PantheonMatchFoldersTool,
    PantheonListPortalsTool,
    PantheonFoldersUnderPortalTool,
)

_AGENT_DIR = Path(__file__).resolve().parent


def _load_agent_config() -> dict:
    """Load agent role, goal, backstory from agent.yaml."""
    path = _AGENT_DIR / "agent.yaml"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def create_jira_analyzer_agent(model: str | None = None) -> Agent:
    """Create the Jira analyser agent. Config from agent.yaml; model optional."""
    cfg = _load_agent_config()
    kwargs = {
        "role": cfg.get("role", "Jira Ticket Analyser"),
        "goal": cfg.get("goal", ""),
        "backstory": cfg.get("backstory", ""),
        "verbose": cfg.get("verbose", True),
        "allow_delegation": cfg.get("allow_delegation", False),
        "tools": [
            PantheonMatchFoldersTool(),
            PantheonListPortalsTool(),
            PantheonFoldersUnderPortalTool(),
        ],
    }
    if model and model.strip():
        kwargs["llm"] = model.strip()
    return Agent(**kwargs)
