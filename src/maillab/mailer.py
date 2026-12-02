import asyncio
import json
import time
from dataclasses import dataclass
from datetime import date, datetime

import httpx
from pydantic import BaseModel, Field, ValidationError

from maillab.outbox import NO_ANSWER, Entry, Plan, SentEmail, SentLog

FROM = "onboarding@resend.dev"
LOCAL_HOSTS = ["localhost", "127.0.0.1"]
RETRY_WAITS = [1, 2]  # seconds to wait before try 2 and try 3, so 3 tries in all
TIMED_OUT = "The practice server did not answer in time."
DROPPED = "The practice server dropped the connection."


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
class Retry:
    try_number: int  # the try that comes after the wait: 2 or 3
    tries: int  # how many tries in all
    wait: int  # seconds waited before this try
    reason: str  # why the try before it failed


@dataclass
class Sent:
    status_code: int
    id: str  # "" when the server sent no id
    message: str  # the server's message when it refused, else ""
    retries: list[Retry]  # every retry it took, in order; [] when the first try was enough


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
    # Statuses we handle on purpose, each with its own sentence. A send reaches 429 and 500 here only on its last try.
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


SEND_TOOLS = ["send-email", "send-batch-emails"]


class Recipients(BaseModel):
    # The address fields of one email in a send tool's input. The other fields aren't checked here.
    to: list[str]
    cc: list[str] = []
    bcc: list[str] = []


class BatchRecipients(BaseModel):
    emails: list[Recipients]


class ToolCall(BaseModel):
    # What a Claude Code PreToolUse hook sends on standard input. The other fields aren't used.
    tool_name: str
    tool_input: dict[str, object]


def short_tool_name(tool_name: str) -> str:
    # Claude Code names an MCP tool like mcp__resend__send-email. The tool's own name is after the last "__".
    parts = tool_name.split("__")
    return parts[len(parts) - 1]


def check_tool_call(text: str) -> list[str]:
    # Guard 3: a send tool call from Claude Code may reach only addresses the recipient rule allows.
    try:
        call = ToolCall.model_validate(json.loads(text))
    except json.JSONDecodeError:
        return ["The hook's input is not JSON, so the tool call is blocked."]
    except ValidationError:
        return ["The hook's input is not a tool call, so it is blocked."]
    name = short_tool_name(call.tool_name)
    if name not in SEND_TOOLS:
        return []
    emails: list[Recipients] = []
    try:
        if name == "send-email":
            emails = [Recipients.model_validate(call.tool_input)]
        else:
            emails = BatchRecipients.model_validate(call.tool_input).emails
    except ValidationError:
        return [call.tool_name + " is blocked: its to, cc and bcc must each be a list of addresses."]
    refusals: list[str] = []
    for email in emails:
        for address in email.to + email.cc + email.bcc:
            refusals = refusals + check_recipient(address)
    return refusals


def refuse_unsafe(url: str, to: str) -> None:
    # Both guards run inside every send, so no caller can skip them.
    refusals = check_address(url) + check_recipient(to)
    if len(refusals) > 0:
        raise RefusedError(refusals[0])


def retry_reason(response: httpx.Response) -> str:
    # Why this answer is worth another try, or "" when it is not. Only the status is read.
    if response.status_code == 500:
        return "The practice server broke (500)."
    if response.status_code == 429:
        return "The practice server says too many requests."
    return ""


def read_sent(response: httpx.Response, retries: list[Retry]) -> Sent:
    check_status(response)
    # The server's answer is outside data: it goes through a model before anything uses it.
    body = answer_body(response)
    try:
        if response.status_code >= 400:
            refused = ErrorAnswer.model_validate(body)
            return Sent(status_code=response.status_code, id="", message=refused.message, retries=retries)
        created = CreatedAnswer.model_validate(body)
    except ValidationError as error:
        raise bad_answer(error)
    return Sent(status_code=response.status_code, id=created.id, message="", retries=retries)


def kept_sent(response: httpx.Response, retries: list[Retry]) -> Sent:
    # The last try of a send that keeps going: a 500 or a 429 comes back as a Sent, not a StatusError.
    reason = retry_reason(response)
    if reason != "":
        return Sent(status_code=response.status_code, id="", message=reason, retries=retries)
    return read_sent(response, retries)


def no_answer(reason: str, retries: list[Retry], keep_going: bool) -> Sent:
    # No answer on the last try. A plan that keeps going gets a Sent with status 0;
    # anything else stops with one sentence, never a traceback.
    if keep_going:
        return Sent(status_code=NO_ANSWER, id="", message=reason, retries=retries)
    raise StatusError(reason + " Try again later.")


def email_json(to: str, subject: str, text: str) -> dict[str, str]:
    return {"from": FROM, "to": to, "subject": subject, "text": text}


def make_idempotency_key(run_date: date, to: str) -> str:
    # The same for every try of one email, and for a rerun of the same plan: 2026-12-07-ayesha.khan@example.com
    return str(run_date) + "-" + to


def email_headers(key: str, idempotency_key: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + key, "Idempotency-Key": idempotency_key}


def send_email(
    client: httpx.Client, url: str, key: str, to: str, subject: str, text: str, idempotency_key: str, waits: list[int] = RETRY_WAITS, keep_going: bool = False
) -> Sent:
    # keep_going: a 500, a 429 or no answer on the last try comes back as a Sent (status 0 for no answer),
    # so a plan can go on to the next email. Without it they stop the send, as send-one wants.
    refuse_unsafe(url, to)
    retries: list[Retry] = []
    for wait in waits:
        try:
            response = client.post(url + "/emails", json=email_json(to, subject, text), headers=email_headers(key, idempotency_key))
            reason = retry_reason(response)
            if reason == "":
                return read_sent(response, retries)
        except httpx.TimeoutException:
            reason = TIMED_OUT
        except httpx.RemoteProtocolError:
            reason = DROPPED
        retries.append(Retry(try_number=len(retries) + 2, tries=len(waits) + 1, wait=wait, reason=reason))
        time.sleep(wait)
    # The last try.
    try:
        response = client.post(url + "/emails", json=email_json(to, subject, text), headers=email_headers(key, idempotency_key))
    except httpx.TimeoutException:
        return no_answer(TIMED_OUT, retries, keep_going)
    except httpx.RemoteProtocolError:
        return no_answer(DROPPED, retries, keep_going)
    if keep_going:
        return kept_sent(response, retries)
    return read_sent(response, retries)


async def send_email_async(
    client: httpx.AsyncClient, url: str, key: str, to: str, subject: str, text: str, idempotency_key: str, waits: list[int] = RETRY_WAITS, keep_going: bool = False
) -> Sent:
    # keep_going works as in send_email.
    refuse_unsafe(url, to)
    retries: list[Retry] = []
    for wait in waits:
        try:
            response = await client.post(url + "/emails", json=email_json(to, subject, text), headers=email_headers(key, idempotency_key))
            reason = retry_reason(response)
            if reason == "":
                return read_sent(response, retries)
        except httpx.TimeoutException:
            reason = TIMED_OUT
        except httpx.RemoteProtocolError:
            reason = DROPPED
        retries.append(Retry(try_number=len(retries) + 2, tries=len(waits) + 1, wait=wait, reason=reason))
        await asyncio.sleep(wait)
    # The last try.
    try:
        response = await client.post(url + "/emails", json=email_json(to, subject, text), headers=email_headers(key, idempotency_key))
    except httpx.TimeoutException:
        return no_answer(TIMED_OUT, retries, keep_going)
    except httpx.RemoteProtocolError:
        return no_answer(DROPPED, retries, keep_going)
    if keep_going:
        return kept_sent(response, retries)
    return read_sent(response, retries)


def send_plan(client: httpx.Client, url: str, key: str, plan: Plan, latency: float) -> list[Sent]:
    # One by one, waiting latency seconds before each request. One email's failure never stops it; a 401 or 403 does.
    results: list[Sent] = []
    for entry in plan.entries:
        time.sleep(latency)
        results.append(send_email(client, url, key, entry.to, entry.subject, entry.text, make_idempotency_key(plan.run_date, entry.to), keep_going=True))
    return results


async def send_plan_at_once(client: httpx.AsyncClient, url: str, key: str, plan: Plan, latency: float, at_once: int) -> list[Sent]:
    # At most at_once requests at a time; the results come back in the plan's order. Keeps going like send_plan.
    if at_once < 1:
        raise ValueError("at_once must be 1 or more, not " + str(at_once))
    limit = asyncio.Semaphore(at_once)

    async def send_entry(entry: Entry) -> Sent:
        async with limit:
            await asyncio.sleep(latency)
            return await send_email_async(client, url, key, entry.to, entry.subject, entry.text, make_idempotency_key(plan.run_date, entry.to), keep_going=True)

    tasks: list[asyncio.Task[Sent]] = []
    for entry in plan.entries:
        tasks.append(asyncio.create_task(send_entry(entry)))
    return await asyncio.gather(*tasks)


def make_sent_log(plan: Plan, results: list[Sent]) -> SentLog:
    # results come back in the plan's order, so result N belongs to entry N.
    emails: list[SentEmail] = []
    number = 0
    for entry in plan.entries:
        sent = results[number]
        emails.append(SentEmail(id=sent.id, recipient=entry.to, status=sent.status_code, tries=len(sent.retries) + 1))
        number = number + 1
    return SentLog(emails=emails)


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
