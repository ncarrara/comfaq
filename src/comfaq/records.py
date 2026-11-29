import re
import subprocess
from pathlib import Path

from pydantic import BaseModel

from comfaq.entries import QUESTION_HEADING, RULING_HEADING, Entry, load_entries

SECTION_PATTERN = re.compile(r"^## (.+)$", re.MULTILINE)


class EntryRecord(BaseModel):
    """An entry as exported (comfaq.csv, comfaq.<language>.json): its frontmatter, its texts and its git history."""

    id: int
    type: str
    categories: list[str]
    turn_order: str
    rule_references: list[str]
    tags: list[str]
    date: str
    change_log: list[str]
    question: str
    ruling: str


def split_sections(body: str) -> dict[str, str]:
    parts = SECTION_PATTERN.split(body)
    return {title.strip(): content.strip() for title, content in zip(parts[1::2], parts[2::2])}


def git_history(directory: Path) -> list[str]:
    result = subprocess.run(
        ["git", "log", "--date=format:%d.%m.%Y", "--format=%cd %s", "--", "."],
        capture_output=True,
        text=True,
        check=True,
        cwd=directory,
    )
    return result.stdout.splitlines()


def entry_record(entry: Entry) -> EntryRecord:
    sections = split_sections(entry.body)
    history = git_history(entry.directory)
    if not history:
        raise ValueError(f"entry {entry.id} has no git history")
    return EntryRecord(
        id=entry.id,
        type=entry.type,
        categories=entry.categories,
        turn_order=entry.turn_order,
        rule_references=entry.rule_references,
        tags=entry.tags,
        date=history[0].split(" ", 1)[0],
        change_log=list(reversed(history)),
        question=sections[QUESTION_HEADING],
        ruling=sections[RULING_HEADING],
    )


def load_records() -> list[EntryRecord]:
    return [entry_record(entry) for entry in load_entries()]
