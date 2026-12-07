import re
from pathlib import Path

from cicero.models import Mode


def slugify_topic(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") or "untitled-topic"


def list_existing_topics(idea_log_dir: Path) -> list[dict[str, str]]:
    if not idea_log_dir.exists():
        return []
    files = sorted(idea_log_dir.glob("*.md"), key=lambda path: path.stat().st_mtime, reverse=True)
    topics = []
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else path.stem.replace("-", " ").title()
        topics.append({"slug": path.stem, "title": title, "filename": path.name})
    return topics


def append_idea_log(
    idea_log_dir: Path, topic: str, topic_slug: str, mode: Mode,
    audit_markdown: str, session_date: str,
) -> Path:
    idea_log_dir.mkdir(parents=True, exist_ok=True)
    path = idea_log_dir / f"{topic_slug}.md"
    entry = f"## {session_date} — {mode}\n\n{audit_markdown.strip()}\n"
    if path.exists():
        with path.open("a", encoding="utf-8") as file:
            file.write(f"\n---\n\n{entry}")
    else:
        path.write_text(f"# {topic}\n\n{entry}", encoding="utf-8")
    return path


def load_revisit_context(idea_log_dir: Path, topic_slug: str) -> str:
    path = idea_log_dir / f"{topic_slug}.md"
    if not path.exists():
        return ""
    content = path.read_text(encoding="utf-8")
    entries = re.split(r"(?m)^## \d{4}-\d{2}-\d{2}\b[^\n]*\n", content)
    if len(entries) < 2:
        return ""
    last_entry = entries[-1]
    sections = re.findall(
        r"(?ms)^### (Hesitation and gap log|Next session prompts)\s*\n(.*?)(?=^### |\Z)",
        last_entry,
    )
    return "\n\n".join(
        f"### {heading}\n{body.strip().removesuffix('---').strip()}"
        for heading, body in sections
        if body.strip().removesuffix("---").strip()
    )
