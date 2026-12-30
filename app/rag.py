"""Search the convention documents with BM25 (from r01). Split by heading, keeping file name and line numbers.

Not relevant enough returns nothing ("not found"), and every quote must match the source file word for word.
"""
import math
import re
from collections import Counter
from pathlib import Path

TOP_K = 3
# a passage counts as relevant only if it holds this share of the meaningful words of the question
MIN_COVERAGE = 0.6
STOPWORDS = set("ai bao biết bị cho các có của cách được để đã gì hay hoặc khi không là lâu mà một nào như những "
                "phải ra sau sẽ thế thì trong và với về".split())
NOT_FOUND = "not found"


def read(path):
    return Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")


def corpus(workspace, overview=None):
    """{source name: content}: the documents in each repo's docs/, plus overview.md if there is one."""
    workspace = Path(workspace)
    docs = {p.relative_to(workspace).as_posix(): read(p) for p in sorted(workspace.glob("*/docs/**/*.md"))}
    if overview and Path(overview).exists():
        docs["overview.md"] = read(overview)
    return docs


def chunk_file(source, text):
    """One passage per markdown section. A # inside a code block is not a heading."""
    lines, chunks, heads, block, fenced = text.split("\n"), [], [], [], False

    def flush():
        numbers = [n for n in block if lines[n - 1].strip()]
        if numbers:
            first, last = numbers[0], numbers[-1]
            chunks.append({"source": source, "lines": [first, last], "heading": " > ".join(h for h in heads if h),
                           "text": "\n".join(lines[first - 1:last])})
        block.clear()

    for number, line in enumerate(lines, 1):
        if line.startswith("```"):
            fenced = not fenced
        heading = None if fenced else re.match(r"(#{1,3}) +(.*)", line)
        if heading:
            flush()
            level = len(heading[1])
            heads[:] = (heads + ["", "", ""])[:level - 1] + [heading[2]]
        else:
            block.append(number)
    flush()
    return chunks


def words(text):
    return re.findall(r"\w+", text.lower().replace("_", " "))


def tokens(text):
    """Words and word pairs, because Vietnamese words often have two syllables."""
    found = words(text)
    return found + [f"{a} {b}" for a, b in zip(found, found[1:])]


def bm25_scores(chunks, query):
    docs = [Counter(tokens(c["heading"] + "\n" + c["text"])) for c in chunks]
    average = sum(sum(d.values()) for d in docs) / len(docs)
    query = set(tokens(query))
    seen_in = {t: sum(t in d for d in docs) for t in query}
    return [sum(math.log(1 + (len(docs) - seen_in[t] + 0.5) / (seen_in[t] + 0.5))
                * d[t] * 2.2 / (d[t] + 1.2 * (0.25 + 0.75 * sum(d.values()) / average)) for t in query if d[t])
            for d in docs]


def search(docs, query, k=TOP_K):
    """At most k of the most relevant passages; empty means not found."""
    chunks = [c for source, text in docs.items() for c in chunk_file(source, text)]
    wanted = set(words(query)) - STOPWORDS
    if not chunks or not wanted:
        return []
    scored = []
    for chunk, score in zip(chunks, bm25_scores(chunks, query)):
        coverage = len(wanted & set(words(chunk["heading"] + " " + chunk["text"]))) / len(wanted)
        if coverage >= MIN_COVERAGE:
            scored.append({**chunk, "score": round(score, 2), "coverage": round(coverage, 2)})
    return sorted(scored, key=lambda c: -c["score"])[:k]


def cite(chunk):
    return f"{chunk['source']}:{chunk['lines'][0]}"


def render(passages):
    """Result of the docs.search tool: every line numbered so the model can quote the right place."""
    if not passages:
        return NOT_FOUND
    blocks = []
    for p in passages:
        numbered = "\n".join(f"{n}| {line}" for n, line in enumerate(p["text"].split("\n"), p["lines"][0]))
        blocks.append(f"[{p['source']}] {p['heading']}\n{numbered}")
    return "\n\n".join(blocks)


def check_quote(docs, source, line, quote):
    """What is wrong with a quote, or None if it appears word for word in the file, starting at that line."""
    if source not in docs:
        return f"no such document {source!r}"
    if not str(quote).strip():
        return f"{source}: the quote is missing"
    text, start = docs[source], 0
    while (at := text.find(quote, start)) >= 0:
        if text.count("\n", 0, at) + 1 == int(line):
            return None
        start = at + 1
    return f"the quote does not match {source} line {line}: {quote[:60]!r}"
