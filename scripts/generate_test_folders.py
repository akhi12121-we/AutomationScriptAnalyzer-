#!/usr/bin/env python3
"""
Generate a JSON listing of test folders and their hierarchy (parent-child + test files)
for read-only display in the UI. Outputs to Scriptdetails/testFolderHierarchy.json.

Uses config/config.yaml when --repo or --output are omitted (same as generate_pantheon_project).
Path format matches pantheon: portalName/moduleName (no 'tests' prefix).

Usage:
  python generate_test_folders.py
  python generate_test_folders.py --repo /path/to/repo [--output Scriptdetails/testFolderHierarchy.json]
"""

import argparse
import json
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _SCRIPT_DIR.parent

TEST_FILE_SUFFIXES = (
    ".spec.ts", ".spec.js", ".spec.tsx", ".spec.jsx",
    ".test.ts", ".test.js", ".test.tsx", ".test.jsx",
    ".cy.ts", ".cy.js", ".e2e.ts", ".e2e.js",
    ".steps.ts", ".steps.js",
)


def _is_test_file(name: str) -> bool:
    n = name.lower()
    return (
        n.endswith(TEST_FILE_SUFFIXES)
        or ("test." in n and (n.endswith(".ts") or n.endswith(".js") or n.endswith(".tsx") or n.endswith(".jsx")))
    )


def collect_folder_paths(root_dir: Path, test_root_name: str) -> list[str]:
    """Collect folder paths under root_dir, relative path without test root prefix."""
    out: list[str] = []
    try:
        for p in sorted(root_dir.rglob("*")):
            if not p.is_dir():
                continue
            try:
                rel = p.relative_to(root_dir)
            except ValueError:
                continue
            parts = list(rel.parts)
            if not parts:
                continue
            path_str = "/".join(parts)
            out.append(path_str)
    except Exception:
        pass
    return sorted(set(out))


def build_folder_hierarchy(root_dir: Path, paths: list[str]) -> dict:
    """For each path, list direct children: subdir names and test file names."""
    hierarchy: dict = {}
    for path_str in paths:
        physical = root_dir.joinpath(*path_str.split("/"))
        if not physical.is_dir():
            hierarchy[path_str] = {"dirs": [], "files": []}
            continue
        dirs = []
        files = []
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


def build_folder_tree(root_dir: Path, repo_root: Path) -> dict:
    """Build nested parent-child structure: { "dirname": { "child": {} } } (legacy)."""
    out: dict = {}
    for p in sorted(root_dir.rglob("*")):
        if not p.is_dir():
            continue
        try:
            rel = p.relative_to(repo_root)
        except ValueError:
            continue
        parts = rel.parts
        if not parts:
            continue
        level = out
        for part in parts:
            if part not in level:
                level[part] = {}
            level = level[part]
    return out


def _load_repo_from_config() -> tuple[Path | None, Path | None, str | None]:
    """Returns (repo_root, test_root, error_message)."""
    try:
        if str(_PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(_PROJECT_ROOT))
        if str(_PROJECT_ROOT / "src") not in sys.path:
            sys.path.insert(0, str(_PROJECT_ROOT / "src"))
        from jira_automation.config_loader import load_config, get_repo_root
        cfg = load_config()
        path_str = (cfg or {}).get("repository", {}).get("path", "").strip()
        if not path_str:
            return None, None, "repository.path is not set in config/config.yaml."
        repo = get_repo_root()
        if repo is None or not repo.exists():
            return None, None, "Could not resolve repository path from config."
        test_root_name = (cfg or {}).get("paths", {}).get("test_root", "tests")
        test_root = repo / test_root_name
        if not test_root.exists():
            return repo, None, f"Test root not found: {test_root}"
        return repo, test_root, None
    except Exception as e:
        return None, None, str(e)


def _load_output_from_config() -> Path:
    """Default output: Scriptdetails/testFolderHierarchy.json."""
    try:
        sys.path.insert(0, str(_PROJECT_ROOT))
        sys.path.insert(0, str(_PROJECT_ROOT / "src"))
        from jira_automation.config_loader import load_config, get_project_root
        cfg = load_config()
        scriptdetails = (cfg or {}).get("paths", {}).get("scriptdetails_dir", "Scriptdetails")
        return get_project_root() / scriptdetails / "testFolderHierarchy.json"
    except Exception:
        return _PROJECT_ROOT / "Scriptdetails" / "testFolderHierarchy.json"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate test folder hierarchy (paths + dirs/files per path) for UI"
    )
    parser.add_argument("--repo", type=Path, default=None, help="Repository root or path to tests folder")
    parser.add_argument("--test-root", default="tests", help="Test root directory name under repo")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Output JSON path")
    args = parser.parse_args()

    if args.repo is not None:
        repo = Path(args.repo).expanduser().resolve()
        test_root = repo / args.test_root if repo.name != args.test_root else repo
        repo_root = test_root.parent if repo.name != args.test_root else repo
        if not test_root.exists():
            print(json.dumps({"error": f"Test root not found: {test_root}"}), file=sys.stderr)
            return 1
    else:
        repo_root, test_root, err = _load_repo_from_config()
        if err:
            print(json.dumps({"error": err}), file=sys.stderr)
            return 1
        if test_root is None:
            return 1
        print(f"Using repository from config: {test_root}", file=sys.stderr)

    paths = collect_folder_paths(test_root, args.test_root)
    hierarchy = build_folder_hierarchy(test_root, paths)
    tree = build_folder_tree(test_root, repo_root)

    data = {
        "project": "pantheon",
        "testRoot": args.test_root,
        "paths": paths,
        "pathCount": len(paths),
        "hierarchy": hierarchy,
        "folders": tree,
    }

    out_path = args.output
    if out_path is None:
        out_path = _load_output_from_config()
    out_path = Path(out_path).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Wrote {len(paths)} paths and hierarchy to {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
