#!/usr/bin/env sh
# Generate pantheonProject.json into Scriptdetails/ (one-time, run offline).
# Requires repository.path set in config/config.yaml.
set -e
cd "$(dirname "$0")/.."
uv run python scripts/generate_pantheon_project.py
