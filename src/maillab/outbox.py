import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, EmailStr, Field, ValidationError

from maillab.issue import Issue
from maillab.subscribers import Subscriber

COMPANY_ADDRESS = "12 Leaf Lane, Portland, OR 97201"
UNSUBSCRIBE_URL = "https://procarma.example/unsubscribe"


class Entry(BaseModel):
    to: EmailStr
    subject: str = Field(min_length=1, max_length=50)
    text: str


class Plan(BaseModel):
    run_date: date
    entries: list[Entry]


@dataclass
class PlanReport:
    plan: Plan | None  # None when the model refused the plan
    problems: list[str]  # every problem, as "entry N, field - message"


def fill(text: str, first_name: str) -> str:
    # Every placeholder an issue may use, filled for one reader.
    text = text.replace("{{first_name}}", first_name)
    text = text.replace("{{company_address}}", COMPANY_ADDRESS)
    text = text.replace("{{unsubscribe_url}}", UNSUBSCRIBE_URL)
    return text


def make_plan(issue: Issue, subscribers: list[Subscriber], run_date: date) -> Plan:
    subject = issue.subject or ""  # the check has already made sure there is a subject
    entries: list[Entry] = []
    for subscriber in subscribers:
        entries.append(
            Entry(to=subscriber.email, subject=fill(subject, subscriber.first_name), text=fill(issue.body.strip(), subscriber.first_name))
        )
    return Plan(run_date=run_date, entries=entries)


def write_plan(plan: Plan, path: Path) -> None:
    entries: list[dict[str, str]] = []
    for entry in plan.entries:
        entries.append({"to": entry.to, "subject": entry.subject, "text": entry.text})
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"run_date": str(plan.run_date), "entries": entries}, indent=2) + "\n")


def where(loc: tuple[int | str, ...]) -> str:
    # ("entries", 0, "subject") -> "entry 1, subject"; ("run_date",) -> "run_date"
    if len(loc) >= 3 and loc[0] == "entries":
        return "entry " + str(int(loc[1]) + 1) + ", " + str(loc[2])
    if len(loc) == 0:
        return "plan"
    parts: list[str] = []
    for part in loc:
        parts.append(str(part))
    return ".".join(parts)


def check_plan(plan: Plan) -> list[str]:
    # Our own rules about meaning. The model has already checked the shape.
    problems: list[str] = []
    number = 0
    for entry in plan.entries:
        number = number + 1
        if not entry.to.endswith("@example.com"):
            problems.append("entry " + str(number) + ", to - must be at @example.com")
        if "{{" in entry.subject:
            problems.append("entry " + str(number) + ", subject - has a placeholder left")
        if "{{" in entry.text:
            problems.append("entry " + str(number) + ", text - has a placeholder left")
    return problems


def read_plan(path: Path) -> PlanReport:
    # Text that is not JSON raises json.JSONDecodeError: that stops everything.
    data = json.loads(path.read_text())
    try:
        plan = Plan.model_validate(data)
    except ValidationError as error:
        problems: list[str] = []
        for problem in error.errors():
            problems.append(where(problem["loc"]) + " - " + problem["msg"])
        return PlanReport(plan=None, problems=problems)
    return PlanReport(plan=plan, problems=check_plan(plan))
