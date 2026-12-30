# Step 6 evidence: orchestrator

## Acceptance command
`pytest tests/test_orchestrator.py -q` (output in `pytest.txt`; the whole suite in `pytest-all.txt`)

- `trace.jsonl`, `state.json`, `diff.patch`, `console-step-5-6.txt`: one 10-step run on two repos, produced by that test.
  Model answers are replayed from a fixture (no tokens); MCP, git, pytest and Playwright are real.
- What the trace shows: the first plan is refused because two tasks write `sample-web/`; the second one runs
  `code:auth-api` and `code:web` in parallel; TC-04 and TC-05 fail, so only `code:auth-api` gets the work back and
  `code:web` runs exactly once.

## `live-run/`: one run with the real model (claude CLI, subscription)
- Made **before** prompts, messages and exports were switched to English, so its text is Vietnamese.
- 229,490 tokens with the cap set to 500,000 (the default 200,000 was not enough). The diff was not applied.
- The clarifying questions, the test approval and the apply step were answered by the coding assistant, not by a
  human reviewer.
- Plan: 2 workers. TC-03, TC-04 and TC-06 first failed on the page, so only `code:web` got the work back;
  `code:auth-api` was not rerun. Afterwards 12/12 pytest and 9/9 browser cases passed.
- Screenshots, `report.docx` and `test-cases.xlsx` were rebuilt after fixing the caption that covered the bottom of
  the page (Playwright rerun on the same code, no model calls).
- After this run, the web worker's brief gained one sentence saying the browser test reads the text in `#msg`.
  That sentence has not been checked with the real model.
