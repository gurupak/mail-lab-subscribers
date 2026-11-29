import json
from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel, Field, ValidationError

FROM = "onboarding@resend.dev"
LOCAL_HOSTS = ["localhost", "127.0.0.1"]


class RefusedError(Exception):
    pass


class BadAnswerError(Exception):
    pass


class UnknownIdError(Exception):
    pass


class StatusError(Exception):
    pass


class CreatedAnswer(BaseModel):
    # What the server answers to a POST that worked.
    id: str = Field(min_length=1)


class ErrorAnswer(BaseModel):
    # What the server answers when it refuses (400 and above).
    message: str = "no message given"


class EmailRecord(BaseModel):
    # What the server answers to GET /emails/{id}.
    id: str
    status: str
    created_at: datetime


@dataclass
class Sent:
    status_code: int
    id: str  # "" when the server sent no id
    message: str  # the server's message when it refused, else ""


def bad_answer(error: ValidationError) -> BadAnswerError:
    problem = error.errors()[0]
    field = "answer"
    if len(problem["loc"]) > 0:
        field = str(problem["loc"][0])
    return BadAnswerError("The server's answer has a bad " + field + ": " + problem["msg"] + ".")


def answer_body(response: httpx.Response) -> object:
    try:
        return response.json()
    except json.JSONDecodeError:
        raise BadAnswerError("The server's answer is not JSON.")


def check_status(response: httpx.Response) -> None:
    # Statuses we handle on purpose, each with its own sentence. None of them is retried.
    if response.status_code == 401:
        raise StatusError("The practice server needs a key. Set RESEND_API_KEY and try again.")
    if response.status_code == 403:
        try:
            refused = ErrorAnswer.model_validate(answer_body(response))
        except ValidationError as error:
            raise bad_answer(error)
        raise StatusError("The practice server refused the key in RESEND_API_KEY: " + refused.message)
    if response.status_code == 429:
        raise StatusError("The practice server says too many requests. Wait a minute and try again.")
    if response.status_code == 500:
        raise StatusError("The practice server broke (500). Try again later.")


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
    check_status(response)
    # The server's answer is outside data: it goes through a model before anything uses it.
    body = answer_body(response)
    try:
        if response.status_code >= 400:
            refused = ErrorAnswer.model_validate(body)
            return Sent(status_code=response.status_code, id="", message=refused.message)
        created = CreatedAnswer.model_validate(body)
    except ValidationError as error:
        raise bad_answer(error)
    return Sent(status_code=response.status_code, id=created.id, message="")


def get_email(client: httpx.Client, url: str, key: str, email_id: str) -> EmailRecord:
    # The server's answer is outside data: it goes through EmailRecord before anything uses it.
    refusals = check_address(url)
    if len(refusals) > 0:
        raise RefusedError(refusals[0])
    response = client.get(url + "/emails/" + email_id, headers={"Authorization": "Bearer " + key})
    check_status(response)
    if response.status_code == 404:
        raise UnknownIdError("The practice server has no email with the id " + email_id + ".")
    try:
        return EmailRecord.model_validate(answer_body(response))
    except ValidationError as error:
        raise bad_answer(error)


def get_status(client: httpx.Client, url: str, key: str, email_id: str) -> str:
    return get_email(client, url, key, email_id).status


def created_text(created_at: datetime) -> str:
    # 2026-11-29 21:56:43 UTC: no milliseconds.
    return created_at.strftime("%Y-%m-%d %H:%M:%S %Z")
