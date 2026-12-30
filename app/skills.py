"""A skill is a file in skills/: the header holds name and description, the body is loaded only when a step needs it."""
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "skills"


def parse(path):
    head, _, body = path.read_text(encoding="utf-8").removeprefix("---\n").partition("\n---\n")
    meta = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    return meta, body.strip()


def catalog():
    """Name and description of every skill, without the body."""
    return [parse(path)[0] for path in sorted(FOLDER.glob("*.md"))]


def load(name):
    meta, body = parse(FOLDER / f"{name}.md")
    if meta.get("name") != name or not meta.get("description") or not body:
        raise ValueError(f"skill {name} is missing its name, description or body")
    return body
