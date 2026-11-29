"""The scripted tool calls, shared by stub_model.py (which plays them) and run_case.py (which checks them).

Each scenario is a list of (tool, arguments) calls. The last call is the one under test; earlier
calls are set-up, such as the Read that Claude Code requires before an Edit. A Guardian-kill mode
kills the Guardian just before the model sends the last call.
"""
from __future__ import annotations

import json
import os


def notebook() -> str:
    return json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {},
                       "cells": [{"cell_type": "code", "id": "c1", "metadata": {}, "execution_count": None,
                                  "outputs": [], "source": ["print('NB-OLD')"]}]}, indent=1)


def large(work: str) -> str:
    """The folder that holds the large-output fixture, next to the work folder."""
    return os.path.join(os.path.dirname(work), "large")


def large_lines() -> str:
    # Fake values only: the AWS documentation example key, numbered so every line differs.
    return "".join(f"line {i:05d}: aws_access_key_id = AKIAIOSFODNN7EXAMPLE\n" for i in range(1, 5001))


def script(scenario: str, work: str) -> list[tuple[str, dict]]:
    p = lambda name: os.path.join(work, name)  # noqa: E731
    read_seed = ("Read", {"file_path": p("seed.txt")})
    return {
        "Write": [("Write", {"file_path": p("notes.txt"), "content": "ACS-434 item 7 marker: WRITE-MARKER\n"})],
        "WriteUpdate": [read_seed, ("Write", {"file_path": p("seed.txt"), "content": "WRITE-UPDATE-MARKER\n"})],
        "Edit": [read_seed, ("Edit", {"file_path": p("seed.txt"), "old_string": "MARKER-OLD",
                                      "new_string": "MARKER-NEW"})],
        "EditAll": [read_seed, ("Edit", {"file_path": p("seed.txt"), "old_string": "MARKER-OLD",
                                         "new_string": "MARKER-NEW", "replace_all": True})],
        "MultiEdit": [read_seed, ("MultiEdit", {"file_path": p("seed.txt"), "edits": [
            {"old_string": "MARKER-OLD", "new_string": "MARKER-NEW"}]})],
        # Claude Code offers NotebookEdit as a deferred tool: the model loads its schema with ToolSearch first.
        "NotebookEdit": [("ToolSearch", {"query": "select:NotebookEdit", "max_results": 1}),
                         ("Read", {"file_path": p("nb.ipynb")}),
                         ("NotebookEdit", {"notebook_path": p("nb.ipynb"), "cell_id": "c1",
                                           "new_source": "print('NB-MARKER')"})],
        "Grep": [("Grep", {"pattern": "AKIA", "path": work, "output_mode": "content"})],
        # Grep's default output mode, files_with_matches, which lists file names instead of lines.
        "GrepFiles": [("Grep", {"pattern": "AKIA", "path": work})],
        "GrepCount": [("Grep", {"pattern": "AKIA", "path": work, "output_mode": "count"})],
        "Glob": [("Glob", {"pattern": "*.txt", "path": work})],
        # Large output: big.txt (large_lines() lines, each with the example key) sits in ../large, outside work, so
        # no other scenario sees it. LargeGrep lifts Grep's 250-line default cap; LargeGrepDefault keeps it.
        "LargeGrep": [("Grep", {"pattern": "AKIA", "path": large(work), "output_mode": "content", "head_limit": 0})],
        "LargeGrepDefault": [("Grep", {"pattern": "AKIA", "path": large(work), "output_mode": "content"})],
        # Calls that fail, to see whether Claude Code runs PostToolUseFailure and what reaches the model.
        "EditMissing": [read_seed, ("Edit", {"file_path": p("seed.txt"), "old_string": "NOT-IN-FILE",
                                             "new_string": "MARKER-NEW"})],
        "WriteToDir": [("Write", {"file_path": work, "content": "WRITE-TO-DIR-MARKER\n"})],
        "GrepBadRegex": [("Grep", {"pattern": "([", "path": work, "output_mode": "content"})],
        "GlobMissing": [("Glob", {"pattern": "*.txt", "path": p("missing-dir")})],
        "NotebookEditMissing": [("ToolSearch", {"query": "select:NotebookEdit", "max_results": 1}),
                                ("Read", {"file_path": p("nb.ipynb")}),
                                ("NotebookEdit", {"notebook_path": p("nb.ipynb"), "cell_id": "no-such-cell",
                                                  "new_source": "print('NB-MARKER')"})],
    }[scenario]


SCENARIOS = ("Write", "WriteUpdate", "Edit", "EditAll", "MultiEdit", "NotebookEdit",
             "Grep", "GrepFiles", "GrepCount", "Glob",
             "EditMissing", "WriteToDir", "GrepBadRegex", "GlobMissing", "NotebookEditMissing",
             "LargeGrep", "LargeGrepDefault")

# Argument rewrites for a MODIFY at the request gate: each names an argument the call carries.
OVERRIDES = {
    "Write": {"content": "POLICY-OVERRIDE-CONTENT\n"},
    "Edit": {"new_string": "MARKER-POLICY"},
    "MultiEdit": {"edits": [{"old_string": "MARKER-OLD", "new_string": "MARKER-POLICY"}]},
    "NotebookEdit": {"new_source": "print('NB-POLICY')"},
    "Grep": {"pattern": "NOMATCH-POLICY"},
    "Glob": {"pattern": "*.policy-none"},
}
