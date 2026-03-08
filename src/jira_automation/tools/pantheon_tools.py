"""Tools for matching Jira ticket keywords to pantheonProject.json folder paths."""

import json
from pathlib import Path

from crewai.tools import BaseTool

from jira_automation.pantheon import (
    load_pantheon_project,
    match_keywords_to_folders,
    get_available_portals,
    get_folders_under_portal,
)


class PantheonMatchFoldersTool(BaseTool):
    """
    Match module/component keywords to folder paths from pantheonProject.json.
    Returns only folder paths (e.g. work-portal/profile/Client), not individual test scripts.
    """

    name: str = "pantheon_match_folders"
    description: str = (
        "Given a list of module/component keywords (e.g. relay, work-portal, legal), "
        "return matching folder paths from pantheonProject.json. "
        "Input: keywords as JSON array string or comma-separated. "
        "Optional: pantheon_file path to pantheonProject.json."
    )

    def _run(self, keywords: str, pantheon_file: str = "") -> str:
        try:
            if keywords.strip().startswith("["):
                kw_list = json.loads(keywords)
            else:
                kw_list = [k.strip() for k in keywords.split(",") if k.strip()]
        except json.JSONDecodeError:
            kw_list = [k.strip() for k in keywords.split(",") if k.strip()]
        path = Path(pantheon_file).resolve() if pantheon_file else None
        data = load_pantheon_project(path)
        folders = match_keywords_to_folders(kw_list, data)
        portals = get_available_portals(data)
        return json.dumps({
            "matching_folders": folders,
            "available_portals": portals,
            "keywords_used": kw_list,
        })


class PantheonListPortalsTool(BaseTool):
    """List available portals (top-level folders) from pantheonProject.json."""

    name: str = "pantheon_list_portals"
    description: str = (
        "List all available portals (top-level folder names) from pantheonProject.json. "
        "Use when user needs to choose a portal. Optional: pantheon_file path."
    )

    def _run(self, pantheon_file: str = "") -> str:
        path = Path(pantheon_file).resolve() if pantheon_file else None
        data = load_pantheon_project(path)
        portals = get_available_portals(data)
        return json.dumps({"available_portals": portals})


class PantheonFoldersUnderPortalTool(BaseTool):
    """List all folder paths under a given portal (e.g. work-portal)."""

    name: str = "pantheon_folders_under_portal"
    description: str = (
        "Return all folder paths under a specific portal. "
        "Input: portal name (e.g. work-portal, legal). Optional: pantheon_file path."
    )

    def _run(self, portal: str, pantheon_file: str = "") -> str:
        path = Path(pantheon_file).resolve() if pantheon_file else None
        data = load_pantheon_project(path)
        folders = get_folders_under_portal(portal.strip(), data)
        return json.dumps({"portal": portal, "folders": folders})
