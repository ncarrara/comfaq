from pathlib import Path
from typing import Annotated

import typer

from comfaq.changelog import build_changelog, build_history
from comfaq.csv_export import build_csv, build_linked_csv, build_translated_csv
from comfaq.discord import send_discord
from comfaq.import_gsheet import import_entries
from comfaq.import_gw_faq import import_gw_faq
from comfaq.keywords import load_lookup
from comfaq.pdf import build_pdf, build_tag_pdf, build_translated_pdf, build_translated_tag_pdf
from comfaq.tags import add_tag

app = typer.Typer()


@app.command("import-gsheet")
def import_gsheet_command() -> None:
    import_entries()


@app.command("import-gw-faq")
def import_gw_faq_command() -> None:
    import_gw_faq()


@app.command("add-tag")
def add_tag_command(tag: str, ids_file: Path) -> None:
    add_tag(tag, ids_file)


@app.command()
def pdf(output: Path, branch: Annotated[str, typer.Option()]) -> None:
    build_pdf(output, branch)


@app.command("tag-pdf")
def tag_pdf(output: Path, branch: Annotated[str, typer.Option()], tag: Annotated[str, typer.Option()]) -> None:
    build_tag_pdf(output, branch, tag)


@app.command("translated-pdf")
def translated_pdf(
    output: Path,
    branch: Annotated[str, typer.Option()],
    language: Annotated[str, typer.Option()],
    translations: Annotated[Path, typer.Option()],
) -> None:
    build_translated_pdf(output, branch, language, translations)


@app.command("translated-tag-pdf")
def translated_tag_pdf(
    output: Path,
    branch: Annotated[str, typer.Option()],
    tag: Annotated[str, typer.Option()],
    language: Annotated[str, typer.Option()],
    translations: Annotated[Path, typer.Option()],
) -> None:
    build_translated_tag_pdf(output, branch, tag, language, translations)


@app.command("csv")
def csv_command(output: Path) -> None:
    build_csv(output)


@app.command("linked-csv")
def linked_csv_command(output: Path, keywords: Annotated[Path, typer.Option()]) -> None:
    build_linked_csv(output, load_lookup(keywords))


@app.command("translate")
def translate_command(
    output: Path,
    keywords: Annotated[Path, typer.Option()],
    language: Annotated[str, typer.Option()],
    api_key: Annotated[str, typer.Option(envvar="GOOGLE_TRANSLATE_API_KEY")],
    cache_input: Annotated[Path, typer.Option()],
    cache_output: Annotated[Path, typer.Option()],
) -> None:
    build_translated_csv(output, load_lookup(keywords), language, api_key, cache_input, cache_output)


@app.command()
def changelog(output: Path, limit: Annotated[int, typer.Option()]) -> None:
    build_changelog(output, limit)


@app.command()
def history(output: Path) -> None:
    build_history(output)


@app.command()
def discord(
    bot_token: Annotated[str, typer.Option(envvar="DISCORD_BOT_TOKEN")],
    before: Annotated[str, typer.Option()],
    after: Annotated[str, typer.Option()],
    branch: Annotated[str, typer.Option()],
    sheet: Annotated[str, typer.Option()],
    repo: Annotated[str, typer.Option()],
    site_url: Annotated[str, typer.Option()],
) -> None:
    send_discord(bot_token, before, after, branch, sheet, repo, site_url)
