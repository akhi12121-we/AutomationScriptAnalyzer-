#!/usr/bin/env python3
"""
Generate pantheonProject.json from a repository's test folder structure.
Ignores the top-level 'tests' parent folder; paths are like work-portal/profile/Client,
not tests/work-portal/profile/Client.

Uses config/config.yaml when --repo or --output are omitted:
  repository.path  -> source repo (or repo/tests)
  Scriptdetails/   -> output file (when -o not given)

Usage:
  # Use config only (repo and output from config/config.yaml)
  python generate_pantheon_project.py

  # Override repo and/or output
  python generate_pantheon_project.py --repo /path/to/repo [--output Scriptdetails/pantheonProject.json]
"""

import argparse
import json
import sys
from pathlib import Path

# Project root so we can load config when --repo/--output omitted
_SCRIPT_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _SCRIPT_DIR.parent


# Common test file patterns for hierarchy (read-only view)
TEST_FILE_SUFFIXES = (
    ".spec.ts", ".spec.js", ".spec.tsx", ".spec.jsx",
    ".test.ts", ".test.js", ".test.tsx", ".test.jsx",
    ".cy.ts", ".cy.js", ".e2e.ts", ".e2e.js",
    ".steps.ts", ".steps.js",
)


def _is_test_file(name: str) -> bool:
    """True if filename looks like a test file."""
    n = name.lower()
    return (
        n.endswith(TEST_FILE_SUFFIXES)
        or "test." in n and (n.endswith(".ts") or n.endswith(".js") or n.endswith(".tsx") or n.endswith(".jsx"))
    )


def collect_folder_paths(root_dir: Path, repo_root: Path, strip_test_root: bool = True) -> list[str]:
    """
    Collect all folder paths under root_dir, relative to repo_root.
    If strip_test_root, the first segment (e.g. 'tests') is omitted so paths
    look like work-portal/profile/C... instead of tests/work-portal/profile/C...
    """
    out: list[str] = []
    try:
        test_root_name = root_dir.name
        for p in sorted(root_dir.rglob("*")):
            if not p.is_dir():
                continue
            try:
                rel = p.relative_to(repo_root)
            except ValueError:
                continue
            parts = list(rel.parts)
            if not parts:
                continue
            if strip_test_root and parts and parts[0] == test_root_name:
                parts = parts[1:]
            if not parts:
                continue
            path_str = "/".join(parts)
            out.append(path_str)
    except Exception:
        pass
    return sorted(set(out))


def build_folder_hierarchy(root_dir: Path, paths: list[str], path_sep: str = "/") -> dict:
    """
    For each folder path, list direct children: subdir names and test file names.
    Returns dict: path_str -> { "dirs": [...], "files": [...] } for read-only tree view.
    """
    hierarchy: dict = {}
    for path_str in paths:
        physical = root_dir.joinpath(*path_str.split(path_sep))
        if not physical.is_dir():
            hierarchy[path_str] = {"dirs": [], "files": []}
            continue
        dirs: list[str] = []
        files: list[str] = []
        try:
            for p in sorted(physical.iterdir()):
                name = p.name
                if p.is_dir():
                    dirs.append(name)
                elif p.is_file() and _is_test_file(name):
                    files.append(name)
        except OSError:
            pass
        hierarchy[path_str] = {"dirs": sorted(dirs), "files": sorted(files)}
    return hierarchy


def build_project_structure(root_dir: Path, repo_root: Path, strip_test_root: bool = True) -> dict:
    """
    Build a structure suitable for pantheonProject.json: list of paths
    (folders only, no test scripts) and hierarchy (dirs + test files per path) for read-only UI.
    """
    paths = collect_folder_paths(root_dir, repo_root, strip_test_root)
    hierarchy = build_folder_hierarchy(root_dir, paths)
    return {
        "project": "pantheon",
        "testRoot": root_dir.name if root_dir.exists() else "tests",
        "paths": paths,
        "pathCount": len(paths),
        "hierarchy": hierarchy,
    }


def _load_repo_from_config() -> tuple[Path | None, str | None]:
    """Load repository path from config. Returns (path, error_message)."""
    try:
        if str(_PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(_PROJECT_ROOT))
        if str(_PROJECT_ROOT / "src") not in sys.path:
            sys.path.insert(0, str(_PROJECT_ROOT / "src"))
        from jira_automation.config_loader import load_config, get_repo_root
        cfg = load_config()
        path_str = (cfg or {}).get("repository", {}).get("path", "").strip()
        if not path_str:
            return None, "repository.path is not set in config/config.yaml. Add your repo path there."
        repo = get_repo_root()
        if repo is None:
            return None, "Could not resolve repository path from config."
        return repo, None
    except Exception as e:
        return None, f"Could not load config: {e}"


def _load_output_from_config() -> Path | None:
    """Load default output path (Scriptdetails/pantheonProject.json) from config."""
    try:
        sys.path.insert(0, str(_PROJECT_ROOT))
        sys.path.insert(0, str(_PROJECT_ROOT / "src"))
        from jira_automation.config_loader import get_scriptdetails_pantheon_path
        return get_scriptdetails_pantheon_path()
    except Exception:
        return _PROJECT_ROOT / "Scriptdetails" / "pantheonProject.json"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate pantheonProject.json with folder paths (no tests parent in path)"
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Repository root or path to tests folder (default: from config repository.path)",
    )
    parser.add_argument(
        "--test-root",
        default="tests",
        help="Test root directory name under repo (this segment is stripped from paths)",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Output file path (default: Scriptdetails/pantheonProject.json from config)",
    )
    parser.add_argument(
        "--no-strip",
        action="store_true",
        help="Do not strip test-root from paths (paths will include e.g. tests/work-portal/...)",
    )
    args = parser.parse_args()

    if args.repo is not None:
        repo = Path(args.repo).expanduser().resolve()
    else:
        repo, err = _load_repo_from_config()
        if err:
            print(json.dumps({"error": err}), file=sys.stderr)
            return 1
        if repo is None or not repo.exists():
            msg = (
                "repository.path in config/config.yaml must be your actual repo path (directory must exist). "
                f"Current value points to: {repo}"
            )
            print(json.dumps({"error": msg}), file=sys.stderr)
            return 1
        print(f"Using repository from config: {repo}", file=sys.stderr)

    if not repo.is_dir():
        print(json.dumps({"error": f"Not a directory: {repo}"}), file=sys.stderr)
        return 1
    # If the given path is the test root (e.g. .../repo/tests), use it directly and repo root = parent
    if repo.name == args.test_root:
        repo_root = repo.parent
        test_root = repo
    else:
        repo_root = repo
        test_root = repo / args.test_root
    if not test_root.exists():
        data = {"project": "pantheon", "paths": [], "pathCount": 0, "message": f"Test root not found: {test_root}"}
        if args.output:
            args.output.write_text(json.dumps(data, indent=2), encoding="utf-8")
        else:
            print(json.dumps(data, indent=2))
        return 0
    data = build_project_structure(test_root, repo_root, strip_test_root=not args.no_strip)
    if args.output is not None:
        out_path = Path(args.output).expanduser().resolve()
    else:
        out_path = _load_output_from_config()
        if out_path is None:
            out_path = _PROJECT_ROOT / "Scriptdetails" / "pantheonProject.json"
        print(f"Output file (from config): {out_path}", file=sys.stderr)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Wrote {len(data['paths'])} paths to {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
