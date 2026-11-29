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


COLUMNS = "first_name,last_name,email,group,joined_on,consent"


class ColumnsError(Exception):
    pass


def read_lines(path: str) -> list[str]:
    # These stop everything: a missing file (FileNotFoundError) and wrong columns (ColumnsError).
    with open(path) as file:
        lines = file.read().splitlines()
    if len(lines) == 0 or lines[0] != COLUMNS:
        raise ColumnsError(path + " has the wrong columns. Its first line must be: " + COLUMNS)
    return lines[1:]


@dataclass
class Problem:
    row: int  # the line in the file: the header is line 1
    field: str
    message: str


@dataclass
class SubscriberReport:
    subscribers: list[Subscriber]  # the good ones
    problems: list[Problem]  # every problem, with its row and field


@dataclass
class ImportResult:
    row: int
    first_name: str
    subscriber: Subscriber | None  # None when the row is rejected
    problems: list[Problem]  # [] when the row is accepted
    reason: str  # every problem as "field - message", joined by "; "; "" when accepted


def check_subscriber(subscriber: Subscriber, run_date: date) -> list[tuple[str, str]]:
    # Our own rules about meaning, as (field, message). The model has already checked the shape.
    problems: list[tuple[str, str]] = []
    if not subscriber.email.endswith("@example.com"):
        problems.append(("email", "must be at @example.com"))
    if subscriber.joined_on > run_date:
        problems.append(("joined_on", "is after the run date"))
    return problems


def rejected(row: int, first_name: str, problems: list[Problem]) -> ImportResult:
    reasons: list[str] = []
    for problem in problems:
        reasons.append(problem.field + " - " + problem.message)
    return ImportResult(row=row, first_name=first_name, subscriber=None, problems=problems, reason="; ".join(reasons))


def check_line(line: str, row: int, run_date: date) -> ImportResult:
    # The only place that sees a raw row. It goes through Subscriber before anything uses it.
    cells = line.split(",")
    if len(cells) != 6:
        return rejected(row, cells[0], [Problem(row=row, field="row", message="has " + str(len(cells)) + " cells, expected 6")])
    values = {
        "first_name": cells[0],
        "last_name": cells[1],
        "email": cells[2].lower(),
        "group": cells[3],
        "joined_on": cells[4],
        "consent": cells[5],
    }
    problems: list[Problem] = []
    try:
        subscriber = Subscriber.model_validate(values)
    except ValidationError as error:
        for problem in error.errors():
            problems.append(Problem(row=row, field=str(problem["loc"][0]), message=problem["msg"]))
        return rejected(row, cells[0], problems)
    for field, message in check_subscriber(subscriber, run_date):
        problems.append(Problem(row=row, field=field, message=message))
    if len(problems) > 0:
        return rejected(row, cells[0], problems)
    return ImportResult(row=row, first_name=cells[0], subscriber=subscriber, problems=[], reason="")


def import_subscribers(path: str, run_date: date, strict: bool = False) -> list[ImportResult]:
    # strict: stop reading at the first rejected row.
    results: list[ImportResult] = []
    row = 1  # the header
    for line in read_lines(path):
        row = row + 1
        result = check_line(line, row, run_date)
        results.append(result)
        if strict and result.subscriber is None:
            break
    return results


def read_subscribers(path: str, run_date: date, strict: bool = False) -> SubscriberReport:
    report = SubscriberReport(subscribers=[], problems=[])
    for result in import_subscribers(path, run_date, strict):
        if result.subscriber is not None:
            report.subscribers.append(result.subscriber)
        report.problems = report.problems + result.problems
    return report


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
