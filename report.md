# Dogfooding report: file tools on Claude Code through the ACS reference adapter

[#434](https://github.com/GenAI-Security-Project/agent-control-standard/issues/434) item 7, the Edit, Write, Grep and Glob part, with NotebookEdit. The full report, with every quote, count and file reference, is [report-full.md](report-full.md).

## In one paragraph

The adapter blocks every file tool correctly **before** it runs, under every Guardian decision and every kind of Guardian failure. **After** the tool has run, it keeps the output away from the model only for Grep in `content` mode. For Write and Edit, the model still gets the real result. For Glob and Grep's default mode, it gets "No files found", which is false, and a real model then gave a wrong answer in 8 of 8 sessions. Claude Code 2.1.317 and 2.1.332 behave the same in every case run on both. No withheld file content reached the model, so this is a conformance gap, not a security report.

## Setup

| | |
|---|---|
| Host | Claude Code 2.1.332 and 2.1.317, print mode, Windows 11 |
| ACS | `integration` at `adb22dd`, unmodified; the shipped `claude_code` adapter with default postures |
| Guardian | the shipped example Guardian, with a test policy; the adapters' own test Guardian for DEFER and for the failure cases |
| Model | a scripted model for every case; plus 30 sessions with a real model (Sonnet 5.5) |
| Size | 1,495 runs in 504 cases, 3 runs per scripted case, all identical across runs |

Decisions tested: allow, deny, ask (approved, declined, or with no one to ask), modify (the same three), defer. Failures tested: Guardian unreachable, reply past the timeout, invalid signature, malformed reply, Guardian error, each under the default `deny` posture, and `proceed` where it applies.

## Results

| Tool | Before it runs (request gate) | After it runs (result gate): what the model gets | Audit after the result gate |
|---|---|---|---|
| Write, Edit (new file, overwrite, `replace_all`) | stopped ✓ | **the real result**, e.g. `File created successfully at: …` ✗ | nothing, or a record that the result was blocked ✗ |
| Glob, Grep default mode | stopped ✓ | **`No files found`**, which is false ✗ | nothing, or a blocked record |
| Grep `count` mode | stopped ✓ | the notice, **plus the real match count** ✗ | nothing, or a blocked record |
| Grep `content` mode | stopped ✓ | `[output withheld by the ACS Guardian: …]` ✓, also for an output too large to send whole (no file saved) | failures recorded ✓ |
| NotebookEdit | stopped ✓ | the real result, as the adapter documents for tools it cannot reshape | `unenforceable_decision` ✓ |
| A tool that fails while running (Grep bad pattern, Glob missing folder) | — | the error plus a note with the decision, as documented | `unenforceable_decision` ✓ |

"Stopped" holds for deny, a declined ask or modify, defer, and all five failures. An approved modify runs the rewritten call, never the original one. A tampered "allow" is refused.

## The three findings

**1. Write and Edit: blocked output still reaches the model.** The adapter sends a replacement, but Claude Code builds the tool result from fields the replacement does not change (`adapter.py:509-512`). The audit log records nothing for deny, ask and defer, because the adapter thinks it replaced the output (`adapter.py:523-528`). For a modify or a Guardian failure it records the result as blocked. The specification does not require a record for a deny; the gap is with the adapter's own rule of recording when it cannot withhold.

With a real model, 11 of 12 sessions quoted the real result. *Impact today is small:* the result is a status line and a path, not file content. It would grow with any Claude Code version whose result carries content.

**2. Glob and Grep's default mode: "No files found".** The replacement empties the file list and has no field for the notice (`adapter.py:505-506`). The files stay hidden, which is all §6.4 asks, but the model is told something false, and the adapter's documented promise to put the notice "where the content was" is not kept. The adapter's "withheld" message reaches only the person on screen, never the model.

With a real model, every session given an ASK or a Guardian failure answered that no files exist (8/8). The 4 DENY sessions held back only because this test policy's own wording said "withheld".

**3. Grep's count mode: the count leaks.** The replacement keeps the original `numMatches` (`adapter.py:505`), so the model reads the notice and then `Found 1 total occurrence across 0 files.`

Possible fixes for each finding, untested, are in [report-full.md](report-full.md#possible-fixes).

## Not covered

An interactive terminal session (a script answered the permission prompts); MultiEdit, which neither Claude Code version offers; a real model on NotebookEdit, Grep's count mode, defer, modify and the request gate; Linux and macOS; MCP tools.

## Reproduce

`python scripts/run_case.py --acs <clone>/adapters --tool <scenario> --mode <mode> --runs 3`, from this folder, on Windows (the scripts use `taskkill` and `.venv\Scripts\`). [report-full.md](report-full.md) lists every scenario and mode, and the setup.

## How this report was made

I prepared this report with an AI coding assistant, Claude Code (Claude Opus 5.5), working in a separate session from the ones under test; its own settings were never wired to the adapter. It wrote the scripts, ran the batches and drafted the text. I chose the scope, approved each step, and checked the findings against the captures. Every claim points to a capture or a line of code, and the scripts in `scripts/` reproduce every run.
