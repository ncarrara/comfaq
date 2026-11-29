import csv
import re
import subprocess
from pathlib import Path

from comfaq.entries import Entry, load_entries
from comfaq.keywords import KeywordLookup, Segment, dump_segments, keyword_segments
from comfaq.translate import TranslationCache, source_html, translated_segments

SECTION_PATTERN = re.compile(r"^## (.+)$", re.MULTILINE)
COLUMNS = ["ID", "Type", "Turn Order", "Category", "Question", "Ruling", "Date", "Referenced Rules", "Change Log", "Tags"]
TEXT_COLUMNS = ["Question", "Ruling"]
SEGMENTS_SUFFIX = " Segments"
SEGMENTED_COLUMNS = COLUMNS + [column + SEGMENTS_SUFFIX for column in TEXT_COLUMNS]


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


def to_row(entry: Entry) -> dict[str, str]:
    sections = split_sections(entry.body)
    history = git_history(entry.directory)
    if not history:
        raise ValueError(f"entry {entry.id} has no git history")
    return {
        "ID": str(entry.id),
        "Type": entry.type,
        "Turn Order": entry.turn_order,
        "Category": ", ".join(entry.categories),
        "Question": sections["Question"],
        "Ruling": sections["Ruling"],
        "Date": history[0].split(" ", 1)[0],
        "Referenced Rules": "\n".join(entry.rule_references),
        "Change Log": "\n".join(reversed(history)),
        "Tags": ", ".join(entry.tags),
    }


def _write_rows(output: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _with_segments(row: dict[str, str], segments: dict[str, list[Segment]]) -> dict[str, str]:
    texts = {column: "".join(segment.text for segment in segments[column]) for column in TEXT_COLUMNS}
    return row | texts | {column + SEGMENTS_SUFFIX: dump_segments(segments[column]) for column in TEXT_COLUMNS}


def _segmented_rows(lookup: KeywordLookup) -> list[tuple[dict[str, str], dict[str, list[Segment]]]]:
    rows = [to_row(entry) for entry in load_entries()]
    return [(row, {column: keyword_segments(lookup, row[column]) for column in TEXT_COLUMNS}) for row in rows]


def build_csv(output: Path) -> None:
    _write_rows(output, COLUMNS, [to_row(entry) for entry in load_entries()])


def build_linked_csv(output: Path, lookup: KeywordLookup) -> None:
    _write_rows(output, SEGMENTED_COLUMNS, [_with_segments(row, segments) for row, segments in _segmented_rows(lookup)])


def build_translated_csv(output: Path, lookup: KeywordLookup, language: str, api_key: str, cache_input: Path, cache_output: Path) -> None:
    rows = _segmented_rows(lookup)
    sources = [{column: source_html(lookup, language, segments[column]) for column in TEXT_COLUMNS} for _, segments in rows]
    cache = TranslationCache(cache_input)
    translations = cache.translate(api_key, language, [source.html for row_sources in sources for source in row_sources.values()])
    translated_rows = [
        _with_segments(row, {column: translated_segments(translations[source.html], source) for column, source in row_sources.items()})
        for (row, _), row_sources in zip(rows, sources, strict=True)
    ]
    _write_rows(output, SEGMENTED_COLUMNS, translated_rows)
    cache.write(cache_output)
