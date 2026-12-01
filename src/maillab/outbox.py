import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, EmailStr, Field, ValidationError

from maillab.issue import Issue
from maillab.subscribers import Subscriber

COMPANY_ADDRESS = "12 Leaf Lane, Portland, OR 97201"
UNSUBSCRIBE_URL = "https://procarma.example/unsubscribe"
NO_ANSWER = 0  # the status we write when the server never answered


class Entry(BaseModel):
    to: EmailStr
    subject: str = Field(min_length=1, max_length=50)
    text: str


class Plan(BaseModel):
    run_date: date
    entries: list[Entry]


class SentEmail(BaseModel):
    id: str  # "" when the server refused it
    recipient: EmailStr
    status: int  # the status code of the server's last answer, or NO_ANSWER
    tries: int  # how many tries it took: 1 when the first was enough


class SentLog(BaseModel):
    emails: list[SentEmail]


@dataclass
class SentLogReport:
    log: SentLog | None  # None when the model refused outbox/sent.json
    problems: list[str]  # every problem, as "email N, field - message"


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
    # ("entries", 0, "subject") -> "entry 1, subject"; ("emails", 2, "status") -> "email 3, status"; ("run_date",) -> "run_date"
    if len(loc) >= 3 and loc[0] == "entries":
        return "entry " + str(int(loc[1]) + 1) + ", " + str(loc[2])
    if len(loc) >= 3 and loc[0] == "emails":
        return "email " + str(int(loc[1]) + 1) + ", " + str(loc[2])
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


def write_sent_log(log: SentLog, path: Path) -> None:
    emails: list[dict[str, str | int]] = []
    for email in log.emails:
        emails.append({"id": email.id, "recipient": email.recipient, "status": email.status, "tries": email.tries})
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"emails": emails}, indent=2) + "\n")


def read_sent_log(path: Path) -> SentLogReport:
    # A file we wrote is outside data once it's on disk: it goes back through SentLog.
    # Text that is not JSON raises json.JSONDecodeError: that stops everything.
    data = json.loads(path.read_text())
    try:
        log = SentLog.model_validate(data)
    except ValidationError as error:
        problems: list[str] = []
        for problem in error.errors():
            problems.append(where(problem["loc"]) + " - " + problem["msg"])
        return SentLogReport(log=None, problems=problems)
    return SentLogReport(log=log, problems=[])


def took_it(status: int) -> bool:
    # The server took the email: it answered, and below 400.
    return status != NO_ANSWER and status < 400


def failed_sends(log: SentLog) -> list[SentEmail]:
    # Every email the server did not take: no answer, or status 400 and above.
    failed: list[SentEmail] = []
    for email in log.emails:
        if not took_it(email.status):
            failed.append(email)
    return failed


def retried_sends(log: SentLog) -> list[SentEmail]:
    # Every email the server took, but not on the first try.
    retried: list[SentEmail] = []
    for email in log.emails:
        if took_it(email.status) and email.tries > 1:
            retried.append(email)
    return retried


def unknown_recipients(log: SentLog, subscribers: list[Subscriber]) -> list[str]:
    # A recipient who is not a subscriber has no group, so it can't be counted. We don't guess one.
    addresses: list[str] = []
    for subscriber in subscribers:
        addresses.append(subscriber.email)
    problems: list[str] = []
    number = 0
    for email in log.emails:
        number = number + 1
        if email.recipient not in addresses:
            problems.append("email " + str(number) + ", recipient - " + email.recipient + " is not a subscriber")
    return problems


def count_sent_groups(log: SentLog, subscribers: list[Subscriber]) -> dict[str, int]:
    # How many emails each group got: only the ones the server took.
    # Every subscriber's group starts at 0, so a group that got nothing still shows.
    group_of: dict[str, str] = {}
    groups: dict[str, int] = {}
    for subscriber in subscribers:
        group_of[subscriber.email] = subscriber.group
        groups[subscriber.group] = 0
    for email in log.emails:
        if took_it(email.status) and email.recipient in group_of:
            group = group_of[email.recipient]
            groups[group] = groups.get(group, 0) + 1
    return groups
