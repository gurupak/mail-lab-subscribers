import sys
from datetime import date
from pathlib import Path

from maillab.checks import check_issue
from maillab.dates import next_send
from maillab.issue import read_issue
from maillab.outbox import make_plan, write_plan
from maillab.subscribers import (
    ColumnsError,
    count_groups,
    count_since,
    count_total,
    import_subscribers,
    read_subscribers,
)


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


def main() -> None:
    if len(sys.argv) > 1:
        command = sys.argv[1]
        since_days = 0
        strict = False
        dry_run = False
        run_date = date.today()  # the only place that reads today's date
        words: list[str] = []  # not flags, like the file name after check or import
        i = 2
        while i < len(sys.argv):
            if sys.argv[i] == "--strict":
                strict = True  # stop at the first problem
                i = i + 1
            elif sys.argv[i] == "--dry-run":
                dry_run = True  # write the plan, send nothing
                i = i + 1
            elif sys.argv[i] == "--since-days":
                value = flag_value(i, "a whole number, like --since-days 30")
                try:
                    since_days = int(value)
                except ValueError:
                    print(value + " is not a whole number. Give --since-days a whole number, like 30.")
                    sys.exit(2)
                i = i + 2
            elif sys.argv[i] == "--run-date":
                value = flag_value(i, "a date, like --run-date 2026-11-20")
                try:
                    run_date = date.fromisoformat(value)
                except ValueError:
                    print(value + " is not a real date. Give --run-date a date as YYYY-MM-DD, like 2026-11-20.")
                    sys.exit(2)
                i = i + 2
            elif sys.argv[i].startswith("--"):
                print(sys.argv[i] + " is not a flag Mail-Lab knows. Use --run-date, --since-days, --strict or --dry-run.")
                sys.exit(2)
            else:
                words.append(sys.argv[i])
                i = i + 1

        path = "data/subscribers.csv"  # the file this command reads; check and import use the one given
        try:
            if command == "subscribers":
                report = read_subscribers(path, run_date, strict)
                if strict and len(report.problems) > 0:
                    # Don't print counts from a half-read file.
                    for problem in report.problems:
                        print("row " + str(problem.row) + ", " + problem.field + " - " + problem.message)
                    sys.exit(1)
                print("Total:", count_total(report.subscribers))
                groups = count_groups(report.subscribers)
                for group in sorted(groups):
                    print(group + ":", groups[group])
                if since_days > 0:
                    print("Run date:", run_date)
                    print("Joined in the last", since_days, "days:", count_since(report.subscribers, run_date, since_days))
                for problem in report.problems:
                    print("row " + str(problem.row) + ", " + problem.field + " - " + problem.message)
                if len(report.problems) > 0:
                    sys.exit(1)
            elif command == "next-send":
                print("Run date:", run_date)
                print("Next send:", next_send(run_date))
            elif command == "check":
                path = file_argument(command, words)
                issue = read_issue(path)
                problems = check_issue(issue)
                if len(problems) == 0:
                    print("OK")
                else:
                    for problem in problems:
                        print(problem)
                    sys.exit(1)
            elif command == "import":
                any_rejected = False
                path = file_argument(command, words)
                for result in import_subscribers(path, run_date, strict):
                    if result.subscriber is not None:
                        print("row " + str(result.row) + ", " + result.first_name + ": accepted")
                    else:
                        print("row " + str(result.row) + ", " + result.first_name + ": rejected, " + result.reason)
                        any_rejected = True
                if any_rejected:
                    sys.exit(1)
            elif command == "send":
                path = file_argument(command, words)
                if not dry_run:
                    print("Real sending isn't built yet. Add --dry-run to write outbox/plan.json instead.")
                    sys.exit(2)
                issue = read_issue(path)
                problems = check_issue(issue)
                if len(problems) > 0:
                    # Check first: a failing issue writes no plan.
                    for problem in problems:
                        print(problem)
                    sys.exit(1)
                path = "data/subscribers.csv"
                report = read_subscribers(path, run_date)
                if len(report.problems) > 0:
                    # Bad subscribers write no plan either.
                    for problem in report.problems:
                        print("row " + str(problem.row) + ", " + problem.field + " - " + problem.message)
                    sys.exit(1)
                plan = make_plan(issue, report.subscribers, run_date)
                write_plan(plan, Path("outbox/plan.json"))
                print("Wrote " + str(len(plan.entries)) + " entries to outbox/plan.json for " + str(run_date))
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
            print(path + " is not a text file. Give a CSV or text file.")
            sys.exit(2)
        except ColumnsError as error:
            print(error)
            sys.exit(2)


if __name__ == "__main__":
    main()
