"""Load configuration from YAML with env overrides."""

import os
from pathlib import Path

import yaml


def _project_root() -> Path:
    """Return the AutomationScriptAnalyzer project root (where app.py, scripts/, config/ live)."""
    return Path(__file__).resolve().parent.parent.parent


def _find_config_path() -> Path:
    """Resolve config path: config.local.yaml > config.yaml > config/config.yaml."""
    base = _project_root()
    for name in ("config.local.yaml", "config.yaml", "config/config.yaml"):
        p = base / name
        if p.exists():
            return p
    return base / "config" / "config.yaml"


def load_config() -> dict:
    """Load merged config from YAML and environment."""
    path = _find_config_path()
    if not path.exists():
        return _default_config()

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    # Env overrides
    repo_path = os.environ.get("JIRA_AUTOMATION_REPO_PATH") or data.get("repository", {}).get("path")
    if repo_path:
        data.setdefault("repository", {})["path"] = repo_path

    return data


def get_project_root() -> Path:
    """Return this project's root directory (Scriptdetails/ lives here)."""
    return _project_root()


def get_scriptdetails_pantheon_path() -> Path:
    """
    Return path to pantheonProject.json inside Scriptdetails/ (project root).
    One-time generate writes here; Jira analyser loads from here.
    """
    cfg = load_config()
    project_root = get_project_root()
    scriptdetails_dir = cfg.get("paths", {}).get("scriptdetails_dir", "Scriptdetails")
    filename = cfg.get("paths", {}).get("pantheon_project_file") or cfg.get("pantheon", {}).get("project_file") or "pantheonProject.json"
    return project_root / scriptdetails_dir / filename


def get_repo_root() -> Path:
    """
    Return the repository root directory.
    If repository.path points at the test root (e.g. .../repo/tests), returns its parent
    so that pantheonProject.json and other paths are resolved against the repo root.
    """
    cfg = load_config()
    path_str = cfg.get("repository", {}).get("path", "")
    if not path_str:
        return Path(".").resolve()
    path = Path(path_str).expanduser().resolve()
    if not path.exists():
        return path
    test_root_name = cfg.get("paths", {}).get("test_root", "tests")
    if path.name == test_root_name:
        return path.parent
    return path


def get_jira_base_url() -> str:
    """Return Jira base URL from config or env (e.g. https://your-domain.atlassian.net)."""
    cfg = load_config()
    return (os.environ.get("JIRA_URL") or cfg.get("jira", {}).get("url", "") or "").strip()


def get_jira_email_domain() -> str:
    """Return email domain to append when user enters username only (e.g. welocalize.com)."""
    cfg = load_config()
    return (cfg.get("jira", {}).get("email_domain", "welocalize.com") or "welocalize.com").strip()


def _default_config() -> dict:
    return {
        "jira": {"url": "", "email_domain": "welocalize.com"},
        "repository": {"path": "", "remote_url": "", "default_branch": "main"},
        "paths": {
            "test_root": "tests",
            "scriptdetails_dir": "Scriptdetails",
            "pantheon_project_file": "pantheonProject.json",
            "selected_folders_file": "selected_folders.txt",
            "finalize_test_folders_dir": "FinalizeTestFolders",
        },
        "pantheon": {"project_file": "pantheonProject.json"},
        "github_workflow": {"workflow_url": "", "workflow_id": "run-regression.yml", "ref": "main", "repo": ""},
    }
