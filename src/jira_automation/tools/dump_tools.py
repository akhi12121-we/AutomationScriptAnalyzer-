"""Write identified folders to a dump file (JSON or txt) in the repo."""

import json
from pathlib import Path

from crewai.tools import BaseTool

from jira_automation.config_loader import load_config


def _repo_path() -> Path:
    cfg = load_config()
    return Path(cfg.get("repository", {}).get("path", "")).expanduser().resolve()


class WriteFolderDumpTool(BaseTool):
    """Write the list of identified test folders to a file in the repository."""

    name: str = "write_folder_dump"
    description: str = (
        "Write identified test folder paths to a JSON or text file in the repo. "
        "Input: test_file_paths (JSON array string or comma-separated paths), "
        "format one of 'json' or 'txt'."
    )

    def _run(self, test_file_paths: str, format: str = "json") -> str:
        repo = _repo_path()
        if not repo.exists():
            return f"Error: Repository path does not exist: {repo}"
        cfg = load_config()
        dump_name = cfg.get("paths", {}).get("folder_dump_file", "identified_folders.json")
        if format == "txt":
            dump_name = "folder.txt" if dump_name.endswith(".json") else dump_name
        out_path = repo / dump_name
        try:
            if test_file_paths.strip().startswith("["):
                paths = json.loads(test_file_paths)
            else:
                paths = [p.strip() for p in test_file_paths.split(",") if p.strip()]
        except json.JSONDecodeError:
            paths = [p.strip() for p in test_file_paths.split(",") if p.strip()]
        try:
            if format == "txt":
                out_path.write_text("\n".join(paths), encoding="utf-8")
            else:
                payload = {"identified_folders": paths}
                out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return f"Dump written to {out_path} with {len(paths)} paths."
        except Exception as e:
            return f"Write failed: {e}"
