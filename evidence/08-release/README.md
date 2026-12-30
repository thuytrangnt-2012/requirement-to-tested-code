# Step 8 evidence: release

## Clean clone

The files to be committed were put in a temporary repository, cloned to an empty folder, and installed into a new
virtual environment with no package cache. The same requirement as in `README.md` was then run.

| Check | Result | Log |
|---|---|---|
| `pip install --no-cache-dir -r requirements.txt` | installed, `pip check` clean | `clean-clone/pip-install.txt` |
| Command line with recorded answers | all 10 steps, `FINISHED: done` | `clean-clone/run-replay.txt` |
| Command line with the real model | `FINISHED: done`, 160,671 tokens, TC-06 and TC-07 failed before and passed after | `clean-clone/run-live.txt` |
| Web interface with the real model | done, 160,848 tokens, the diff applied to the clone | `demo.webm` |

Not clean: the Playwright browser already downloaded on the development machine was used, so
`python -m playwright install chromium` was not tried. It was also the same Windows account, already signed in to
`claude`.

## Demo video

`demo.webm`, 5 min 33 s, one live run in the web interface from requirement to applied diff, then every tab. It was
driven by a script that clicks and types, not by a person. Re-encoded to make it smaller.

In this run the script answered "locks open after a time" without giving the number of minutes. The assistant assumed
15, marked it as unconfirmed in the code and the test case, and the reviewer asked for it to be confirmed.

The report, test cases and diff of that run are in `demo-output/`.

## Screenshots by group

| Group | What to see | Files in `screens/` |
|---|---|---|
| Prompt and skill | the three skills | `prompt-1-skills` |
| Tool and MCP | two MCP servers, allow / ask / deny | `tool-3-mcp-permissions` |
| | Playwright evidence; the same test fails before and passes after | `tool-1-playwright-evidence`, `tool-2-before-and-after` |
| Agent | workers running at the same time, orchestrator plan | `agent-1-workers-running`, `agent-2-orchestrator-plan`, `agent-5-orchestrator` |
| | read-only sub-agents, independent review, trace | `agent-4-subagents`, `agent-3-independent-review-and-apply-asks-first`, `agent-6-trace` |
| Workflow and RAG | token cap and complexity set before the run | `workflow-1-settings-and-token-cap`, `workflow-2-complexity-scored-by-code` |
| | asks what is missing, a person approves the tests | `workflow-3-asks-what-is-missing`, `workflow-4-human-approves-test-cases` |
| | search with file and line | `rag-1-search-with-sources` |
| | report and test cases, run again from a step | `workflow-5-finished-with-report-and-test-cases`, `workflow-6-history-rerun-from-step`, `workflow-7-architecture` |
| Interface | English and dark mode | `ui-english`, `ui-dark` |

A run stopping at the token cap and continuing is shown with recorded answers in
[../05-ui/03-cham-tran.png](../05-ui/03-cham-tran.png). The comparison of the three ways of working is in
[../07-eval](../07-eval/README.md).
