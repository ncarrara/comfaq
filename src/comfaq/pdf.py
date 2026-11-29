import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from jinja2 import Environment, PackageLoader
from markdown_it import MarkdownIt
from pydantic import BaseModel, ConfigDict
from weasyprint import CSS, HTML

from comfaq.entries import ENTRIES_DIR, Entry, format_sections, load_entries
from comfaq.json_export import load_linked_entries
from comfaq.keywords import Segment

TEMPLATES_DIR = Path(__file__).parent / "templates"
HEADING_SHIFT = 1
# Same site as owbUrl in warhammaking's v2/src/army_list/armyListLinks.ts.
RULES_SITE_URL = "https://tow.whfb.app/"
MARKDOWN_SPECIAL_RE = re.compile(r"([\\`*_\[\]])")


class Labels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    branch: str
    generated_on: str
    contents: str
    references: str
    question: str
    ruling: str
    notice: str
    type_labels: dict[str, str]


LABELS = {
    "en": Labels(
        title="Community FAQ",
        branch="Branch",
        generated_on="Generated on",
        contents="Contents",
        references="References",
        question="Question",
        ruling="Ruling",
        notice="",
        type_labels={"faq": "Comfaq", "clarification": "Clarification", "gw_faq": "GW FAQ"},
    ),
    "fr": Labels(
        title="FAQ communautaire",
        branch="Branche",
        generated_on="Générée le",
        contents="Sommaire",
        references="Références",
        question="Question",
        ruling="Décision",
        notice="Traduction automatique : en cas de doute, la version anglaise fait foi.",
        type_labels={"faq": "Comfaq", "clarification": "Clarification", "gw_faq": "FAQ GW"},
    ),
}


def render_markdown(markdown: MarkdownIt, entry: Entry, body: str) -> str:
    tokens = markdown.parse(body)
    for token in tokens:
        if token.type in ("heading_open", "heading_close"):
            token.tag = f"h{min(int(token.tag[1:]) + HEADING_SHIFT, 6)}"
        for child in token.children or []:
            src = child.attrGet("src")
            if child.type == "image" and isinstance(src, str) and "://" not in src:
                child.attrSet("src", f"{entry.directory.name}/{src}")
    return markdown.renderer.render(tokens, markdown.options, {})


def group_by_category(entries: list[Entry]) -> dict[str, list[Entry]]:
    categories: defaultdict[str, list[Entry]] = defaultdict(list)
    for entry in entries:
        for category in entry.categories:
            categories[category].append(entry)
    return dict(sorted(categories.items()))


def tagged_entries(tag: str) -> list[Entry]:
    entries = [entry for entry in load_entries() if tag in entry.tags]
    if not entries:
        raise ValueError(f"no entries tagged {tag!r}")
    return entries


def markdown_link(text: str, url: str) -> str:
    return f"[{MARKDOWN_SPECIAL_RE.sub(r"\\\1", text)}]({url})"


def linked_markdown(segments: list[Segment]) -> str:
    return "".join(segment.text if segment.url is None else markdown_link(segment.text, RULES_SITE_URL + segment.url) for segment in segments)


def linked_bodies(labels: Labels, linked_json: Path) -> dict[int, str]:
    return {
        entry.id: format_sections(labels.question, linked_markdown(entry.question), labels.ruling, linked_markdown(entry.ruling))
        for entry in load_linked_entries(linked_json)
    }


def build_pdf(output: Path, branch: str, language: str, linked_json: Path) -> None:
    labels = LABELS[language]
    render_pdf(output, branch, load_entries(), linked_bodies(labels, linked_json), "", labels, language)


def build_tag_pdf(output: Path, branch: str, tag: str, language: str, linked_json: Path) -> None:
    labels = LABELS[language]
    render_pdf(output, branch, tagged_entries(tag), linked_bodies(labels, linked_json), tag.capitalize(), labels, language)


def render_pdf(output: Path, branch: str, entries: list[Entry], bodies: dict[int, str], subtitle: str, labels: Labels, language: str) -> None:
    markdown = MarkdownIt("commonmark")
    environment = Environment(loader=PackageLoader("comfaq"), autoescape=True)
    html = environment.get_template("faq.html").render(
        categories=group_by_category(entries),
        bodies={entry.id: render_markdown(markdown, entry, bodies[entry.id]) for entry in entries},
        generated_on=date.today().isoformat(),
        branch=branch,
        subtitle=subtitle,
        labels=labels,
        language=language,
    )
    HTML(string=html, base_url=str(ENTRIES_DIR)).write_pdf(output, stylesheets=[CSS(filename=TEMPLATES_DIR / "faq.css")])
