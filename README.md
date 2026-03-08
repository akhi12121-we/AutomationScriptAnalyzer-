# Jira Automation Crew



## Features

- **pantheonProject.json** – Local script generates a project file with folder paths like `work-portal/profile/Client` (no `tests` parent).
- **Jira ticket analyser** – If the ticket mentions e.g. "relay 40% regression", the UI shows relevant test-case **folders** (e.g. relay, work-portal, legal portals). If information is missing, the user is prompted to choose a portal and/or test case folders; only folder-level view (no individual test scripts).
- **Folder dump** – Dump only the selected folder paths to a text file (no test scripts).
- **GitHub Actions** – Consume the text file and a user-provided URL (with UI option), and trigger the workflow via `gh` CLI using the text file and URL as parameters.

## Agents

| Agent | Responsibility |
|-------|----------------|
| **Jira Ticket Analyser** | Parse ticket → match keywords to pantheon folder paths; if missing info, set needs_clarification and list available portals (folder-level only). |
| **Ticket Parser** | Parse Jira description → extract module/component keywords; request clarification via UI if needed |
| **Test Suite Searcher** | Pull repo, generate test folder JSON (parent-child), match paths to keywords → output matching test paths (JSON) |

## Setup

### 1. Install with uv

```bash
uv sync
```

### 2. Configuration

- Copy `config/config.example.yaml` to `config/config.yaml` (or `config.local.yaml`).
- Set `repository.path` to your target repo (local clone path).
- Optional: copy `.env.example` to `.env` and set `OPENAI_API_KEY`.

### 3. Environment

- `OPENAI_API_KEY` – required for CrewAI/LLM.
- `JIRA_AUTOMATION_REPO_PATH` – overrides repo path from config.

## Usage

### Streamlit UI

```bash
uv run streamlit run app.py
# or
uv run python main.py
```

1. **Generate pantheonProject.json** – Run once **offline** (see [Generate Pantheon](#generate-pantheon-one-time-offline) below); output goes to **Scriptdetails/**.
2. **Jira analyser** – Paste the Jira ticket description and click **Run Jira analyser**. Matching folder-level test cases are shown. If the ticket lacks detail, choose a portal and then select folders; only folders from the chosen portal are shown (no individual test scripts).
3. **Dump** – Select folders and click **Dump selected folders to text file**.
4. **Trigger workflow** – Enter a target URL and click **Trigger workflow (gh CLI)** to run the GitHub Actions workflow with the dumped file and URL (requires [GitHub CLI](https://cli.github.com/) installed and `gh auth login`).
5. **Parse + search** (optional) – Use **Run parse + search** to run only the Ticket Parser and Test Suite Searcher.

### Terminal

```bash
uv run python cli.py "Full Jira ticket description here"
# or
uv run python cli.py --file path/to/ticket.txt
```

Use `--quiet` to print only the final summary.

## Generate Pantheon (one-time, offline)

**pantheonProject.json** lives in **Scriptdetails/** and is generated **offline** (not in the UI). Run the generator once so the Jira analyser can load folder paths from that file.

**Location:** `Scriptdetails/pantheonProject.json`

### How to run (offline)

1. Set `repository.path` in `config/config.yaml` to your actual target repo path.
2. From the project root, run either:

   **Shell script:**
   ```bash
   chmod +x scripts/generate_pantheon.sh
   ./scripts/generate_pantheon.sh
   ```

   **Or Python directly:**
   ```bash
   uv run python scripts/generate_pantheon_project.py
   ```

   Output is written to `Scriptdetails/pantheonProject.json` (repo and output come from config).

   To override: `uv run python scripts/generate_pantheon_project.py --repo /path/to/repo` or `-o path/to/output.json`.

**Troubleshooting:** If you see `"repository.path is not set"` or `"path does not exist"`, set `repository.path` in **config/config.yaml** to your actual repo path (the directory must exist).

## Project layout

```
config/             # config.yaml, config.example.yaml
Scriptdetails/      # pantheonProject.json (one-time generate); see Scriptdetails/README.md
src/jira_automation/
  agents/           # CrewAI crew definition (parse + search)
  tools/            # Git, test discovery, pantheon tools
  pantheon.py       # Load pantheonProject.json from Scriptdetails/
  models.py         # Pydantic I/O models (incl. JiraAnalyzerOutput)
  config_loader.py
  workflow_runner.py
agent/
  jira/jira_analyzer/   # Jira ticket analyser (agent.py, task.py, agent.yaml, task.yaml)
  dump_folders/         # Dump selected folder paths to text file
  github_workflow/      # Consume text file + URL, trigger gh workflow
scripts/
  generate_pantheon_project.py   # One-time: generates pantheonProject.json into Scriptdetails/
  generate_test_folders.py        # Parent-child test folder JSON
.github/workflows/
  run-regression.yml    # workflow_dispatch: folder_paths, target_url
app.py                 # Streamlit UI (analyser, dump, URL, workflow trigger)
main.py                # Entry point (runs Streamlit)
cli.py                 # Terminal interface (parse + search)
```

## Test folder discovery

- Use `uv run python scripts/generate_test_folders.py --repo /path/to/repo [--test-root tests]` for parent-child JSON, or rely on the built-in fallback.

## Tech stack

- **uv**, **Python** – environment and logic  
- **CrewAI & crewai-tools** – multi-agent orchestration  
- **Streamlit** – web UI  
- **Jira** – optional dependency (`uv sync --optional jira`) for Jira API  
- **GitHub Actions CLI (gh)** – trigger workflow with folder paths and URL  
- **YAML** – config; **JSON** – data exchange  

Workflow can be run fully from the UI (analyser → select folders → dump → trigger workflow); optional clarification when the ticket lacks module/portal details.
