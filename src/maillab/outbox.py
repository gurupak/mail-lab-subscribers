import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from maillab.issue import Issue
from maillab.subscribers import Subscriber

COMPANY_ADDRESS = "12 Leaf Lane, Portland, OR 97201"
UNSUBSCRIBE_URL = "https://procarma.example/unsubscribe"


@dataclass
class Entry:
    to: str
    subject: str
    text: str


@dataclass
class Plan:
    run_date: date
    entries: list[Entry]


def fill(text: str, subscriber: Subscriber) -> str:
    # Every placeholder an issue may use, filled for one subscriber.
    text = text.replace("{{first_name}}", subscriber.first_name)
    text = text.replace("{{company_address}}", COMPANY_ADDRESS)
    text = text.replace("{{unsubscribe_url}}", UNSUBSCRIBE_URL)
    return text


def make_plan(issue: Issue, subscribers: list[Subscriber], run_date: date) -> Plan:
    subject = issue.subject or ""  # the check has already made sure there is a subject
    entries: list[Entry] = []
    for subscriber in subscribers:
        entries.append(
            Entry(to=subscriber.email, subject=fill(subject, subscriber), text=fill(issue.body.strip(), subscriber))
        )
    return Plan(run_date=run_date, entries=entries)


def write_plan(plan: Plan, path: Path) -> None:
    entries: list[dict[str, str]] = []
    for entry in plan.entries:
        entries.append({"to": entry.to, "subject": entry.subject, "text": entry.text})
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"run_date": str(plan.run_date), "entries": entries}, indent=2) + "\n")
