import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime

import httpx
import resend
from pydantic import BaseModel, Field, ValidationError
from resend.exceptions import ResendError

from maillab.outbox import Entry, Plan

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


def refuse_unsafe(url: str, to: str) -> None:
    # Both guards run inside every send, so no caller can skip them.
    refusals = check_address(url) + check_recipient(to)
    if len(refusals) > 0:
        raise RefusedError(refusals[0])


def read_sent(response: httpx.Response) -> Sent:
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


def email_json(to: str, subject: str, text: str) -> dict[str, str]:
    return {"from": FROM, "to": to, "subject": subject, "text": text}


def send_email(client: httpx.Client, url: str, key: str, to: str, subject: str, text: str) -> Sent:
    refuse_unsafe(url, to)
    response = client.post(url + "/emails", json=email_json(to, subject, text), headers={"Authorization": "Bearer " + key})
    return read_sent(response)


def resend_error(url: str, error: ResendError) -> Exception:
    # The package turns every refusal into a ResendError. Each code still gets its own sentence.
    code = str(error.code)
    if error.error_type == "HttpClientError":
        # The package also uses code 500 when no answer came back at all (server down, timeout).
        return StatusError("The request to " + url + " failed: " + error.message)
    if error.error_type == "application_error":
        return BadAnswerError("The server's answer is not JSON.")
    if code == "401":
        return StatusError("The practice server needs a key. Set RESEND_API_KEY and try again.")
    if code == "403":
        return StatusError("The practice server refused the key in RESEND_API_KEY: " + error.message)
    if code == "429":
        return StatusError("The practice server says too many requests. Wait a minute and try again.")
    if code == "500":
        return StatusError("The practice server broke (500). Try again later.")
    return StatusError("The practice server refused it (" + code + "): " + error.message)


def send_email_resend(url: str, key: str, to: str, subject: str, text: str) -> str:
    # The same send through the official resend package. Returns the new email's id.
    refuse_unsafe(url, to)
    # Point the package at the same address the guard just checked, not whatever it read at import.
    resend.api_url = url
    resend.api_key = key
    try:
        created = resend.Emails.send({"from": FROM, "to": to, "subject": subject, "text": text})
    except ResendError as error:
        raise resend_error(url, error)
    try:
        return CreatedAnswer.model_validate(created).id
    except ValidationError as error:
        raise bad_answer(error)


async def send_email_async(client: httpx.AsyncClient, url: str, key: str, to: str, subject: str, text: str) -> Sent:
    refuse_unsafe(url, to)
    response = await client.post(url + "/emails", json=email_json(to, subject, text), headers={"Authorization": "Bearer " + key})
    return read_sent(response)


def send_plan(client: httpx.Client, url: str, key: str, plan: Plan, latency: float) -> list[Sent]:
    # One by one, waiting latency seconds before each request.
    results: list[Sent] = []
    for entry in plan.entries:
        time.sleep(latency)
        results.append(send_email(client, url, key, entry.to, entry.subject, entry.text))
    return results


async def send_plan_at_once(client: httpx.AsyncClient, url: str, key: str, plan: Plan, latency: float, at_once: int) -> list[Sent]:
    # At most at_once requests at a time; the results come back in the plan's order.
    if at_once < 1:
        raise ValueError("at_once must be 1 or more, not " + str(at_once))
    limit = asyncio.Semaphore(at_once)

    async def send_entry(entry: Entry) -> Sent:
        async with limit:
            await asyncio.sleep(latency)
            return await send_email_async(client, url, key, entry.to, entry.subject, entry.text)

    tasks: list[asyncio.Task[Sent]] = []
    for entry in plan.entries:
        tasks.append(asyncio.create_task(send_entry(entry)))
    return await asyncio.gather(*tasks)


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
