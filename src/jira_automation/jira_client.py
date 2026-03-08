"""Fetch Jira ticket by key via REST API v3. Used to get description for the analyser."""

from __future__ import annotations

import base64
import re
from typing import Any

import requests

# Jira issue key: PROJECT-NUMBER (e.g. PLTFRM-1175, PROJ-123)
_ISSUE_KEY_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9]*-\d+", re.IGNORECASE)


def parse_jira_ticket_input(value: str) -> str | None:
    """
    Extract Jira issue key from a browse URL or return the value if it's already a key.

    Examples:
        https://welocalizedev.atlassian.net/browse/PLTFRM-1175 -> PLTFRM-1175
        PLTFRM-1175 -> PLTFRM-1175
    Returns None if no key found.
    """
    raw = (value or "").strip()
    if not raw:
        return None
    # URL: .../browse/KEY-123 or .../browse/KEY-123?
    if "/browse/" in raw:
        match = re.search(r"/browse/([A-Za-z][A-Za-z0-9]*-\d+)", raw, re.IGNORECASE)
        if match:
            return match.group(1).upper()
    # Already looks like a key (PROJECT-NUMBER)
    if _ISSUE_KEY_PATTERN.fullmatch(raw):
        return raw.upper()
    # Allow partial paste: "PLTFRM-1175" with possible spaces
    match = _ISSUE_KEY_PATTERN.search(raw)
    if match:
        return match.group(0).upper()
    return None


def extract_jira_base_url_from_browse_url(value: str) -> str:
    """
    Extract Jira base URL from a full browse URL (e.g. for use when config jira.url is missing).

    Example: https://welocalizedev.atlassian.net/browse/PLTFRM-1175 -> https://welocalizedev.atlassian.net
    Returns empty string if not a browse URL.
    """
    raw = (value or "").strip()
    if "/browse/" in raw:
        match = re.match(r"(https?://[^/]+)", raw, re.IGNORECASE)
        if match:
            return match.group(1).rstrip("/")
    return ""


def _adf_to_plain_text(node: dict[str, Any]) -> str:
    """Convert Atlassian Document Format (ADF) node to plain text."""
    if not isinstance(node, dict):
        return str(node) if node is not None else ""
    node_type = node.get("type", "")
    text = node.get("text", "")
    content = node.get("content") or []
    parts = [text] if text else []
    for child in content:
        parts.append(_adf_to_plain_text(child))
    if node_type == "paragraph" and parts:
        return " ".join(parts) + "\n"
    if node_type in ("bulletList", "orderedList"):
        return "\n".join(parts)
    if node_type == "listItem":
        return "• " + " ".join(parts).strip() + "\n"
    return " ".join(parts)


def _description_to_plain_text(description: Any) -> str:
    """Return plain text from Jira description (string or ADF object)."""
    if description is None:
        return ""
    if isinstance(description, str):
        # Strip HTML if present
        return re.sub(r"<[^>]+>", "", description).strip()
    if isinstance(description, dict) and description.get("type") == "doc":
        return _adf_to_plain_text(description).strip()
    return str(description).strip()


def fetch_jira_issue(
    issue_key: str,
    *,
    base_url: str,
    email: str,
    api_token: str,
) -> dict[str, str]:
    """
    Fetch a Jira issue by key using REST API v3 (Basic auth: email + API token).

    Returns dict with keys: key, summary, description, raw (full text for agent).
    Raises requests.HTTPError on API errors.
    """
    key = (issue_key or "").strip().upper()
    if not key:
        raise ValueError("Jira issue key is required")

    base_url = (base_url or "").rstrip("/")
    if not base_url:
        raise ValueError("Jira base URL is required")

    url = f"{base_url}/rest/api/3/issue/{key}"
    auth_str = f"{email}:{api_token}"
    b64 = base64.b64encode(auth_str.encode()).decode()
    headers = {
        "Accept": "application/json",
        "Authorization": f"Basic {b64}",
    }

    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    fields = data.get("fields") or {}
    summary = (fields.get("summary") or "").strip()
    description_raw = fields.get("description")
    description = _description_to_plain_text(description_raw)

    # Full text to pass to the analyser
    parts = [f"Ticket: {data.get('key', key)}", f"Summary: {summary}"]
    if description:
        parts.append(f"Description:\n{description}")
    raw = "\n\n".join(parts)

    return {
        "key": data.get("key", key),
        "summary": summary,
        "description": description,
        "raw": raw,
    }
