import json
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from comfaq.keywords import KeywordLookup, Segment, keyword_segments
from comfaq.records import EntryRecord, load_records
from comfaq.translate import SourceHtml, TranslationCache, source_html, translated_segments


class LinkedEntry(BaseModel):
    """An entry of comfaq.<language>.json: its texts as keyword segments (read by warhammaking's event_sync.py)."""

    id: int
    type: str
    categories: list[str]
    turn_order: str
    rule_references: list[str]
    tags: list[str]
    date: str
    change_log: list[str]
    question: list[Segment]
    ruling: list[Segment]


LINKED_ENTRIES_ADAPTER: TypeAdapter[list[LinkedEntry]] = TypeAdapter(list[LinkedEntry])


def linked_entry(record: EntryRecord, question: list[Segment], ruling: list[Segment]) -> LinkedEntry:
    return LinkedEntry(**(record.model_dump() | {"question": question, "ruling": ruling}))


def linked_entries(lookup: KeywordLookup) -> list[LinkedEntry]:
    return [
        linked_entry(record, keyword_segments(lookup, record.question), keyword_segments(lookup, record.ruling))
        for record in load_records()
    ]


def load_linked_entries(path: Path) -> list[LinkedEntry]:
    return LINKED_ENTRIES_ADAPTER.validate_json(path.read_bytes())


def write_linked_entries(output: Path, entries: list[LinkedEntry]) -> None:
    output.write_text(json.dumps([entry.model_dump() for entry in entries], ensure_ascii=False) + "\n", encoding="utf-8")


def build_linked_json(output: Path, lookup: KeywordLookup) -> None:
    write_linked_entries(output, linked_entries(lookup))


def build_translated_json(output: Path, lookup: KeywordLookup, language: str, api_key: str, cache_input: Path, cache_output: Path) -> None:
    entries = linked_entries(lookup)
    sources: list[tuple[SourceHtml, SourceHtml]] = [
        (source_html(lookup, language, entry.question), source_html(lookup, language, entry.ruling)) for entry in entries
    ]
    cache = TranslationCache(cache_input)
    translations = cache.translate(api_key, language, [source for pair in sources for source in pair])
    translated = [
        entry.model_copy(update={
            "question": translated_segments(translations[question.key], question),
            "ruling": translated_segments(translations[ruling.key], ruling),
        })
        for entry, (question, ruling) in zip(entries, sources, strict=True)
    ]
    write_linked_entries(output, translated)
    cache.write(cache_output)
