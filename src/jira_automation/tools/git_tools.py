"""Git operations: pull, create branch, commit, push, create PR."""

import subprocess
from pathlib import Path

from crewai.tools import BaseTool
from git.repo import Repo

from jira_automation.config_loader import load_config


def _repo_path() -> Path:
    cfg = load_config()
    path = cfg.get("repository", {}).get("path", "")
    return Path(path).expanduser().resolve()


class GitPullTool(BaseTool):
    """Pull latest changes from the configured repository."""

    name: str = "git_pull"
    description: str = (
        "Pull the latest code from the remote for the configured repository. "
        "Use after confirming repo path is set. Returns status message."
    )

    def _run(self) -> str:
        path = _repo_path()
        if not path.exists():
            return f"Error: Repository path does not exist: {path}"
        try:
            repo = Repo(path)
            origin = repo.remotes.origin
            origin.pull()
            return f"Successfully pulled latest from {path}. Current branch: {repo.active_branch.name}."
        except Exception as e:
            return f"Git pull failed: {e}"


class GitCreateBranchTool(BaseTool):
    """Create a new feature branch in the repository."""

    name: str = "git_create_branch"
    description: str = (
        "Create a new feature branch from default branch. "
        "Input should be the branch name (e.g. feature/PROJ-123-add-login-tests). "
        "Keeps separate from framework branches."
    )

    def _run(self, branch_name: str) -> str:
        path = _repo_path()
        if not path.exists():
            return f"Error: Repository path does not exist: {path}"
        cfg = load_config()
        default_branch = cfg.get("repository", {}).get("default_branch", "main")
        try:
            repo = Repo(path)
            repo.git.checkout(default_branch)
            repo.git.pull()
            if branch_name in [b.name for b in repo.branches]:
                repo.git.checkout(branch_name)
                return f"Branch already exists, checked out: {branch_name}"
            repo.git.checkout("-b", branch_name)
            return f"Created and checked out branch: {branch_name}"
        except Exception as e:
            return f"Create branch failed: {e}"


class GitCommitAndPushTool(BaseTool):
    """Commit changes and push to remote."""

    name: str = "git_commit_and_push"
    description: str = (
        "Stage all changes, commit with the given message, and push to remote. "
        "Input: commit message string."
    )

    def _run(self, commit_message: str) -> str:
        path = _repo_path()
        if not path.exists():
            return f"Error: Repository path does not exist: {path}"
        try:
            repo = Repo(path)
            repo.git.add(".")
            if not repo.is_dirty() and not repo.untracked_files:
                return "No changes to commit."
            repo.index.commit(commit_message)
            origin = repo.remotes.origin
            origin.push(repo.head.ref)
            return f"Committed and pushed: {commit_message}"
        except Exception as e:
            return f"Commit/push failed: {e}"


class GitCreatePRTool(BaseTool):
    """Create a pull request (GitHub/GitLab via CLI or API)."""

    name: str = "git_create_pr"
    description: str = (
        "Create a pull request from current branch. "
        "Input: title (optional) and body (optional). "
        "Returns PR URL if successful. Uses GitHub CLI (gh) if available."
    )

    def _run(self, title: str = "", body: str = "") -> str:
        path = _repo_path()
        if not path.exists():
            return f"Error: Repository path does not exist: {path}"
        try:
            repo = Repo(path)
            branch = repo.active_branch.name
            # Prefer GitHub CLI
            result = subprocess.run(
                ["gh", "pr", "create", "--title", title or f"Branch: {branch}", "--body", body or ""],
                cwd=str(path),
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0:
                out = result.stdout.strip() or result.stderr.strip()
                return f"PR created: {out}"
            return f"gh pr create failed: {result.stderr or result.stdout}"
        except FileNotFoundError:
            return (
                "GitHub CLI (gh) not found. Install 'gh' and run 'gh auth login', "
                "or implement API-based PR creation."
            )
        except Exception as e:
            return f"Create PR failed: {e}"
