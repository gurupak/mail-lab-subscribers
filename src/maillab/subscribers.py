from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class Subscriber:
    first_name: str
    last_name: str
    email: str
    group: str
    joined_on: date
    consent: str

    def full_name(self) -> str:
        return self.first_name + " " + self.last_name


def read_subscribers(path: str) -> list[Subscriber]:
    with open(path) as file:
        text = file.read()
    lines = text.splitlines()
    header = lines[0]
    subscribers: list[Subscriber] = []
    for line in lines:
        if line != header:
            cells = line.split(",")
            subscribers.append(
                Subscriber(
                    first_name=cells[0],
                    last_name=cells[1],
                    email=cells[2],
                    group=cells[3],
                    joined_on=date.fromisoformat(cells[4]),
                    consent=cells[5],
                )
            )
    return subscribers


@dataclass
class ImportResult:
    first_name: str
    subscriber: Subscriber | None  # None when the row is rejected
    reason: str  # "" when the row is accepted


def import_subscribers(path: str) -> list[ImportResult]:
    return []  # stub: not written yet


def count_total(path: str) -> int:
    return len(read_subscribers(path))


def count_groups(path: str) -> dict[str, int]:
    groups: dict[str, int] = {}
    for subscriber in read_subscribers(path):
        groups[subscriber.group] = groups.get(subscriber.group, 0) + 1
    return groups


def count_since(path: str, run_date: date, days: int) -> int:
    start = run_date - timedelta(days=days)
    count = 0
    for subscriber in read_subscribers(path):
        if start <= subscriber.joined_on and subscriber.joined_on <= run_date:
            count = count + 1
    return count
