from dataclasses import dataclass

import httpx


class RefusedError(Exception):
    pass


@dataclass
class Sent:
    status_code: int
    id: str  # "" when the server sent no id
    message: str  # the server's message when it refused, else ""


def check_address(url: str) -> list[str]:
    raise NotImplementedError("not written yet")  # stub


def check_recipient(to: str) -> list[str]:
    raise NotImplementedError("not written yet")  # stub


def send_email(client: httpx.Client, url: str, key: str, to: str, subject: str, text: str) -> Sent:
    raise NotImplementedError("not written yet")  # stub


def get_status(client: httpx.Client, url: str, key: str, email_id: str) -> str:
    raise NotImplementedError("not written yet")  # stub
