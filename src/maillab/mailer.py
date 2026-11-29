from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel

FROM = "onboarding@resend.dev"
LOCAL_HOSTS = ["localhost", "127.0.0.1"]


class RefusedError(Exception):
    pass


class BadAnswerError(Exception):
    pass


class EmailRecord(BaseModel):
    id: str
    status: str
    created_at: datetime


@dataclass
class Sent:
    status_code: int
    id: str  # "" when the server sent no id
    message: str  # the server's message when it refused, else ""


def check_address(url: str) -> list[str]:
    # Guard 1: send only to a practice server on this computer.
    if httpx.URL(url).host not in LOCAL_HOSTS:
        return [url + " is not localhost. Sending works only against a local practice server."]
    return []


def check_recipient(to: str) -> list[str]:
    # Guard 2: never send to a real person's address.
    if not (to.endswith("@example.com") or to.endswith("@resend.dev")):
        return [to + " is not at @example.com or @resend.dev, so it will not be sent to."]
    return []


def send_email(client: httpx.Client, url: str, key: str, to: str, subject: str, text: str) -> Sent:
    # Both guards run here too, so no caller can skip them.
    refusals = check_address(url) + check_recipient(to)
    if len(refusals) > 0:
        raise RefusedError(refusals[0])
    response = client.post(
        url + "/emails",
        json={"from": FROM, "to": to, "subject": subject, "text": text},
        headers={"Authorization": "Bearer " + key},
    )
    body = response.json()
    return Sent(status_code=response.status_code, id=str(body.get("id", "")), message=str(body.get("message", "")))


def get_status(client: httpx.Client, url: str, key: str, email_id: str) -> str:
    refusals = check_address(url)
    if len(refusals) > 0:
        raise RefusedError(refusals[0])
    response = client.get(url + "/emails/" + email_id, headers={"Authorization": "Bearer " + key})
    return str(response.json().get("status", "unknown"))


def get_email(client: httpx.Client, url: str, key: str, email_id: str) -> EmailRecord:
    raise NotImplementedError("not written yet")  # stub


def created_text(created_at: datetime) -> str:
    raise NotImplementedError("not written yet")  # stub
