"""RAG: quotes the right file and line, and says "not found" instead of inventing. Writes evidence/03-rag/queries.json."""
import json
from pathlib import Path

import pytest

from app import rag, skills
from app.agent import TEXT, Agent, Budget, Toolbox, tool
from app.fake_backend import replay
from app.trace import Trace

ROOT = Path(__file__).resolve().parents[1]
DOCS = rag.corpus(ROOT / "samples")
ANSWERABLE = {
    "thông báo lỗi đăng nhập": "sample-auth-api/docs/security.md",
    "đăng nhập thất bại có cho biết email tồn tại không": "sample-auth-api/docs/security.md",
    "mật khẩu có được ghi vào log không": "sample-auth-api/docs/security.md",
    "test dùng pytest đặt trong thư mục nào": "sample-auth-api/docs/coding.md",
}
UNANSWERABLE = ["thời gian khoá tài khoản", "đặt lại bộ đếm sai", "khoá tài khoản bao lâu",
                "chính sách nghỉ phép của công ty"]


@pytest.fixture(scope="module", autouse=True)
def evidence():
    records = []
    for query in [*ANSWERABLE, *UNANSWERABLE]:
        passages = rag.search(DOCS, query)
        records.append({"query": query, "result": "found" if passages else rag.NOT_FOUND, "passages": [
            {"source": p["source"], "lines": p["lines"], "score": p["score"], "quote": p["text"],
             "matches_source": rag.check_quote(DOCS, p["source"], p["lines"][0], p["text"]) is None}
            for p in passages]})
    folder = ROOT / "evidence" / "03-rag"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "queries.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")


def test_corpus_is_the_project_documents():
    assert sorted(DOCS) == ["sample-auth-api/docs/coding.md", "sample-auth-api/docs/security.md"]


@pytest.mark.parametrize("query,source", ANSWERABLE.items())
def test_finds_the_right_document(query, source):
    passages = rag.search(DOCS, query)
    assert passages and passages[0]["source"] == source


@pytest.mark.parametrize("query", UNANSWERABLE)
def test_says_not_found_instead_of_guessing(query):
    assert rag.search(DOCS, query) == []
    assert rag.render(rag.search(DOCS, query)) == "not found"


def test_every_passage_matches_its_source_lines():
    for source, text in DOCS.items():
        lines = text.split("\n")
        for chunk in rag.chunk_file(source, text):
            first, last = chunk["lines"]
            assert chunk["text"] == "\n".join(lines[first - 1:last])


def test_quote_check():
    security = "sample-auth-api/docs/security.md"
    sentence = "Thông báo đăng nhập thất bại không được cho biết email có tồn tại hay không."
    assert rag.check_quote(DOCS, security, 12, sentence) is None
    assert "does not match" in rag.check_quote(DOCS, security, 11, sentence)  # wrong line
    assert "does not match" in rag.check_quote(DOCS, security, 12, "Khoá tài khoản 15 phút.")  # invented
    assert "no such document" in rag.check_quote(DOCS, "docs/khac.md", 1, sentence)


def test_made_up_citation_is_sent_back_to_the_model(tmp_path):
    """The Spec step's real path: a model that quotes at random gets its answer back."""
    docs, submit = DOCS, tool("submit", "submit", quote=TEXT)

    def check(result):
        error = rag.check_quote(docs, "sample-auth-api/docs/security.md", 12, result["quote"])
        return [error] if error else []

    turns = [{"calls": [{"name": "docs.search", "input": {"query": "thời gian khoá tài khoản"}}]},
             {"calls": [{"name": "submit", "input": {"quote": "Khoá tài khoản 15 phút."}}]},
             {"calls": [{"name": "submit", "input": {"quote": "Thông báo đăng nhập thất bại"}}]}]
    trace = Trace(tmp_path / "trace.jsonl", "t")
    seen = []
    box = Toolbox(None, trace, "spec", tmp_path, ["docs.search"],
                  local={"docs.search": lambda args: seen.append(rag.render(rag.search(docs, args["query"]))) or seen[-1]})
    agent = Agent("spec", replay({"spec": turns}), "s", trace, Budget(100_000), submit=submit, check=check, toolbox=box)
    assert agent.run("task") == {"quote": "Thông báo đăng nhập thất bại"}
    assert seen == ["not found"]
    assert agent.bad_outputs == 1


def test_three_skills_load_only_on_demand():
    assert [s["name"] for s in skills.catalog()] == ["analyze-repo", "write-spec", "write-test-cases"]
    assert all(set(s) == {"name", "description", "description_vi"} for s in skills.catalog())
    for skill in skills.catalog():
        assert skills.load(skill["name"])
