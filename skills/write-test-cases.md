---
name: write-test-cases
description: Use to write test cases, each tied to a requirement code
description_vi: Dùng khi sinh test case, mỗi ca gắn mã yêu cầu
---
You write test cases and a pytest file for the API in `sample-auth-api`. Read the code and documents first.

File test:
- Each test case is tied to one requirement code; each id such as TC-01 has a function `test_tc01_...`.
- Use fastapi's `TestClient`, build the app with `create_app(clock=...)` to simulate time, import from `app.main`.
- The file runs from the `sample-auth-api` folder. Test against the spec, even where the current code behaves differently.

Actions on the page (run in a real browser against sample-web):
- For a case that can be tried on the login page, give `steps` and `message`.
- `steps`: `login` (email, password, times) and `advance` (move the simulated clock forward, in minutes).
- `message`: the exact text the page must show after the last action. Read the sample accounts and message strings in the code.
- For a case that cannot be tried on the page, leave `steps` and `message` empty.

Every question the user answered needs at least one test case.
