import os

import pytest

from cicero.idea_log import append_idea_log, list_existing_topics, load_revisit_context, slugify_topic


@pytest.mark.parametrize(("topic", "slug"), [
    ("CAP Theorem: Trade-offs!", "cap-theorem-trade-offs"),
    (" -- ", "untitled-topic"),
    ("Simple 123", "simple-123"),
])
def test_slugification(topic, slug):
    assert slugify_topic(topic) == slug


def test_log_append_list_and_revisit(tmp_path):
    first = "### Core thesis\nOld thesis.\n\n### Hesitation and gap log\nOld hesitation.\n\n### Next session prompts\n- Old prompt."
    second = "### Core thesis\nNew thesis.\n\n### Hesitation and gap log\nNew hesitation.\n\n### Next session prompts\n- New prompt.\n- Other prompt."
    path = append_idea_log(tmp_path, "CAP Theorem", "cap-theorem", "technical", first, "2026-12-01")
    assert path.read_text().startswith("# CAP Theorem\n\n## 2026-12-01 — technical\n")
    append_idea_log(tmp_path, "CAP Theorem", "cap-theorem", "argument", second, "2026-12-07")
    content = path.read_text()
    assert "\n---\n\n## 2026-12-07 — argument\n" in content
    context = load_revisit_context(tmp_path, "cap-theorem")
    assert "New hesitation." in context and "- New prompt." in context and "- Other prompt." in context
    assert "Old hesitation" not in context and "New thesis" not in context
    assert load_revisit_context(tmp_path, "nonexistent") == ""
    fallback = tmp_path / "another-topic.md"
    fallback.write_text("No title\n")
    os.utime(path, (1, 1))
    assert list_existing_topics(tmp_path) == [
        {"slug": "another-topic", "title": "Another Topic", "filename": "another-topic.md"},
        {"slug": "cap-theorem", "title": "CAP Theorem", "filename": "cap-theorem.md"},
    ]


def test_missing_sections_do_not_leak_from_prior_entry(tmp_path):
    append_idea_log(tmp_path, "Topic", "topic", "argument", "### Next session prompts\n- Old", "2026-01-01")
    append_idea_log(tmp_path, "Topic", "topic", "argument", "### Core thesis\nNew", "2026-01-02")
    assert load_revisit_context(tmp_path, "topic") == ""
