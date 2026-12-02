import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from maillab.checks import check_issue
from maillab.dates import next_send
from maillab.issue import Issue, read_issue
from maillab.mailer import (
    BadAnswerError,
    Sent,
    StatusError,
    UnknownIdError,
    check_address,
    check_recipient,
    check_tool_call,
    created_text,
    get_email,
    make_idempotency_key,
    make_sent_log,
    send_email,
    send_plan,
    send_plan_at_once,
)
from maillab.outbox import (
    NO_ANSWER,
    Plan,
    SentEmail,
    check_plan,
    count_sent_groups,
    failed_sends,
    fill,
    make_plan,
    read_plan,
    read_sent_log,
    retried_sends,
    took_it,
    unknown_recipients,
    write_plan,
    write_sent_log,
)
from maillab.subscribers import (
    ColumnsError,
    Problem,
    count_groups,
    count_since,
    count_total,
    import_subscribers,
    read_subscribers,
)


COMMANDS = ["subscribers", "next-send", "check", "import", "send", "send-one", "report", "guard"]
COMMAND_NAMES = "subscribers, next-send, check, import, send, send-one, report or guard"
SENT_LOG = "outbox/sent.json"
SEND_COMMAND = "uv run maillab send <issue> --latency 0.3"
FLAG_NAMES = "--run-date, --since-days, --strict, --dry-run, --from-plan, --to, --subscribers, --latency or --at-once"
START_SERVER = "npx emulate@0.12.3 start --service resend"


@dataclass
class Options:
    command: str
    run_date: date
    since_days: int
    strict: bool
    dry_run: bool
    from_plan: bool
    to: str
    latency: float | None  # None when --latency is not given: real sending needs it
    at_once: int  # 0 means one by one
    words: list[str]  # not flags, like the file name after check or import
    subscribers: str  # the subscribers file: data/subscribers.csv unless --subscribers names another
    path: str  # the file being read right now, for error sentences


def file_argument(command: str, words: list[str]) -> str:
    # words: everything after the command that is not a flag or a flag's value.
    if len(words) == 0:
        print("Give a file to " + command + ", like: uv run maillab " + command + " <file>")
        sys.exit(2)
    return words[0]


def flag_value(i: int, needs: str) -> str:
    # The word after the flag at sys.argv[i], or a plain sentence and exit 2 if there is none.
    if i + 1 >= len(sys.argv) or sys.argv[i + 1].startswith("--"):
        print(sys.argv[i] + " needs " + needs + ".")
        sys.exit(2)
    return sys.argv[i + 1]


def read_options() -> Options:
    if len(sys.argv) < 2:
        print("Give a command: " + COMMAND_NAMES + ".")
        sys.exit(2)
    if sys.argv[1] not in COMMANDS:
        print(sys.argv[1] + " is not a command Mail-Lab knows. Use " + COMMAND_NAMES + ".")
        sys.exit(2)
    options = Options(
        command=sys.argv[1],
        run_date=date.today(),  # the only place that reads today's date
        since_days=0,
        strict=False,
        dry_run=False,
        from_plan=False,
        to="",
        latency=None,
        at_once=0,
        words=[],
        subscribers="data/subscribers.csv",
        path="data/subscribers.csv",
    )
    i = 2
    while i < len(sys.argv):
        if sys.argv[i] == "--strict":
            options.strict = True  # stop at the first problem
            i = i + 1
        elif sys.argv[i] == "--dry-run":
            options.dry_run = True  # write the plan, send nothing
            i = i + 1
        elif sys.argv[i] == "--from-plan":
            options.from_plan = True  # check outbox/plan.json instead of building a new one
            i = i + 1
        elif sys.argv[i] == "--to":
            options.to = flag_value(i, "an address, like --to delivered@resend.dev")
            i = i + 2
        elif sys.argv[i] == "--subscribers":
            options.subscribers = flag_value(i, "a file, like --subscribers data/subscribers.csv")
            i = i + 2
        elif sys.argv[i] == "--since-days":
            value = flag_value(i, "a whole number, like --since-days 30")
            try:
                options.since_days = int(value)
            except ValueError:
                print(value + " is not a whole number. Give --since-days a whole number, like 30.")
                sys.exit(2)
            i = i + 2
        elif sys.argv[i] == "--latency":
            value = flag_value(i, "seconds, like --latency 0.3")
            try:
                options.latency = float(value)
            except ValueError:
                print(value + " is not a number. Give --latency seconds, like 0.3.")
                sys.exit(2)
            if options.latency < 0:
                print("--latency can't be below 0. Give it seconds, like 0.3.")
                sys.exit(2)
            i = i + 2
        elif sys.argv[i] == "--at-once":
            value = flag_value(i, "a whole number, like --at-once 5")
            try:
                options.at_once = int(value)
            except ValueError:
                print(value + " is not a whole number. Give --at-once a whole number, like 5.")
                sys.exit(2)
            if options.at_once < 1:
                print("--at-once needs 1 or more, like --at-once 5.")
                sys.exit(2)
            i = i + 2
        elif sys.argv[i] == "--run-date":
            value = flag_value(i, "a date, like --run-date 2026-11-20")
            try:
                options.run_date = date.fromisoformat(value)
            except ValueError:
                print(value + " is not a real date. Give --run-date a date as YYYY-MM-DD, like 2026-11-20.")
                sys.exit(2)
            i = i + 2
        elif sys.argv[i].startswith("--"):
            print(sys.argv[i] + " is not a flag Mail-Lab knows. Use " + FLAG_NAMES + ".")
            sys.exit(2)
        else:
            options.words.append(sys.argv[i])
            i = i + 1
    return options


def print_row_problems(problems: list[Problem]) -> None:
    for problem in problems:
        print("row " + str(problem.row) + ", " + problem.field + " - " + problem.message)


def read_checked_issue(options: Options) -> Issue:
    # Reads the issue named after the command; prints its problems and exits 1 if it fails the check.
    options.path = file_argument(options.command, options.words)
    issue = read_issue(options.path)
    problems = check_issue(issue)
    if len(problems) > 0:
        for problem in problems:
            print(problem)
        sys.exit(1)
    return issue


def run_subscribers(options: Options) -> None:
    options.path = options.subscribers
    report = read_subscribers(options.path, options.run_date, options.strict)
    if options.strict and len(report.problems) > 0:
        # Don't print counts from a half-read file.
        print_row_problems(report.problems)
        sys.exit(1)
    print("Total:", count_total(report.subscribers))
    groups = count_groups(report.subscribers)
    for group in sorted(groups):
        print(group + ":", groups[group])
    if options.since_days > 0:
        print("Run date:", options.run_date)
        print("Joined in the last", options.since_days, "days:", count_since(report.subscribers, options.run_date, options.since_days))
    print_row_problems(report.problems)
    if len(report.problems) > 0:
        sys.exit(1)


def run_next_send(options: Options) -> None:
    print("Run date:", options.run_date)
    print("Next send:", next_send(options.run_date))


def run_check(options: Options) -> None:
    read_checked_issue(options)
    print("OK")


def run_import(options: Options) -> None:
    options.path = file_argument(options.command, options.words)
    any_rejected = False
    for result in import_subscribers(options.path, options.run_date, options.strict):
        if result.subscriber is not None:
            print("row " + str(result.row) + ", " + result.first_name + ": accepted")
        else:
            print("row " + str(result.row) + ", " + result.first_name + ": rejected, " + result.reason)
            any_rejected = True
    if any_rejected:
        sys.exit(1)


def run_send_from_plan(options: Options) -> None:
    if not options.dry_run:
        print("Real sending isn't built yet. Add --dry-run to check outbox/plan.json instead.")
        sys.exit(2)
    options.path = "outbox/plan.json"
    report = read_plan(Path(options.path))
    if report.plan is None or len(report.problems) > 0:
        for problem in report.problems:
            print(problem)
        sys.exit(1)
    print(options.path + " is OK: " + str(len(report.plan.entries)) + " entries for " + str(report.plan.run_date))


def run_send(options: Options, url: str, key: str) -> None:
    file_argument(options.command, options.words)
    if not options.dry_run and options.latency is None:
        print("send needs --latency to really send, like --latency 0.3, or --dry-run to write outbox/plan.json.")
        sys.exit(2)
    refusals = check_address(url)
    if not options.dry_run and len(refusals) > 0:
        print(refusals[0])
        sys.exit(2)
    issue = read_checked_issue(options)  # check first: a failing issue writes no plan
    options.path = options.subscribers
    report = read_subscribers(options.path, options.run_date)
    if len(report.problems) > 0:
        # Bad subscribers write no plan either.
        print_row_problems(report.problems)
        sys.exit(1)
    plan = make_plan(issue, report.subscribers, options.run_date)
    if options.dry_run:
        write_plan(plan, Path("outbox/plan.json"))
        print("Wrote " + str(len(plan.entries)) + " entries to outbox/plan.json for " + str(options.run_date))
        return
    problems = check_plan(plan)
    if len(problems) > 0:
        for problem in problems:
            print(problem)
        sys.exit(1)
    send_whole_plan(options, url, key, plan)


def retry_lines(number: int, sent: Sent) -> list[str]:
    # One line per retry: entry 3, retry 2 of 3 after 1s: The practice server broke (500).
    lines: list[str] = []
    for retry in sent.retries:
        lines.append("entry " + str(number) + ", retry " + str(retry.try_number) + " of " + str(retry.tries) + " after " + str(retry.wait) + "s: " + retry.reason)
    return lines


async def send_at_once(url: str, key: str, plan: Plan, latency: float, at_once: int) -> list[Sent]:
    async with httpx.AsyncClient() as client:
        return await send_plan_at_once(client, url, key, plan, latency, at_once)


def send_whole_plan(options: Options, url: str, key: str, plan: Plan) -> None:
    latency = options.latency or 0.0  # run_send has already made sure there is one
    start = time.perf_counter()
    try:
        if options.at_once > 0:
            results = asyncio.run(send_at_once(url, key, plan, latency, options.at_once))
        else:
            with httpx.Client() as client:
                results = send_plan(client, url, key, plan, latency)
    except BadAnswerError as error:
        print(error)
        sys.exit(1)
    except StatusError as error:
        print(error)
        sys.exit(1)
    seconds = time.perf_counter() - start
    write_sent_log(make_sent_log(plan, results), Path(SENT_LOG))
    refused = 0
    number = 0
    for sent in results:
        number = number + 1
        for line in retry_lines(number, sent):
            print(line)
        if not took_it(sent.status_code):
            refused = refused + 1
            if len(sent.retries) > 0:
                print("entry " + str(number) + ", to - failed after " + str(len(sent.retries) + 1) + " tries: " + sent.message)
            else:
                print("entry " + str(number) + ", to - the server refused it: " + sent.message)
    how = "one by one"
    if options.at_once > 0:
        how = "at most " + str(options.at_once) + " at once"
    print("Sent " + str(len(results) - refused) + " of " + str(len(results)) + " emails " + how + " in " + str(round(seconds, 2)) + " seconds.")
    print("Wrote " + SENT_LOG + ". See it with: uv run maillab report")
    if refused > 0:
        sys.exit(1)


def failure_line(email: SentEmail) -> str:
    # lucas.moreau@example.com - failed with status 500 after 3 tries
    line = email.recipient + " - failed with status " + str(email.status)
    if email.status == NO_ANSWER:
        line = email.recipient + " - failed with no answer"
    if email.tries > 1:
        line = line + " after " + str(email.tries) + " tries"
    return line


def run_report(options: Options) -> None:
    options.path = SENT_LOG
    try:
        report = read_sent_log(Path(options.path))
    except FileNotFoundError:
        print("No " + SENT_LOG + " yet. Send first: " + SEND_COMMAND)
        sys.exit(2)
    except json.JSONDecodeError:
        print(SENT_LOG + " is not JSON. Send again to write it: " + SEND_COMMAND)
        sys.exit(2)
    if report.log is None:
        for problem in report.problems:
            print(problem)
        sys.exit(1)
    options.path = options.subscribers
    subscribers = read_subscribers(options.path, options.run_date)
    if len(subscribers.problems) > 0:
        # Bad subscribers would give wrong groups.
        print_row_problems(subscribers.problems)
        sys.exit(1)
    unknown = unknown_recipients(report.log, subscribers.subscribers)
    if len(unknown) > 0:
        for problem in unknown:
            print(problem)
        sys.exit(1)
    groups = count_sent_groups(report.log, subscribers.subscribers)
    for group in sorted(groups):
        print(group + ": " + str(groups[group]))
    for email in retried_sends(report.log):
        print(email.recipient + " - sent on try " + str(email.tries))
    failed = failed_sends(report.log)
    if len(failed) == 0:
        print("No failures.")
        return
    for email in failed:
        print(failure_line(email))
    sys.exit(1)


def run_send_one(options: Options, url: str, key: str) -> None:
    path = file_argument(options.command, options.words)
    if options.to == "":
        print("send-one needs --to, like: uv run maillab send-one " + path + " --to delivered@resend.dev")
        sys.exit(2)
    refusals = check_address(url) + check_recipient(options.to)
    if len(refusals) > 0:
        print(refusals[0])
        sys.exit(2)
    issue = read_checked_issue(options)
    first_name = "Friend"  # unless --to is one of our subscribers
    options.path = options.subscribers
    for subscriber in read_subscribers(options.path, options.run_date).subscribers:
        if subscriber.email == options.to:
            first_name = subscriber.first_name
    subject = fill(issue.subject or "", first_name)
    text = fill(issue.body.strip(), first_name)
    with httpx.Client() as client:
        try:
            sent = send_email(client, url, key, options.to, subject, text, make_idempotency_key(options.run_date, options.to))
            for line in retry_lines(1, sent):
                print(line)
            print("Status code:", sent.status_code)
            if sent.status_code >= 400:
                print("The server refused it: " + sent.message)
                sys.exit(1)
            print("Id:", sent.id)
            record = get_email(client, url, key, sent.id)
        except BadAnswerError as error:
            print(error)
            sys.exit(1)
        except UnknownIdError as error:
            print(error)
            sys.exit(1)
        except StatusError as error:
            print(error)
            sys.exit(1)
        print("Email status:", record.status)
        print("Created at:", created_text(record.created_at))


def run_guard() -> None:
    # A Claude Code hook: the tool call comes on standard input, and exit 2 blocks it.
    try:
        # Read bytes and decode them strictly, so the answer is the same under every locale.
        text = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError:
        print("The hook's input is not text, so the tool call is blocked.", file=sys.stderr)
        sys.exit(2)
    refusals = check_tool_call(text)
    for refusal in refusals:
        print(refusal, file=sys.stderr)
    if len(refusals) > 0:
        sys.exit(2)


def run(options: Options, url: str, key: str) -> None:
    if options.command == "subscribers":
        run_subscribers(options)
    elif options.command == "next-send":
        run_next_send(options)
    elif options.command == "check":
        run_check(options)
    elif options.command == "import":
        run_import(options)
    elif options.command == "send" and options.from_plan:
        run_send_from_plan(options)
    elif options.command == "send":
        run_send(options, url, key)
    elif options.command == "send-one":
        run_send_one(options, url, key)
    elif options.command == "report":
        run_report(options)
    elif options.command == "guard":
        run_guard()


def main() -> None:
    options = read_options()
    # The address and the key come from the environment, read only here.
    url = os.environ.get("RESEND_API_URL", "http://localhost:4000")
    key = os.environ.get("RESEND_API_KEY", "re_practice")
    try:
        run(options, url, key)
    except httpx.ConnectError:
        print("The practice server is not running at " + url + ". Start it with: " + START_SERVER)
        sys.exit(2)
    except json.JSONDecodeError:
        print(options.path + " is not JSON. Write it again with: uv run maillab send <issue> --dry-run")
        sys.exit(2)
    except FileNotFoundError as error:
        print("Can't find " + str(error.filename) + ". Check the path and try again.")
        sys.exit(2)
    except IsADirectoryError as error:
        print(str(error.filename) + " is a folder, not a file. Give the path to a file inside it.")
        sys.exit(2)
    except PermissionError as error:
        print("Can't read " + str(error.filename) + ": you don't have permission to open it.")
        sys.exit(2)
    except UnicodeDecodeError:
        print(options.path + " is not a text file. Give a CSV or text file.")
        sys.exit(2)
    except ColumnsError as error:
        print(error)
        sys.exit(2)


if __name__ == "__main__":
    main()
