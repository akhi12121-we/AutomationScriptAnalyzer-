"""CrewAI agents and crew definition for Jira ticket handling workflow."""

from crewai import Agent, Crew, Process, Task

from jira_automation.models import TicketParseOutput, TestPathsOutput
from jira_automation.tools import (
    GitPullTool,
    TestFolderDiscoveryTool,
    MatchTestPathsTool,
)


def create_ticket_parser_agent() -> Agent:
    """Agent 1: Parse Jira ticket and extract module/component keywords."""
    return Agent(
        role="Jira Ticket Parser",
        goal="Parse Jira ticket descriptions to identify and extract module/component keywords. "
             "If relevant details are missing, set needs_clarification and suggest what to ask the user.",
        backstory="You are an expert at analyzing Jira tickets and extracting technical context "
                  "such as module names, components, and test areas. You output structured data for downstream agents.",
        verbose=True,
        allow_delegation=False,
    )


def create_test_suite_searcher_agent() -> Agent:
    """Agent 2: Pull repo, generate test folder JSON, match paths to ticket keywords."""
    return Agent(
        role="Test Suite Searcher",
        goal="Pull the latest codebase, generate a JSON of test folders (parent-child), "
             "then cross-reference with the ticket parser output to list relevant test file paths in JSON.",
        backstory="You are responsible for discovering test structure in the repo and matching "
                  "it to the modules/components identified from the Jira ticket.",
        verbose=True,
        allow_delegation=False,
        tools=[
            GitPullTool(),
            TestFolderDiscoveryTool(),
            MatchTestPathsTool(),
        ],
    )


def build_crew():
    """Build the sequential crew with two agents and two tasks (parse + search)."""
    ticket_parser = create_ticket_parser_agent()
    test_searcher = create_test_suite_searcher_agent()

    task_parse = Task(
        description="Parse the following Jira ticket description and extract module/component keywords. "
                    "Also extract the ticket number (e.g. PROJ-123). "
                    "If the description is unclear or missing module/component information, set needs_clarification to true "
                    "and provide a clarification_message for the user. "
                    "Jira ticket description:\n{ticket_description}",
        expected_output="Structured output: ticket_number, modules list, components list, needs_clarification, clarification_message.",
        agent=ticket_parser,
        output_pydantic=TicketParseOutput,
    )

    task_search = Task(
        description="Using the ticket parser output from your context: pull the latest code from the configured repository, "
                    "run the test folder discovery to get a parent-child JSON of test folders, "
                    "then cross-reference the modules and components from the ticket with that JSON "
                    "to produce a list of matching test file/folder paths. "
                    "Output the matching paths as a JSON object with key 'test_file_paths' (list of strings).",
        expected_output="JSON with test_file_paths list and optionally test_folders_json for reference.",
        agent=test_searcher,
        context=[task_parse],
        output_pydantic=TestPathsOutput,
    )

    crew = Crew(
        agents=[ticket_parser, test_searcher],
        tasks=[task_parse, task_search],
        process=Process.sequential,
        verbose=True,
    )
    return crew, {
        "task_parse": task_parse,
        "task_search": task_search,
    }


def run_crew(ticket_description: str, ticket_number_override: str = ""):
    """
    Run the full crew with the given Jira ticket description.
    Optional ticket_number_override to force ticket key (not used in tasks; context is automatic).
    Returns (crew_output, task_outputs_dict).
    """
    crew, tasks = build_crew()
    result = crew.kickoff(inputs={"ticket_description": ticket_description})
    task_outputs = {}
    if hasattr(tasks["task_parse"], "output") and tasks["task_parse"].output:
        task_outputs["parse"] = tasks["task_parse"].output
    if hasattr(tasks["task_search"], "output") and tasks["task_search"].output:
        task_outputs["search"] = tasks["task_search"].output
    return result, task_outputs
