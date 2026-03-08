"""Test folder discovery and matching against module keywords."""

import json
import subprocess
import sys
from pathlib import Path

from crewai.tools import BaseTool

from jira_automation.config_loader import load_config


def _repo_path() -> Path:
    cfg = load_config()
    return Path(cfg.get("repository", {}).get("path", "")).expanduser().resolve()


def _scripts_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent.parent / "scripts"


class TestFolderDiscoveryTool(BaseTool):
    """
    Run the test folder discovery script against the configured repo.
    Returns a JSON string of available test folders in parent-child format.
    """

    name: str = "test_folder_discovery"
    description: str = (
        "Run the script that generates a JSON listing of available test folders/modules "
        "in the repository (parent-child structure). Requires repo path to be configured."
    )

    def _run(self) -> str:
        repo = _repo_path()
        if not repo.exists():
            return json.dumps({"error": f"Repository path does not exist: {repo}"})
        script = _scripts_dir() / "generate_test_folders.py"
        if not script.exists():
            # Fallback: build a simple tree from repo/test_root
            cfg = load_config()
            test_root = cfg.get("paths", {}).get("test_root", "tests")
            root_dir = repo / test_root
            if not root_dir.exists():
                return json.dumps({"error": f"Test root not found: {root_dir}", "folders": {}})
            tree = _build_folder_tree(root_dir, repo)
            return json.dumps(tree, indent=2)
        try:
            result = subprocess.run(
                [sys.executable, str(script), "--repo", str(repo)],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=str(repo),
            )
            if result.returncode != 0:
                return json.dumps({"error": result.stderr or result.stdout, "folders": {}})
            return result.stdout.strip() or "{}"
        except Exception as e:
            return json.dumps({"error": str(e), "folders": {}})


def _build_folder_tree(root_dir: Path, repo_root: Path) -> dict:
    """Build parent-child dict of folder paths relative to repo root."""
    out: dict = {}
    for p in sorted(root_dir.rglob("*")):
        if not p.is_dir():
            continue
        rel = p.relative_to(repo_root)
        parts = rel.parts
        if not parts:
            continue
        level = out
        for part in parts:
            if part not in level:
                level[part] = {}
            level = level[part]
    root_name = root_dir.name if root_dir.exists() else "tests"
    return {"folders": out, "root": root_name}


class MatchTestPathsTool(BaseTool):
    """
    Cross-reference module/component keywords with the test folder JSON
    and return matching test file/folder paths as JSON.
    """

    name: str = "match_test_paths"
    description: str = (
        "Given a JSON string of available test folders (from test_folder_discovery) "
        "and a list of module/component keywords (from ticket parser), "
        "return a JSON object with matching test file paths. "
        "Input: keywords (comma-separated or JSON array) and folders_json (raw JSON string)."
    )

    def _run(self, keywords: str, folders_json: str) -> str:
        try:
            if keywords.strip().startswith("["):
                kw_list = json.loads(keywords)
            else:
                kw_list = [k.strip() for k in keywords.split(",") if k.strip()]
        except json.JSONDecodeError:
            kw_list = [k.strip() for k in keywords.split(",") if k.strip()]

        try:
            data = json.loads(folders_json)
            if "error" in data and not data.get("folders"):
                return json.dumps({"error": data.get("error", "Unknown error"), "test_file_paths": []})
            folders = data.get("folders", data) if isinstance(data, dict) else data
            root = data.get("root", "") if isinstance(data, dict) else ""
        except json.JSONDecodeError:
            return json.dumps({"error": "Invalid folders_json", "test_file_paths": []})

        matches = _match_keywords_to_paths(kw_list, folders, prefix=root)
        return json.dumps({"test_file_paths": matches, "keywords_used": kw_list})


def _match_keywords_to_paths(
    keywords: list[str], tree: dict, prefix: str = ""
) -> list[str]:
    """Recursively find paths in tree whose key (path part) matches any keyword."""
    out = []
    for key, value in tree.items():
        path = f"{prefix}/{key}" if prefix else key
        key_lower = key.lower()
        if any(kw.lower() in key_lower for kw in keywords if kw):
            out.append(path)
        if isinstance(value, dict) and value:
            out.extend(_match_keywords_to_paths(keywords, value, path))
    return sorted(set(out))
