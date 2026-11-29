import json
import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict

WORD_RE = re.compile(r"[^\W\d_](?:[\w'’!-]*[\w!])?")
WORD_GAP_RE = re.compile(r" +")
URL_RE = re.compile(r"https?://\S+")


class KeywordLookup(BaseModel):
    """Served by warhammaking at /keyword_lookup (tow_mm/services/keyword_lookup_service.py)."""

    model_config = ConfigDict(extra="forbid")

    max_words: int
    forms: dict[str, tuple[str, str]]
    lowercase_keywords: set[str]
    lowercase_keyword_exclusions: set[str]
    terms: dict[str, dict[str, str]]


class Segment(BaseModel):
    text: str
    url: Optional[str]
    id: Optional[str]


def load_lookup(path: Path) -> KeywordLookup:
    return KeywordLookup.model_validate(json.loads(path.read_text(encoding="utf-8")))


def normalize_candidate(candidate: str) -> str:
    return " ".join(candidate.lower().replace("’", "'").split())


def _connected_words(lookup: KeywordLookup, text: str, words: list[re.Match[str]], index: int) -> int:
    count = 1
    while (
        count < lookup.max_words
        and index + count < len(words)
        and WORD_GAP_RE.fullmatch(text[words[index + count - 1].end():words[index + count].start()])
    ):
        count += 1
    return count


def _is_lowercase_keyword(lookup: KeywordLookup, words: list[re.Match[str]], keyword_id: str) -> bool:
    if keyword_id in lookup.lowercase_keyword_exclusions or not all(word.group()[0].islower() for word in words):
        return False
    return len(words) > 1 or keyword_id in lookup.lowercase_keywords


def _longest_keyword(lookup: KeywordLookup, text: str, words: list[re.Match[str]], index: int) -> Optional[tuple[int, str, str]]:
    capitalized = words[index].group()[0].isupper()
    for count in range(_connected_words(lookup, text, words, index), 0, -1):
        resolved = lookup.forms.get(normalize_candidate(text[words[index].start():words[index + count - 1].end()]))
        if resolved is not None and (capitalized or _is_lowercase_keyword(lookup, words[index:index + count], resolved[0])):
            return count, *resolved
    return None


def _append_text(segments: list[Segment], text: str) -> None:
    if not text:
        return
    if segments and segments[-1].url is None:
        segments[-1].text += text
    else:
        segments.append(Segment(text=text, url=None, id=None))


def _scan(lookup: KeywordLookup, text: str, segments: list[Segment]) -> None:
    words = list(WORD_RE.finditer(text))
    position = 0
    index = 0
    while index < len(words):
        keyword = _longest_keyword(lookup, text, words, index)
        if keyword is None:
            index += 1
            continue
        count, keyword_id, url = keyword
        start, end = words[index].start(), words[index + count - 1].end()
        _append_text(segments, text[position:start])
        segments.append(Segment(text=text[start:end], url=url, id=keyword_id))
        position = end
        index += count
    _append_text(segments, text[position:])


def keyword_segments(lookup: KeywordLookup, text: str) -> list[Segment]:
    segments: list[Segment] = []
    position = 0
    for url_match in URL_RE.finditer(text):
        _scan(lookup, text[position:url_match.start()], segments)
        _append_text(segments, url_match.group())
        position = url_match.end()
    _scan(lookup, text[position:], segments)
    return segments


def dump_segments(segments: list[Segment]) -> str:
    return json.dumps([segment.model_dump() for segment in segments], ensure_ascii=False)
