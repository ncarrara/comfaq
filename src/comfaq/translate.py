import hashlib
import html
import json
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple, Optional

from comfaq.keywords import URL_RE, KeywordLookup, Segment

GOOGLE_TRANSLATE_URL = "https://translation.googleapis.com/language/translate/v2"
SOURCE_LANGUAGE = "en"
BATCH_SEGMENTS = 100
BATCH_CHARACTERS = 20000
KEYWORD_ATTRIBUTE = "data-k"
URL_ATTRIBUTE = "data-u"


class SourceHtml(NamedTuple):
    """A text as sent to Google. `key` identifies it in the cache: it is built with the keyword ids instead of their terms,
    so a term changing in the lookup reuses the translation (translated_segments puts the current terms back)."""

    html: str
    key: str
    keywords: list[Segment]
    urls: list[str]


def _protected(attribute: str, index: int, text: str) -> str:
    return f'<span translate="no" class="notranslate" {attribute}="{index}">{html.escape(text)}</span>'


def _text_html(text: str, urls: list[str]) -> str:
    parts: list[str] = []
    position = 0
    for match in URL_RE.finditer(text):
        parts.append(html.escape(text[position:match.start()]))
        parts.append(_protected(URL_ATTRIBUTE, len(urls), match.group()))
        urls.append(match.group())
        position = match.end()
    parts.append(html.escape(text[position:]))
    return "".join(parts).replace("\n", "<br>")


def official_term(lookup: KeywordLookup, language: str, segment: Segment) -> str:
    """The keyword in the target language, as Old World Builder names it, else in English: game terms are never machine-translated."""
    assert segment.id is not None
    return lookup.terms[language].get(segment.id, segment.text)


def source_html(lookup: KeywordLookup, language: str, segments: list[Segment]) -> SourceHtml:
    keywords: list[Segment] = []
    urls: list[str] = []
    parts: list[str] = []
    key_parts: list[str] = []
    for segment in segments:
        if segment.url is None:
            text = _text_html(segment.text, urls)
            parts.append(text)
            key_parts.append(text)
            continue
        assert segment.id is not None
        keyword = Segment(text=official_term(lookup, language, segment), url=segment.url, id=segment.id)
        parts.append(_protected(KEYWORD_ATTRIBUTE, len(keywords), keyword.text))
        key_parts.append(_protected(KEYWORD_ATTRIBUTE, len(keywords), segment.id))
        keywords.append(keyword)
    return SourceHtml(html="".join(parts), key=html_hash("".join(key_parts)), keywords=keywords, urls=urls)


class _TranslatedHtmlParser(HTMLParser):
    def __init__(self, keywords: list[Segment], urls: list[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.keywords = keywords
        self.urls = urls
        self.segments: list[Segment] = []
        self.protected: Optional[Segment] = None
        self.seen_keywords: list[int] = []
        self.seen_urls: list[int] = []

    def _append_text(self, text: str) -> None:
        if self.segments and self.segments[-1].url is None:
            self.segments[-1].text += text
        else:
            self.segments.append(Segment(text=text, url=None, id=None))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        attributes = dict(attrs)
        if tag == "br":
            self._append_text("\n")
        elif tag == "span" and attributes.get(KEYWORD_ATTRIBUTE) is not None:
            index = int(attributes[KEYWORD_ATTRIBUTE])
            self.seen_keywords.append(index)
            self.protected = self.keywords[index]
            self.segments.append(self.protected)
        elif tag == "span" and attributes.get(URL_ATTRIBUTE) is not None:
            index = int(attributes[URL_ATTRIBUTE])
            self.seen_urls.append(index)
            self.protected = Segment(text=self.urls[index], url=None, id=None)
            self._append_text(self.urls[index])
        else:
            raise ValueError(f"unexpected <{tag}> in the translation")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self.protected = None

    def handle_data(self, data: str) -> None:
        if self.protected is None:
            self._append_text(data)


def translated_segments(translated_html: str, source: SourceHtml) -> list[Segment]:
    parser = _TranslatedHtmlParser(source.keywords, source.urls)
    parser.feed(translated_html)
    parser.close()
    if sorted(parser.seen_keywords) != list(range(len(source.keywords))) or sorted(parser.seen_urls) != list(range(len(source.urls))):
        raise ValueError(f"the translation lost or duplicated protected keywords: {translated_html}")
    return parser.segments


def html_hash(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _google_translate(api_key: str, language: str, sources: list[str]) -> list[str]:
    body = json.dumps({"q": sources, "source": SOURCE_LANGUAGE, "target": language, "format": "html"}).encode("utf-8")
    request = urllib.request.Request(
        f"{GOOGLE_TRANSLATE_URL}?key={api_key}", data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        translations = json.load(response)["data"]["translations"]
    return [translation["translatedText"] for translation in translations]


def _batches(sources: list[SourceHtml]) -> list[list[SourceHtml]]:
    batches: list[list[SourceHtml]] = [[]]
    for source in sources:
        size = sum(len(queued.html) for queued in batches[-1])
        if batches[-1] and (len(batches[-1]) == BATCH_SEGMENTS or size + len(source.html) > BATCH_CHARACTERS):
            batches.append([])
        batches[-1].append(source)
    return batches


class TranslationCache:
    """Translated HTML by SourceHtml.key: only new or edited texts, or texts whose keywords moved, are sent to Google."""

    def __init__(self, path: Path) -> None:
        self.translations: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
        self.used: dict[str, str] = {}

    def translate(self, api_key: str, language: str, sources: list[SourceHtml]) -> dict[str, str]:
        missing = list({source.key: source for source in sources if source.html and source.key not in self.translations}.values())
        for batch in _batches(missing):
            if batch:
                for source, translated in zip(batch, _google_translate(api_key, language, [source.html for source in batch]), strict=True):
                    self.translations[source.key] = translated
        result = {source.key: self.translations[source.key] if source.html else "" for source in sources}
        self.used |= {key: translated for key, translated in result.items() if translated}
        return result

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(dict(sorted(self.used.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
