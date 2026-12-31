# From a small requirement to tested code

A local assistant for a developer or tester who works on a Python API and its web page. You give it one small
requirement. It returns a spec with the questions the requirement leaves open, test cases, a code change in a copy of
the repos, screenshots that show the change before and after, a review, a Word report and an Excel list of test cases.

The interface is in Vietnamese with an English toggle. The demo works on two small repos in `samples/`.

## What a run does

| Step | What happens | Who decides |
|---|---|---|
| 0 Settings | model, effort and token limit per step | you |
| 1 Analyze repos | one read-only agent per repo writes an overview that names its source files | model |
| 2 Requirement | complexity scored by code, with a suggested model and effort | code |
| 3 Spec | looks up the team's rules (BM25 search over `docs/`), asks what is missing | model, you answer |
| 4 Test cases | test cases tied to the requirements and a test file, which is then locked | you approve |
| 5 Orchestrator | splits the work into at most one worker per repo; code checks the plan | model, code |
| 6 Write code | workers write in the copy; a failing part goes back to its worker at most twice | model, code |
| 7 Evidence | the page is driven by Playwright before and after the change, with screenshots | code |
| 8 Review | an agent with read-only tools reviews the diff without seeing the author's reasoning | model |
| 9 Export | report, test cases, diff; applying the diff to the repos needs your yes | you |

The order of the steps is fixed in code. State is saved after every step, so a stopped run can continue, or run again
from any step.

## Requirements

- Python 3.15 (the version it was built and tested with) on Windows 10. Other systems have not been tried.
- Git.
- The `claude` command line tool, installed and signed in with a subscription. No API key is used: if one is set in
  the environment, it is removed before each call. Install it from <https://claude.ai> and run `claude` once to sign
  in. If it is not on `PATH`, set `CLAUDE_BIN` to its full path.
- Node is **not** needed to run: the built interface is committed in `web/dist`.

## Install

```powershell
git clone https://github.com/thuytrangnt-2012/requirement-to-tested-code
cd requirement-to-tested-code
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
```

## Run

Web interface, then open <http://127.0.0.1:8765>:

```powershell
python -m app.main
```

Command line:

```powershell
python -m app.run "Log in with email and password, lock the account after 5 wrong passwords." --max-tokens 400000
```

A live run takes a few minutes and about 150,000 to 250,000 tokens. The default limit of 200,000 can be too low when
both repos change.

```powershell
python -m app.run --run <id>            # continue a stopped run
python -m app.run --run <id> --from 6   # run again from step 6
```

### Try it without calling the model

Recorded answers are played back; MCP, git, pytest and the browser are real.

```powershell
python -m app.main --replay tests/fixtures/login.json
```

```powershell
python -m app.run "Log in with email and password, lock the account after 5 wrong passwords." --replay tests/fixtures/login.json
```

## Switching account when a usage limit is reached

The app has no account of its own. Every model call starts `claude`, which uses whatever account is signed in on that
machine. To change account, sign in again with that tool and continue the run. The web server does not need a restart.

### 1. Check which limit stopped the run

| Reason shown | What it is | What to do |
|---|---|---|
| `model_error: ... You've hit your ... limit · resets <time>` | the usage limit of the account | wait for the reset, or switch account |
| `token_budget` or `step_token_budget` | the token cap set for this run | raise the cap and resume; switching does not help |

### 2. Switch account

In PowerShell. If `claude` is not found, it is usually not on `PATH`: write
`& "$env:USERPROFILE\.local\bin\claude.exe"` in place of `claude`.

See who is signed in:

```powershell
claude auth status --text
```

Sign in with the other account:

```powershell
claude auth login
```

A browser page opens. If the browser is still signed in to the old account on claude.ai, sign out there first or open
the link in a private window. Then run `claude auth status --text` again to confirm the change.

### 3. Continue the run

In the web interface, press **Resume** (**Chạy tiếp**). On the command line:

```powershell
python -m app.run --run <id>
```

### What to expect

- Finished steps are kept. The stopped step starts again from its beginning, with the copy of the repos reset to that
  point.
- Tokens already spent still count in the run total. If the run then stops at its cap, raise it with `--max-tokens`
  or in the settings tab.
- The new sign-in applies to everything on the machine that uses `claude`, not only this app. Switch back the same way.
- An evaluation (`python -m app.eval`) stopped by a limit records nothing for the unfinished arm. Run the missing
  cases again with `--case`.

## Demo

1. `python -m app.main`, open the page, type: `Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai.`
2. Raise the token limit to 400,000 and start.
3. Answer the questions, for example how long the lock lasts.
4. Read the spec and the test cases, then approve them.
5. Watch the steps, the workers and the trace; open the screenshots before and after.
6. Download the report and the test cases. Apply the diff only if you want it.

The sample repos contain two bugs on purpose (the lock never opens and a correct password does not reset the count).
After applying a diff, these two commands put them back:

```powershell
git checkout -- samples
```

```powershell
git clean -fd samples
```

A recorded live run and screenshots are in [evidence/08-release](evidence/08-release/).

## Where the output goes

Everything of one run is in `runs/<id>/`: `state.json`, `trace.jsonl`, `console.txt`, `workspace/` (the copy of the
repos), `evidence/` (screenshots), `diff.patch`, `report.docx` and `test-cases.xlsx`.

## Limits and permissions

The model runs with all of its own tools turned off. It only proposes tool calls; this project's code runs them
through two MCP servers (`repo` and `playwright`) after checking permission.

| Action | Permission |
|---|---|
| read, list, search files | allow |
| write a file | allow, only inside the copy and inside the worker's own paths; the approved test file is locked |
| run tests, take screenshots | allow |
| apply the diff to the original repos | ask |
| delete, deploy | deny |

- A run stops after 30 minutes of work; the time spent waiting for your answers does not count. Resuming gives it
  that long again. On the command line `--max-minutes` changes it.
- At most 20 turns per agent. The same call with the same arguments a third time stops the agent.
- The token limit is checked before each call from an estimate, and added up after it. The command line tool cannot
  cap a single call, so one call can go over.
- Model errors are tried 3 times, a badly formed answer is asked again at most twice, permission errors are not
  retried.
- At most 3 workers, no delegation below them, at most 2 hand-backs, two workers never write the same file.
- Code written by the model runs in a copied folder, **not in an operating system sandbox**. Use the sample repos, or
  code you are willing to run.

## Tests

No model calls. The full set takes about 15 minutes.

```powershell
python -m pytest
```

## Evaluation

10 requirements in `evals/cases/`, each with a hidden acceptance test that no agent can read. One run per case and arm.

```powershell
python -m app.eval --arm all
```

This calls the model and used about 1.5 million tokens.

| Arm | Correct | Tokens, 10 cases | of which coding | Coding time |
|---|---|---|---|---|
| one call with every file, no tools | 10/10 | 72,286 | 72,286 | 172 s |
| pipeline with one coding agent | 10/10 | 1,005,097 | 210,056 | 348 s |
| pipeline with orchestrator and workers | 10/10 | 1,221,716 | 426,675 | 468 s |

**The orchestrator was not better.** It was as correct as one agent, used 2.0 times the coding tokens and took 34%
longer to code. The project plan said to drop it if it was not better. It is kept in this version by choice: these
requirements are too small to show what splitting the work can or cannot do, and that has not been measured on larger
ones either.

A single call was also right every time, far cheaper. This evaluation measures only whether the code passes the hidden
tests, not the questions, approval, permissions, trace or screenshots that the pipeline adds.

The hidden tests were written by the AI coding assistant that also helped build the project, not by an independent
person. Two of them were too strict and were corrected after the results had been seen. Details and the original
grades are in [evidence/07-eval](evidence/07-eval/README.md).

## Layout

| Path | Contents |
|---|---|
| `app/` | workflow, agent loop, permissions, trace, MCP servers, web server, evaluation |
| `skills/` | the prompts of analyze-repo, write-spec and write-test-cases |
| `web/` | React interface; `web/dist` is the built page |
| `samples/` | the two repos the assistant works on |
| `evals/cases/` | requirements and hidden tests |
| `tests/` | tests and recorded model answers |
| `evidence/` | proof for each build step |

To change the interface: `npm --prefix web install`, then `npm --prefix web run build`.

## Not in this version

No pull requests, GitHub connection, deployment, sign-in or several users. Only Python and JavaScript repos.
