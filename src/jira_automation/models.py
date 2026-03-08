"""Pydantic models for agent input/output and JSON data exchange."""

from typing import Any

from pydantic import BaseModel, Field


class TicketParseOutput(BaseModel):
    """Output of Agent 1: Ticket Parser."""

    ticket_number: str = Field(description="Jira ticket key, e.g. PROJ-123")
    modules: list[str] = Field(default_factory=list, description="Extracted module/component names")
    components: list[str] = Field(default_factory=list, description="Extracted component keywords")
    needs_clarification: bool = Field(
        default=False, description="True if user clarification was or should be requested"
    )
    clarification_message: str = Field(default="", description="Message to show user if needs_clarification")


class TestPathsOutput(BaseModel):
    """Output of Agent 2: Test Suite Searcher - matching test file paths."""

    test_file_paths: list[str] = Field(
        default_factory=list,
        description="List of relevant test file or folder paths (relative to repo root)",
    )
    test_folders_json: dict[str, Any] = Field(
        default_factory=dict,
        description="Parent-child structure of available test folders for reference",
    )


class FeatureBranchOutput(BaseModel):
    """Output of Agent 3: Feature Branch & Dump."""

    branch_name: str = Field(description="Created feature branch name")
    success: bool = Field(description="Whether branch creation succeeded")
    message: str = Field(default="", description="Status or error message")
    dump_file_path: str = Field(
        default="", description="Path to folder.txt or JSON dump of identified folders"
    )


class PRSlackOutput(BaseModel):
    """Output of Agent 4: PR Creation & Slack Notification."""

    pr_url: str = Field(default="", description="URL of the created pull request")
    pr_number: int = Field(default=0, description="Pull request number")
    slack_sent: bool = Field(default=False, description="Whether Slack notification was sent")
    slack_message: str = Field(default="", description="Confirmation or error message for Slack")


class JiraAnalyzerOutput(BaseModel):
    """Output of Jira Ticket Analyser: folder-level test cases from pantheonProject.json."""

    ticket_number: str = Field(default="", description="Jira ticket key if found")
    modules: list[str] = Field(default_factory=list, description="Extracted module/component keywords")
    matching_folders: list[str] = Field(
        default_factory=list,
        description="Folder paths matching the ticket (e.g. work-portal/profile/Client), no individual scripts",
    )
    available_portals: list[str] = Field(
        default_factory=list,
        description="List of portals user can choose from if clarification needed",
    )
    needs_clarification: bool = Field(
        default=False,
        description="True if user must select portal and/or test case folders",
    )
    clarification_message: str = Field(
        default="",
        description="Message prompting user to specify automation test cases and portal",
    )
