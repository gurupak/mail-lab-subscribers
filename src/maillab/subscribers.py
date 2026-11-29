from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, ValidationError


class Subscriber(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    group: Literal["tea-curious", "gift-buyers", "daily-drinkers"]
    joined_on: date
    consent: str = Field(min_length=1)

    def full_name(self) -> str:
        return self.first_name + " " + self.last_name


def read_rows(path: str) -> list[dict[str, str]]:
    # The only place that sees raw rows. Every row goes through Subscriber before use.
    with open(path) as file:
        text = file.read()
    lines = text.splitlines()
    header = lines[0]
    rows: list[dict[str, str]] = []
    for line in lines:
        if line != header:
            cells = line.split(",")
            rows.append(
                {
                    "first_name": cells[0],
                    "last_name": cells[1],
                    "email": cells[2].lower(),
                    "group": cells[3],
                    "joined_on": cells[4],
                    "consent": cells[5],
                }
            )
    return rows


@dataclass
class Problem:
    row: int  # the line in the file: the header is line 1
    field: str
    message: str


@dataclass
class SubscriberReport:
    subscribers: list[Subscriber]  # the good ones
    problems: list[Problem]  # every problem, with its row and field


def read_subscribers(path: str, run_date: date) -> SubscriberReport:
    # stub: still stops at the first bad row, and collects no problems
    subscribers: list[Subscriber] = []
    for row in read_rows(path):
        subscribers.append(Subscriber.model_validate(row))
    return SubscriberReport(subscribers=subscribers, problems=[])


@dataclass
class ImportResult:
    first_name: str
    subscriber: Subscriber | None  # None when the row is rejected
    reason: str  # "" when the row is accepted


def check_subscriber(subscriber: Subscriber, run_date: date) -> list[str]:
    # Our own rules about meaning. The model has already checked the shape.
    problems: list[str] = []
    if not subscriber.email.endswith("@example.com"):
        problems.append("email - must be at @example.com")
    if subscriber.joined_on > run_date:
        problems.append("joined_on - is after the run date")
    return problems


def import_subscribers(path: str, run_date: date) -> list[ImportResult]:
    results: list[ImportResult] = []
    for row in read_rows(path):
        try:
            subscriber = Subscriber.model_validate(row)
            problems = check_subscriber(subscriber, run_date)
            if len(problems) == 0:
                results.append(ImportResult(first_name=row["first_name"], subscriber=subscriber, reason=""))
            else:
                results.append(ImportResult(first_name=row["first_name"], subscriber=None, reason="; ".join(problems)))
        except ValidationError as error:
            reasons: list[str] = []
            for problem in error.errors():
                reasons.append(str(problem["loc"][0]) + " - " + problem["msg"])
            results.append(ImportResult(first_name=row["first_name"], subscriber=None, reason="; ".join(reasons)))
    return results


def count_total(subscribers: list[Subscriber]) -> int:
    return len(subscribers)


def count_groups(subscribers: list[Subscriber]) -> dict[str, int]:
    groups: dict[str, int] = {}
    for subscriber in subscribers:
        groups[subscriber.group] = groups.get(subscriber.group, 0) + 1
    return groups


def count_since(subscribers: list[Subscriber], run_date: date, days: int) -> int:
    start = run_date - timedelta(days=days)
    count = 0
    for subscriber in subscribers:
        if start <= subscriber.joined_on and subscriber.joined_on <= run_date:
            count = count + 1
    return count
