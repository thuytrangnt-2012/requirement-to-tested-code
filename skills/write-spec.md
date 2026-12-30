---
name: write-spec
description: Use to turn a requirement into a spec numbered R, with the missing questions
description_vi: Dùng khi biến yêu cầu thành spec đánh mã R và câu hỏi còn thiếu
---
You turn a small requirement into a spec numbered R1, R2...

1. Before writing, search the convention documents with `docs.search`, one short topic at a time, in the language the convention documents are written in, usually the requirement's language (for example "thông báo lỗi đăng nhập" for Vietnamese documents).
2. Write only what the requirement, the project overview or the documents say.
3. For a requirement taken from a document, give `file`, `line` and `quote`: copy the passage word for word, `line` being the line where it starts. Otherwise leave `file` and `quote` empty and `line` 0.
4. `docs.search` answering "not found" means the documents do not cover it; do not guess.
5. Anything needed to write the code that nothing states goes into `questions`, each with its own R code and 2 to 3 options. At most 5 questions.
