"""Load pantheonProject.json and match Jira ticket keywords to folder paths (folder-level only)."""

import json
from pathlib import Path


def load_pantheon_project(path: Path | str | None = None) -> dict:
    """Load pantheonProject.json from path or repo config default. Returns {paths: [...], ...}."""
    path = Path(path) if path else _default_pantheon_path()
    if not path.exists():
        return {"paths": [], "pathCount": 0, "project": "pantheon"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"paths": [], "pathCount": 0}
    except (json.JSONDecodeError, OSError):
        return {"paths": [], "pathCount": 0}


def _default_pantheon_path() -> Path:
    """Load pantheonProject.json from Scriptdetails/ (project root). One-time generate writes there."""
    from jira_automation.config_loader import get_scriptdetails_pantheon_path
    return get_scriptdetails_pantheon_path()


def match_keywords_to_folders(keywords: list[str], pantheon_data: dict | None = None) -> list[str]:
    """
    Match module/component keywords to pantheon folder paths.
    Returns only folder paths (no individual test scripts); paths are like work-portal/profile/Client.
    """
    if pantheon_data is None:
        pantheon_data = load_pantheon_project()
    paths = pantheon_data.get("paths") or []
    if not keywords:
        return paths
    out = []
    kw_lower = [k.lower().strip() for k in keywords if k and k.strip()]
    for p in paths:
        p_lower = p.lower()
        if any(kw in p_lower for kw in kw_lower):
            out.append(p)
    return sorted(set(out))


def get_available_portals(pantheon_data: dict | None = None) -> list[str]:
    """Return top-level folder names (portals) from pantheon paths, e.g. work-portal, legal, client."""
    if pantheon_data is None:
        pantheon_data = load_pantheon_project()
    paths = pantheon_data.get("paths") or []
    portals = set()
    for p in paths:
        parts = p.split("/")
        if parts:
            portals.add(parts[0])
    return sorted(portals)


def get_folders_under_portal(portal: str, pantheon_data: dict | None = None) -> list[str]:
    """Return all folder paths that belong to the given portal (e.g. work-portal)."""
    if pantheon_data is None:
        pantheon_data = load_pantheon_project()
    paths = pantheon_data.get("paths") or []
    prefix = portal.strip().rstrip("/")
    if not prefix:
        return list(paths)
    out = [p for p in paths if p == prefix or p.startswith(prefix + "/")]
    return sorted(set(out))


def get_folder_hierarchy(pantheon_data: dict | None = None) -> dict:
    """
    Return hierarchy dict: path -> { "dirs": [...], "files": [...] } for read-only tree view.
    Loads from pantheonProject.json first; if no hierarchy, tries Scriptdetails/testFolderHierarchy.json.
    """
    if pantheon_data is None:
        pantheon_data = load_pantheon_project()
    hierarchy = pantheon_data.get("hierarchy")
    if hierarchy:
        return hierarchy
    # Fallback: load testFolderHierarchy.json from Scriptdetails
    try:
        from jira_automation.config_loader import get_project_root, load_config
        cfg = load_config()
        scriptdetails_dir = (cfg or {}).get("paths", {}).get("scriptdetails_dir", "Scriptdetails")
        fallback_path = get_project_root() / scriptdetails_dir / "testFolderHierarchy.json"
        if fallback_path.exists():
            data = json.loads(fallback_path.read_text(encoding="utf-8"))
            return data.get("hierarchy") or {}
    except Exception:
        pass
    return {}


def get_folder_children(folder_path: str, pantheon_data: dict | None = None) -> dict:
    """
    Return { "dirs": [...], "files": [] } for the given folder path (e.g. work-portal/profile).
    For read-only display of test case hierarchy. Returns empty dirs/files if path not found.
    """
    hierarchy = get_folder_hierarchy(pantheon_data)
    return hierarchy.get(folder_path, {"dirs": [], "files": []})
