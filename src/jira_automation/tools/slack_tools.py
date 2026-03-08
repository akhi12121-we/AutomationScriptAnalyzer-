"""Slack notification tool."""

from typing import Any

import requests
from crewai.tools import BaseTool

from jira_automation.config_loader import load_config


class SlackNotifyTool(BaseTool):
    """Send a notification to a Slack channel via webhook."""

    name: str = "slack_notify"
    description: str = (
        "Send a message to the configured Slack channel. "
        "Input: message text (required), optional title and ticket_number for formatting."
    )

    def _run(self, message: str, title: str = "Jira Automation", ticket_number: str = "") -> str:
        cfg = load_config()
        webhook = cfg.get("slack", {}).get("webhook_url", "").strip()
        if not webhook:
            return "Slack webhook_url not configured. Set in config or SLACK_WEBHOOK_URL env."
        mention = cfg.get("slack", {}).get("mention_user_ids", [])
        mention_text = " ".join(f"<@{uid}>" for uid in mention) if mention else ""

        payload: dict[str, Any] = {
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": title, "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn", "text": message}},
            ]
        }
        if ticket_number:
            payload["blocks"].insert(
                1,
                {"type": "section", "text": {"type": "mrkdwn", "text": f"*Ticket:* `{ticket_number}`"}},
            )
        if mention_text:
            payload["blocks"].append(
                {"type": "section", "text": {"type": "mrkdwn", "text": f"Team: {mention_text}"}}
            )

        try:
            r = requests.post(webhook, json=payload, timeout=10)
            if r.status_code == 200:
                return "Slack notification sent successfully."
            return f"Slack returned status {r.status_code}: {r.text}"
        except Exception as e:
            return f"Slack request failed: {e}"
