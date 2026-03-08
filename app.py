"""
Streamlit UI for Jira Automation Crew.
- Sidebar: API keys (OpenAI, Anthropic, Jira) saved to user.json.
- Jira ticket analyser: match ticket to folder-level test cases (pantheonProject.json).
Run: streamlit run app.py
"""

import json
import os
import sys
from pathlib import Path

# Ensure project root, src, and agent are on path
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "src"))

# Disable CrewAI telemetry so signal handlers are not registered in Streamlit's worker thread
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")

import streamlit as st

from jira_automation.config_loader import (
    load_config,
    get_repo_root,
    get_scriptdetails_pantheon_path,
    get_jira_base_url,
    get_jira_email_domain,
)
from jira_automation.pantheon import (
    load_pantheon_project,
    get_folders_under_portal,
    get_available_portals,
    get_folder_children,
)
from jira_automation.workflow_runner import run_jira_workflow, _build_summary

USER_JSON = root / "config" / "user.json"

# Default Jira email domain when user enters only username (e.g. firstname.lastname -> first.name@welocalize.com)
JIRA_EMAIL_DOMAIN = "welocalize.com"


def normalize_jira_email(email: str, domain: str | None = None) -> str:
    """If email has no @, append @domain (e.g. firstname.lastname -> first.name@welocalize.com)."""
    s = (email or "").strip()
    if not s:
        return s
    if "@" in s:
        return s
    d = (domain or JIRA_EMAIL_DOMAIN).strip()
    return f"{s}@{d}" if d else s


def validate_openai_key(key: str) -> tuple[bool, str]:
    """Return (valid, error_message). Valid if non-empty and starts with sk-."""
    k = (key or "").strip()
    if not k:
        return False, "OpenAI API key is required."
    if not (k.startswith("sk-") or k.startswith("sk-proj-")):
        return False, "OpenAI API key should start with sk- or sk-proj-."
    return True, ""


def validate_jira_credentials(url: str, email: str, token: str) -> tuple[bool, list[str]]:
    """Return (valid, list of error messages)."""
    errors = []
    if not (url or "").strip():
        errors.append("Jira URL is missing. Set it in config (config/config.yaml under jira.url).")
    if not (email or "").strip():
        errors.append("Jira email is required (or username, e.g. firstname.lastname you used in jira).")
    if not (token or "").strip():
        errors.append("Jira API token is required.")
    return (len(errors) == 0, errors)


def validate_anthropic_key(key: str) -> tuple[bool, str]:
    """Return (valid, error_message). Optional; if provided, should start with sk-ant-."""
    k = (key or "").strip()
    if not k:
        return True, ""
    if not k.startswith("sk-ant-"):
        return False, "Anthropic API key should start with sk-ant-."
    return True, ""


def validate_github_token(token: str) -> tuple[bool, str]:
    """Return (valid, error_message). Optional; if provided, should look like ghp_/gho_/github_pat_."""
    t = (token or "").strip()
    if not t:
        return True, ""
    if not (t.startswith("ghp_") or t.startswith("gho_") or t.startswith("github_pat_")):
        return False, "GitHub token should start with ghp_, gho_, or github_pat_."
    return True, ""


def load_user_keys() -> dict:
    """Load API keys from config/user.json (if present)."""
    if not USER_JSON.exists():
        return {}
    try:
        data = json.loads(USER_JSON.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_user_keys(keys: dict) -> None:
    """Save API keys to config/user.json."""
    USER_JSON.parent.mkdir(parents=True, exist_ok=True)
    USER_JSON.write_text(json.dumps(keys, indent=2), encoding="utf-8")

# Model options for Jira analyser (OpenAI)
MODEL_OPTIONS = [
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4-turbo",
    "gpt-4",
    "gpt-4o-2024-11-20",
    "gpt-4o-mini-2024-07-18",
    "gpt-3.5-turbo",
    "gpt-5",       # when available
    "gpt-5-mini",  # when available
]

# Lazy imports for agent modules (so UI loads even if crew/agent deps not fully set)
def _run_jira_analyzer(ticket_description: str, pantheon_json_path: str = "", model: str | None = None):
    from agent.jira.jira_analyzer import run_jira_analyzer
    return run_jira_analyzer(ticket_description, pantheon_json_path, model=model)

def _dump_folders(folder_paths: list[str], output_path: Path) -> str:
    from agent.dump_folders import dump_selected_folders_to_file
    return dump_selected_folders_to_file(folder_paths, output_path)

def _trigger_workflow(url: str, github_token: str = "") -> dict:
    """Trigger the configured GitHub Actions workflow (reads folder data from FinalizeTestFolders)."""
    from agent.github_workflow import run_workflow_on_click
    return run_workflow_on_click(url, github_token=github_token or None)

st.set_page_config(
    page_title="Jira Automation Crew",
    page_icon="🎫",
    layout="centered",
    initial_sidebar_state="expanded",
)

config = load_config()
repo_path = config.get("repository", {}).get("path", "")

# ----- Sidebar: API keys + model + GitHub token (saved to user.json) -----
saved = load_user_keys()
for k in ["openai_api_key", "anthropic_api_key", "jira_key", "jira_email", "github_token", "model"]:
    if k not in st.session_state:
        st.session_state[k] = saved.get(k, "" if k != "model" else MODEL_OPTIONS[0])

with st.sidebar:
    st.subheader("API keys & model")
    st.caption("Enter keys/tokens below, then click Test & Save to validate and save to config/user.json.")
    openai_key = st.text_input(
        "OpenAI API key",
        value=st.session_state.openai_api_key,
        type="password",
        placeholder="sk-...",
        help="Required for CrewAI / Jira analyser.",
        key="sidebar_openai_key",
    )
    st.session_state.openai_api_key = openai_key or st.session_state.openai_api_key
    anthropic_key = st.text_input(
        "Anthropic API key (optional)",
        value=st.session_state.anthropic_api_key,
        type="password",
        placeholder="sk-ant-...",
        key="sidebar_anthropic_key",
    )
    st.session_state.anthropic_api_key = anthropic_key or st.session_state.anthropic_api_key
    st.caption("Jira: used to fetch ticket by key for the analyser.")
    jira_email_input = st.text_input(
        "Jira email or username",
        value=st.session_state.jira_email,
        placeholder="firstname.lastname or your@email.com",
        help="Atlassian email or username (e.g. firstName.lastName → firstName.gairolalastname@welocalize.com).",
        key="sidebar_jira_email",
    )
    st.session_state.jira_email = jira_email_input or st.session_state.jira_email
    jira_key_input = st.text_input(
        "Jira API token",
        value=st.session_state.jira_key,
        type="password",
        placeholder="Jira API token",
        help="API token from Atlassian account settings.",
        key="sidebar_jira_key",
    )
    st.session_state.jira_key = jira_key_input or st.session_state.jira_key
    github_token_input = st.text_input(
        "GitHub token (optional)",
        value=st.session_state.github_token,
        type="password",
        placeholder="ghp_... or GitHub Actions token",
        help="Used when triggering workflow via gh CLI.",
        key="sidebar_github_token",
    )
    st.session_state.github_token = github_token_input or st.session_state.github_token
    default_idx = MODEL_OPTIONS.index(st.session_state.model) if st.session_state.model in MODEL_OPTIONS else 0
    selected_model = st.selectbox(
        "Model (Jira analyser)",
        options=MODEL_OPTIONS,
        index=default_idx,
        help="OpenAI model for the Jira analyser agent.",
        key="sidebar_model",
    )
    st.session_state.model = selected_model

    # Show success message once after save (persists across rerun)
    if st.session_state.get("show_keys_saved_success"):
        st.success("All keys validated and saved to config/user.json")
        st.session_state["show_keys_saved_success"] = False

    # Test & Save: validate all keys/tokens then save to user.json
    if st.button("Test & Save", key="test_save_keys", type="primary", use_container_width=True):
        with st.spinner("Validating and saving to user.json..."):
            save_errors = []
            openai_val = (openai_key or "").strip()
            anthropic_val = (anthropic_key or "").strip()
            jira_email_val = (jira_email_input or "").strip()
            jira_token_val = (jira_key_input or "").strip()
            github_val = (github_token_input or "").strip()

            ok, err = validate_openai_key(openai_val)
            if not ok:
                save_errors.append(err)

            ok, err = validate_anthropic_key(anthropic_val)
            if not ok:
                save_errors.append(err)

            if jira_email_val or jira_token_val:
                if not jira_email_val:
                    save_errors.append("Jira email/username is required when Jira token is set.")
                if not jira_token_val:
                    save_errors.append("Jira API token is required when Jira email is set.")

            ok, err = validate_github_token(github_val)
            if not ok:
                save_errors.append(err)

            if save_errors:
                for e in save_errors:
                    st.error(e)
            else:
                email_domain = get_jira_email_domain()
                normalized_email = normalize_jira_email(jira_email_val, email_domain) if jira_email_val else ""
                keys = {
                    "openai_api_key": openai_val,
                    "anthropic_api_key": anthropic_val,
                    "jira_email": normalized_email,
                    "jira_key": jira_token_val,
                    "github_token": github_val,
                    "model": selected_model,
                }
                save_user_keys(keys)
                st.session_state.openai_api_key = openai_val
                st.session_state.anthropic_api_key = anthropic_val
                st.session_state.jira_email = normalized_email
                st.session_state.jira_key = jira_token_val
                st.session_state.github_token = github_val
                st.session_state["show_keys_saved_success"] = True
                st.rerun()

# Apply current sidebar (or saved) keys to env so Jira analyser has OPENAI_API_KEY
openai_for_env = (openai_key or "").strip() or saved.get("openai_api_key", "") or os.environ.get("OPENAI_API_KEY", "")
anthropic_for_env = (anthropic_key or "").strip() or saved.get("anthropic_api_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")
if openai_for_env:
    os.environ["OPENAI_API_KEY"] = openai_for_env
if anthropic_for_env:
    os.environ["ANTHROPIC_API_KEY"] = anthropic_for_env

if not repo_path:
    st.warning("Configure repository path in `config/config.yaml` or set `JIRA_AUTOMATION_REPO_PATH`.")

st.title("Jira Ticket Automation")
st.caption("Jira analyser → folder-level test cases → dump → GitHub Actions workflow")

# ----- Jira ticket analyser -----
st.subheader("Jira Ticket Analyser")
st.caption("Paste Jira ticket key or full URL; the app fetches the ticket from Jira and the agent parses it.")
ticket_input = st.text_input(
    "Jira ticket key or URL",
    placeholder="e.g. PLTFRM-1175 or https://welocalizedev.atlassian.net/browse/PLTFRM-1175",
    help="Ticket key (e.g. PLTFRM-1175) or browse URL. Description is fetched from Jira API.",
)

col1, col2 = st.columns([1, 3])
with col1:
    run_analyser = st.button("Run Jira analyser", type="primary", use_container_width=True)

# Session state for analyser result and user selection
if "analyzer_output" not in st.session_state:
    st.session_state.analyzer_output = None
if "selected_portal" not in st.session_state:
    st.session_state.selected_portal = None
if "selected_portals" not in st.session_state:
    st.session_state.selected_portals = []
if "selected_folders" not in st.session_state:
    st.session_state.selected_folders = []
if "folders_confirmed" not in st.session_state:
    st.session_state.folders_confirmed = False
if "confirmed_folders" not in st.session_state:
    st.session_state.confirmed_folders = []
if "folders_dump_path" not in st.session_state:
    st.session_state.folders_dump_path = None

if run_analyser:
    from jira_automation.jira_client import parse_jira_ticket_input
    key = parse_jira_ticket_input(ticket_input or "")
    if not key:
        st.error("Please enter a Jira ticket key (e.g. PLTFRM-1175) or a browse URL (e.g. https://welocalizedev.atlassian.net/browse/PLTFRM-1175).")
        st.stop()
    openai_val = (st.session_state.get("openai_api_key") or saved.get("openai_api_key", "") or "").strip()
    ok_openai, err_openai = validate_openai_key(openai_val)
    if not ok_openai:
        st.error(err_openai)
        st.info("Set your OpenAI API key in the sidebar and click Test & Save.")
        st.stop()
    jira_url = get_jira_base_url()
    if not jira_url and (ticket_input or "").strip():
        from jira_automation.jira_client import extract_jira_base_url_from_browse_url
        jira_url = extract_jira_base_url_from_browse_url((ticket_input or "").strip())
    jira_email_raw = (st.session_state.get("jira_email") or saved.get("jira_email", "") or "").strip()
    jira_email = normalize_jira_email(jira_email_raw, get_jira_email_domain())
    jira_token = (st.session_state.get("jira_key") or saved.get("jira_key", "") or "").strip()
    ok_jira, jira_errors = validate_jira_credentials(jira_url, jira_email, jira_token)
    if not ok_jira:
        for e in jira_errors:
            st.error(e)
        st.info("Set Jira URL in config (jira.url), and Jira email/username + API token in the sidebar, then Test & Save.")
        st.stop()
    # Reset flow state when re-running analyser
    st.session_state.folders_confirmed = False
    st.session_state.confirmed_folders = []
    st.session_state.selected_portal = None
    st.session_state.selected_portals = []
    st.session_state.available_folders_for_portal = None
    with st.status("Fetching ticket from Jira, then running analyser...", expanded=True) as status:
        try:
            from jira_automation.jira_client import fetch_jira_issue
            ticket_data = fetch_jira_issue(key, base_url=jira_url, email=jira_email, api_token=jira_token)
            st.session_state.last_fetched_ticket_raw = ticket_data["raw"]
            status.update(label="Ticket fetched, running analyser...", state="running")
            pantheon_path = str(get_scriptdetails_pantheon_path())
            model = st.session_state.get("model") or saved.get("model") or None
            result, task_outputs = _run_jira_analyzer(ticket_data["raw"], pantheon_path, model=model)
            out = task_outputs.get("analyzer")
            if out and getattr(out, "pydantic", None):
                st.session_state.analyzer_output = out.pydantic
            else:
                st.session_state.analyzer_output = None
            status.update(label="Complete", state="complete")
        except Exception as e:
            status.update(label="Error", state="error")
            st.exception(e)
            st.stop()

# Display analyser result and folder selection (flow: paste ticket → portal if needed → select folders → submit → then dump)
analyzer = st.session_state.analyzer_output
if analyzer:
    ticket_number_display = getattr(analyzer, "ticket_number", "") or "—"
    modules = getattr(analyzer, "modules", []) or []
    matching_folders = getattr(analyzer, "matching_folders", []) or []
    available_portals = getattr(analyzer, "available_portals", []) or []
    needs_clarification = getattr(analyzer, "needs_clarification", False)
    clarification_message = getattr(analyzer, "clarification_message", "") or ""

    st.write("**Ticket:**", ticket_number_display)
    st.write("**Modules/keywords:**", ", ".join(modules) if modules else "—")

    # Step 1: If ticket doesn't mention portal, let user select one or more portals (or type and validate)
    if needs_clarification and clarification_message:
        st.info(clarification_message)
        pantheon_data = load_pantheon_project()
        all_portals = available_portals or get_available_portals(pantheon_data)
        st.caption("Portals in Script details: " + ", ".join(all_portals) if all_portals else "Load pantheonProject.json to see options.")

        # Allow changing portal selection so user can select again
        if st.session_state.get("selected_portals"):
            if st.button("Change portal selection", key="change_portal_btn"):
                st.session_state.selected_portals = []
                st.session_state.available_folders_for_portal = None
                st.rerun()
            st.session_state.available_folders_for_portal = st.session_state.available_folders_for_portal or []
        else:
            # Multiselect: pick relay, work-portal, client-portal etc. in one go
            chosen_from_list = st.multiselect(
                "Select one or more portals",
                options=all_portals or [],
                default=[],
                key="portal_multiselect",
                help="Select relay, work-portal, client-portal, etc. You can submit and change again later.",
            )
            portal_extra = st.text_input(
                "Or type a portal name (must match Script details exactly)",
                placeholder="e.g. work-portal",
                key="portal_text_input",
                help="If you type here, it must exactly match a portal from the list above.",
            )
            submit_portal = st.button("Submit portal", type="primary", key="submit_portal_btn")
            invalid_portal = None
            if (portal_extra or "").strip():
                extra = (portal_extra or "").strip()
                if all_portals and extra not in all_portals:
                    invalid_portal = extra
            if invalid_portal:
                st.error(f"Unknown portal: **{invalid_portal}**. Valid options: {', '.join(all_portals or [])}")
                st.caption("Correct the name above or select from the list, then submit.")
            elif submit_portal:
                portals_to_use = list(chosen_from_list) if chosen_from_list else []
                if (portal_extra or "").strip() and (not all_portals or (portal_extra or "").strip() in all_portals):
                    portals_to_use.append((portal_extra or "").strip())
                if not portals_to_use:
                    st.warning("Select at least one portal from the list or enter a valid portal name.")
                else:
                    pantheon_data = load_pantheon_project()
                    all_folders = []
                    for p in portals_to_use:
                        all_folders.extend(get_folders_under_portal(p, pantheon_data))
                    st.session_state.selected_portals = portals_to_use
                    st.session_state.available_folders_for_portal = sorted(set(all_folders))
                    st.success(f"Portal(s) set: {', '.join(portals_to_use)}. {len(st.session_state.available_folders_for_portal)} folders available.")
                    st.rerun()
        if st.session_state.get("selected_portals") and not st.session_state.get("available_folders_for_portal"):
            pantheon_data = load_pantheon_project()
            all_folders = []
            for p in st.session_state.selected_portals:
                all_folders.extend(get_folders_under_portal(p, pantheon_data))
            st.session_state.available_folders_for_portal = sorted(set(all_folders))
    else:
        st.session_state.available_folders_for_portal = matching_folders

    # Step 2: Show folders from Script details (pantheon); user selects and must submit
    folders_to_show = st.session_state.get("available_folders_for_portal") or matching_folders
    if folders_to_show:
        st.subheader("Select folders (from Script details)")
        st.caption("Choose folder-level test cases. Submit your selection before dumping.")
        default_selection = st.session_state.confirmed_folders if st.session_state.folders_confirmed else (folders_to_show if len(folders_to_show) <= 20 else [])
        selected = st.multiselect(
            "Select folders to include:",
            options=folders_to_show,
            default=default_selection,
            key="folder_multiselect",
        )
        st.session_state.selected_folders = selected

        # Read-only test case hierarchy when at least one folder is selected (portal/module → tree)
        if selected:
            pantheon_data = load_pantheon_project()
            with st.expander("Test case hierarchy (read-only)", expanded=True):
                st.caption("Parent-child structure and test files under the selected folder(s). Reference only — no editing.")
                for folder_path in selected:
                    children = get_folder_children(folder_path, pantheon_data)
                    dirs = children.get("dirs") or []
                    files = children.get("files") or []
                    # Display as folder(portal)/module tree
                    parts = folder_path.split("/")
                    tree_label = " / ".join(parts) if len(parts) > 1 else f"{parts[0]} (portal)"
                    st.markdown(f"**{tree_label}** `{folder_path}`")
                    if dirs or files:
                        for d in dirs:
                            st.text("  📁 " + d + "/")
                        for f in files:
                            st.text("  📄 " + f)
                    else:
                        st.caption("  No hierarchy data. Run scripts/generate_pantheon_project.py or scripts/generate_test_folders.py to refresh.")
                    st.divider()

        if not st.session_state.folders_confirmed:
            submit_folders = st.button("Submit folder selection", type="primary", key="submit_folders_btn")
            if submit_folders:
                if not selected:
                    st.warning("Select at least one folder, then click Submit folder selection.")
                else:
                    st.session_state.confirmed_folders = list(selected)
                    st.session_state.folders_confirmed = True
                    st.success(f"Confirmed {len(selected)} folder(s). You can now dump to text file.")
                    st.rerun()
        else:
            st.success(f"Confirmed: {len(st.session_state.confirmed_folders)} folder(s).")
            change_btn = st.button("Change folder selection", key="change_folders_btn")
            if change_btn:
                st.session_state.folders_confirmed = False
                st.session_state.confirmed_folders = []
                st.rerun()

            # Step 3: Dump only after folder selection is submitted (saved to FinalizeTestFolders)
            dump_clicked = st.button("Dump to text file", type="primary", key="dump_btn")
            if dump_clicked:
                to_dump = st.session_state.confirmed_folders
                if not to_dump:
                    st.warning("No folders confirmed. Submit folder selection first.")
                else:
                    finalize_dir_name = config.get("paths", {}).get("finalize_test_folders_dir", "FinalizeTestFolders")
                    finalize_dir = root / finalize_dir_name
                    finalize_dir.mkdir(parents=True, exist_ok=True)
                    out_name = config.get("paths", {}).get("selected_folders_file", "selected_folders.txt")
                    out_path_finalize = finalize_dir / out_name
                    try:
                        written = _dump_folders(to_dump, out_path_finalize)
                        st.session_state.folders_dump_path = str(written)
                        st.success(f"Saved {len(to_dump)} folders to **{finalize_dir_name}/{out_name}**")
                        st.caption(f"Full path: `{written}`")
                    except Exception as e:
                        st.exception(e)
    else:
        st.error("No matching folders. Generate pantheonProject.json from the repo or select portal(s) above.")
        if st.session_state.get("selected_portals"):
            if st.button("Change portal selection", key="change_portal_no_folders"):
                st.session_state.selected_portals = []
                st.session_state.available_folders_for_portal = None
                st.rerun()

# ----- GitHub Actions: URL + trigger (reuses existing workflow) -----
st.subheader("Trigger regression workflow")
st.caption(
    "Provide a target URL and click to run the existing workflow. "
    "Folder list is read from FinalizeTestFolders (e.g. selected_folders.txt). "
    "Check GitHub Actions for the run."
)
target_url = st.text_input(
    "Target URL",
    placeholder="https://...",
    help="URL passed to the GitHub Actions workflow.",
)
trigger_clicked = st.button("Trigger workflow (gh CLI)")
if trigger_clicked:
    if not target_url or not target_url.strip():
        st.error("Please enter a target URL.")
    else:
        # Prefer current sidebar value; fallback to saved (password field may not echo back)
        gh_token = (
            (st.session_state.get("sidebar_github_token") or st.session_state.get("github_token") or saved.get("github_token", "")) or ""
        ).strip()
        if not gh_token:
            st.error(
                "GitHub token is required. Enter your token in the sidebar under **GitHub token (optional)**, "
                "click **Test & Save**, then try again. The app uses it to find a workflow that supports manual trigger."
            )
        else:
            result = _trigger_workflow(target_url.strip(), github_token=gh_token)
            if result.get("success"):
                st.success(result.get("message", "Done."))
            else:
                st.error(result.get("error", "Workflow trigger failed."))

# ----- Parse + search (optional) -----
st.divider()
st.subheader("Parse + search (optional)")
st.caption("Run only Ticket Parser and Test Suite Searcher.")
run_parse_search = st.button("Run parse + search", use_container_width=True)
if run_parse_search:
    ticket_content = st.session_state.get("last_fetched_ticket_raw") or ""
    if not ticket_content.strip():
        st.error("Run the Jira analyser first (enter a ticket key and click Run) to fetch ticket content for this workflow.")
        st.stop()
    with st.status("Running workflow...", expanded=True) as status:
        st.write("Agent 1: Parsing ticket...")
        try:
            result, task_outputs, summary = run_jira_workflow(ticket_content)
        except Exception as e:
            status.update(label="Error", state="error")
            st.exception(e)
            st.stop()
        st.write("Agent 2: Searching test suite...")
        status.update(label="Complete", state="complete")
    st.success("Workflow finished.")
    st.text(summary)
    with st.expander("Step details", expanded=False):
        if task_outputs.get("parse"):
            o = task_outputs["parse"]
            st.write("**Ticket Parser**")
            st.json(o.pydantic.model_dump() if getattr(o, "pydantic", None) else o.raw)
        if task_outputs.get("search"):
            o = task_outputs["search"]
            st.write("**Test Suite Searcher**")
            st.json(o.pydantic.model_dump() if getattr(o, "pydantic", None) else o.raw)
    if task_outputs.get("parse") and getattr(task_outputs["parse"].pydantic, "needs_clarification", False):
        msg = getattr(task_outputs["parse"].pydantic, "clarification_message", "")
        if msg:
            st.info(f"Clarification requested: {msg}")
