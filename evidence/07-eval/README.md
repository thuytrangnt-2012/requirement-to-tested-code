# Step 7 evidence: evaluation

10 cases in `evals/cases/`, three arms, real model (claude CLI, subscription), one run per case and arm.

| Arm | Correct | Tokens, 10 cases | of which coding (after step 4) | Coding time |
|---|---|---|---|---|
| single (pipeline, one coding agent) | 10/10 | 1,005,097 | 210,056 | 348 s |
| orchestrator (pipeline, parallel workers) | 10/10 | 1,221,716 | 426,675 | 468 s |
| oneshot (one call, no tools, no steps) | 10/10 | 72,286 | 72,286 | 172 s |

## What the numbers say
- **The orchestrator was not more correct than one agent.** Both got 10/10.
- **It cost more:** 2.0 times the coding tokens (+22% per whole run) and 34% more coding time.
- It used two parallel workers in 6 cases and one worker in 4. It never had to hand work back, so its retry path
  was not exercised.
- `oneshot` got everything right with about 1/14 of the tokens. On requirements this small, these results do not show
  that the pipeline makes the code more correct. What it adds (questions, approved tests, permissions, trace,
  screenshots) is not measured by this evaluation.
- **These cases are too easy to rank the arms on correctness.** All 30 runs passed, so a difference could not show.

| Case | What it asks | Hidden tests | single | orchestrator | oneshot |
|---|---|---|---|---|---|
| 01-lockout | lock after 5 wrong passwords | 6 | 93,757 | 140,615 | 6,251 |
| 02-email-case | ignore case and spaces in the email | 10 | 87,919 | 121,675 | 6,501 |
| 03-longer-locks | each lock longer than the last | 8 | 96,568 | 105,581 | 6,695 |
| 04-tries-left | show tries left without leaking accounts | 7 | 119,413 | 144,101 | 7,730 |
| 05-sessions | token, /me, /logout, expiry | 7 | 94,694 | 119,095 | 8,062 |
| 06-too-fast | 3 tries per minute per email | 7 | 94,809 | 104,209 | 7,365 |
| 07-change-password | change password, counts toward the lock | 6 | 101,437 | 112,111 | 7,072 |
| 08-last-login | last login and failures since | 7 | 115,469 | 138,962 | 7,613 |
| 09-one-address | block one IP after 10 failures | 8 | 100,382 | 123,943 | 8,105 |
| 10-admin-unlock | admin unlock with a key | 4 | 100,649 | 111,424 | 6,892 |

The last three columns are tokens per arm. Every entry passed all of its hidden tests. Real spend was about 1.5
million tokens, because `single` and `orchestrator` pay steps 0-4 only once.

## Corrections made after seeing results
Twice the hidden test was wrong, not the code. Both times the code already produced was graded again with no new model
call.

1. **Cases 01 and 02** (`results-first-grading.csv`, 4/6 on case 01 for all arms): the test required status 423 for a
   locked account, which neither the request nor the notes say. It now accepts 401 or 423.
2. **Case 08** (`results-before-page-fix.csv`, `oneshot` 5/7): the arm put the new line in its own element under the
   message, and the test read only the message element. The requirement only says "under the message", so the grader
   now looks at all the text on the page for checks of the `contains`/`excludes` kind.

Also, the first run of cases 05-10 hit the 5-hour usage limit and was recorded as wrong answers (`console-hard.txt`).
Those 18 rows were removed and the cases run again. A failed model call now stops the evaluation and records nothing.

## How the arms are compared
- `single` and `orchestrator` share steps 0-4 (repo analysis, spec, approved tests), so only the coding differs. Both
  stop after step 6: review and export change no code, and their tokens are not counted.
- `tokens` is what that arm would cost on its own (shared steps included); `coding_tokens` is the part after step 4.
- `oneshot` is one model call with the requirement, the notes and every file, no tools. PLAN.md does not define it.
- No person answers during the run: the tests are approved automatically, the diff is never applied, and every
  clarifying question gets the case notes. When the notes do not cover a question, the model's **first option** is
  taken, so the order of its options can decide the behaviour. `oneshot` cannot ask, so it gets the notes up front.

## Limits of these numbers
- The hidden tests were written by the coding assistant that also built the pipeline, **not by a person** as PLAN.md
  asks. The agents never see them, but they are not an independent judgement until someone reviews them.
- Cases 01 and 02 leave details to the notes, so they need a question. Cases 03-10 state everything in the request,
  which suits `oneshot`. Their hidden tests were checked against a throwaway reference solution before any token was
  spent.
- One run per case, so token and time figures will vary between runs.
- All cases change the login of the same two small repos.

## Files
`results.csv` (final), the two `results-*.csv` above, run logs `console.txt` (01-02), `console-hard.txt` (03-04),
`console-hard-rerun.txt` (05-10), `console-regrade.txt` (last regrading), `pytest.txt`, and per case and arm the trace,
diff and hidden-test outcome.
