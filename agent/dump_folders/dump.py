"""
Dump only selected folder paths from the Jira analyser setup to a text file.
No test scripts are included—only folder paths, one per line.
"""

from pathlib import Path


def dump_selected_folders_to_file(
    folder_paths: list[str],
    output_path: Path | str,
) -> str:
    """
    Write the selected folder paths to a text file (one path per line).
    Only folders are written; no individual test script paths.

    Returns the absolute path of the written file.
    """
    path = Path(output_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [p.strip() for p in folder_paths if p and p.strip()]
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)
