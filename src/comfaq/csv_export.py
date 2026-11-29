import csv
from pathlib import Path

from comfaq.records import EntryRecord, load_records

COLUMNS = ["ID", "Type", "Turn Order", "Category", "Question", "Ruling", "Date", "Referenced Rules", "Change Log", "Tags"]


def to_row(record: EntryRecord) -> dict[str, str]:
    return {
        "ID": str(record.id),
        "Type": record.type,
        "Turn Order": record.turn_order,
        "Category": ", ".join(record.categories),
        "Question": record.question,
        "Ruling": record.ruling,
        "Date": record.date,
        "Referenced Rules": "\n".join(record.rule_references),
        "Change Log": "\n".join(record.change_log),
        "Tags": ", ".join(record.tags),
    }


def build_csv(output: Path) -> None:
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(to_row(record) for record in load_records())
