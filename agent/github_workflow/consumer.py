"""
GitHub Actions workflow integration: trigger an existing workflow on button click.

Does not define or store the workflow in this repo. When the user clicks the button,
we pass the URL and the FinalizeTestFolders text file content to the workflow
configured in config (workflow_url or workflow_id + repo). That workflow must exist
in the target repo and accept:

  - test_folders: folder paths, one per line or comma-separated
  - base_url_override: optional URL to use for the run

We read folder paths from FinalizeTestFolders (e.g. selected_folders.txt) and
trigger the workflow via `gh workflow run` so the run appears in GitHub Actions.
"""

import base64
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path


def _find_workflow_with_dispatch(repo: str, ref: str, github_token: str) -> dict:
    """
    Find one workflow file in .github/workflows that has workflow_dispatch.
    Returns {"workflow_id": "filename.yml"} or {"error": "..."}.
    Used to avoid HTTP 422 when the config workflow file does not support manual trigger.
    """
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {github_token}",
    }
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/contents/.github/workflows?ref={ref}",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, list):
            return {"error": "Unexpected response listing workflows"}
        candidates = []
        for item in data:
            name = item.get("name") or ""
            if not (name.endswith(".yml") or name.endswith(".yaml")):
                continue
            content_b64 = item.get("content")
            if content_b64:
                raw = base64.b64decode(content_b64).decode("utf-8")
            else:
                req2 = urllib.request.Request(
                    f"https://api.github.com/repos/{repo}/contents/.github/workflows/{name}?ref={ref}",
                    headers=headers,
                )
                with urllib.request.urlopen(req2, timeout=15) as r2:
                    raw = base64.b64decode(json.loads(r2.read().decode("utf-8")).get("content", "")).decode("utf-8")
            if "workflow_dispatch" in raw:
                # Prefer workflow that accepts our inputs (test_folders, base_url_override)
                preferred = "test_folders" in raw and "base_url_override" in raw
                candidates.append((preferred, name))
        if not candidates:
            return {"error": "No workflow with 'workflow_dispatch' found. Add one in .github/workflows with 'on: workflow_dispatch:'."}
        candidates.sort(key=lambda x: (not x[0], x[1]))
        return {"workflow_id": candidates[0][1]}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8") if e.fp else ""
        return {"error": f"GitHub API ({e.code}): {body or str(e)}"}
    except Exception as e:
        return {"error": str(e)}


def _parse_workflow_url(url: str) -> tuple[str | None, str | None]:
    """
    Parse GitHub Actions workflow URL into (repo, workflow_id).
    Example: https://github.com/owner/repo/actions/workflows/run-regression.yml
    -> ("owner/repo", "run-regression.yml")
    """
    url = (url or "").strip()
    if not url:
        return None, None
    m = re.match(
        r"https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/actions/workflows/([^/?#]+)",
        url,
        re.IGNORECASE,
    )
    if m:
        owner, repo_name, workflow_file = m.groups()
        return f"{owner}/{repo_name}", workflow_file
    return None, None


def _load_workflow_config() -> dict:
    """Load github_workflow and paths from config."""
    try:
        from jira_automation.config_loader import load_config, get_project_root
        cfg = load_config()
        root = get_project_root()
    except Exception:
        cfg = {}
        root = Path(__file__).resolve().parent.parent.parent
    paths = cfg.get("paths", {})
    gw = cfg.get("github_workflow", {})
    workflow_id = gw.get("workflow_id", "run-regression.yml")
    repo = (gw.get("repo") or "").strip() or None
    workflow_url = (gw.get("workflow_url") or "").strip()
    if workflow_url:
        parsed_repo, parsed_id = _parse_workflow_url(workflow_url)
        if parsed_repo and parsed_id:
            repo = parsed_repo
            workflow_id = parsed_id
    return {
        "workflow_id": workflow_id,
        "ref": gw.get("ref", "main"),
        "repo": repo,
        "finalize_test_folders_dir": paths.get("finalize_test_folders_dir", "FinalizeTestFolders"),
        "selected_folders_file": paths.get("selected_folders_file", "selected_folders.txt"),
        "project_root": root,
    }


def _path_to_finalize_file(
    config: dict,
    text_file_path: str | Path | None,
) -> Path:
    """Resolve path to the FinalizeTestFolders text file."""
    root = config["project_root"]
    finalize_dir = root / config["finalize_test_folders_dir"]
    if text_file_path is None:
        return finalize_dir / config["selected_folders_file"]
    p = Path(text_file_path)
    if p.is_absolute():
        return p
    return finalize_dir / p


def read_folder_paths_file(file_path: Path | str) -> list[str]:
    """Read folder paths from a text file (one path per line)."""
    path = Path(file_path).resolve()
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_workflow_on_click(
    url: str,
    text_data: str | None = None,
    text_file_path: str | Path | None = None,
    github_token: str | None = None,
) -> dict:
    """
    Run the existing GitHub Actions workflow (configured in config.yaml) with the given
    URL and folder data. Call this from a UI button (e.g. "Trigger workflow").

    Reads folder list from FinalizeTestFolders text file (or uses text_data if provided),
    and triggers the workflow with base_url_override and test_folders inputs.

    Args:
        url: Target URL to pass to the workflow (e.g. environment or app URL).
        text_data: Optional. If set, used as the folder list content; otherwise read from file.
        text_file_path: Optional. When text_data is None, the file to read (under FinalizeTestFolders or absolute).
        github_token: Optional. GitHub token for gh CLI.

    Returns:
        dict with success (bool), message (str) on success, error (str) on failure.

    Config (config/config.yaml):
        github_workflow:
          workflow_url: "https://github.com/owner/repo/actions/workflows/<file>.yml"  # optional
          workflow_id: "run-regression.yml"
          ref: "main"
          repo: "owner/repo"
    """
    url = (url or "").strip()
    if not url:
        return {"success": False, "error": "URL is required"}

    config = _load_workflow_config()
    ref = config["ref"]
    repo = config["repo"]
    if not repo:
        return {"success": False, "error": "GitHub workflow repo not configured. Set github_workflow.repo in config."}

    # When token is present, we must find a workflow with workflow_dispatch (avoids 422)
    workflow_id = config["workflow_id"]
    token_str = (github_token or "").strip()
    if token_str:
        found = _find_workflow_with_dispatch(repo, ref, token_str)
        if "error" in found:
            return {"success": False, "error": found["error"]}
        workflow_id = found["workflow_id"]

    if text_data is not None:
        folder_content = text_data.strip()
    else:
        path = _path_to_finalize_file(config, text_file_path)
        if not path.exists():
            return {
                "success": False,
                "error": f"FinalizeTestFolders text file not found: {path}. "
                "Create the file or run 'Dump selected folders to text file' first.",
            }
        folder_content = path.read_text(encoding="utf-8").strip()

    if not folder_content:
        return {"success": False, "error": "No folder paths to send (file is empty or text_data is empty)."}

    env = os.environ.copy()
    if github_token and str(github_token).strip():
        token = str(github_token).strip()
        env["GH_TOKEN"] = token
        env["GITHUB_TOKEN"] = token

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(folder_content)
            tmp_path = f.name

        cmd = [
            "gh", "workflow", "run", workflow_id,
            "-f", f"base_url_override={url}",
            "-F", f"test_folders=@{tmp_path}",
            "-r", ref,
        ]
        if repo:
            cmd.extend(["--repo", repo])

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        if result.returncode == 0:
            return {
                "success": True,
                "message": "Workflow triggered successfully. Check GitHub Actions for the run.",
            }
        return {
            "success": False,
            "error": result.stderr or result.stdout or f"gh exit code {result.returncode}",
        }
    except FileNotFoundError:
        return {
            "success": False,
            "error": "gh CLI not found. Install GitHub CLI and run 'gh auth login'.",
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "gh workflow run timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


if __name__ == "__main__":
    result = run_workflow_on_click("https://example.com")
    print("Sample (url only):", result)
