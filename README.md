# #434 item 7: file tools on Claude Code through the ACS reference adapter

A conformance report for item 7 of [#434](https://github.com/GenAI-Security-Project/agent-control-standard/issues/434), the Edit, Write, Grep and Glob part, with NotebookEdit. It ran on Claude Code 2.1.332 and 2.1.317 with the ACS reference `claude_code` adapter at `adb22dd`.

- [report.md](report.md): the report.
- [report-full.md](report-full.md): every quote, count and capture reference behind it.
- [captures-index.csv](captures-index.csv): every case and its result. The evidence is in [captures/](captures/).
- [scripts/](scripts/): what reproduces the runs.
- The full captures, with every transcript and debug log: `captures-full.zip` in the [latest release](https://github.com/Leynere/acs-434-item7-file-tools/releases/latest).
- `sha256sums.txt`: a checksum of every file in this repository.

## Licence

The scripts are under the Apache License 2.0 ([LICENSE](LICENSE)); they adapt code from the ACS repository, which uses the same licence. The report text is under CC BY-SA 4.0 ([LICENSE-DOCS](LICENSE-DOCS)), as is the ACS documentation it quotes. The captures are the recorded output of the tools the report names, published as evidence.
