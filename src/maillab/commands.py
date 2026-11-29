import sys
from datetime import date

from maillab.checks import check_issue
from maillab.dates import next_send
from maillab.issue import read_issue
from maillab.subscribers import (
    ColumnsError,
    count_groups,
    count_since,
    count_total,
    import_subscribers,
    read_subscribers,
)


def file_argument(command: str) -> str:
    if len(sys.argv) < 3 or sys.argv[2].startswith("--"):
        print("Give a file to " + command + ", like: uv run maillab " + command + " <file>")
        sys.exit(2)
    return sys.argv[2]


def main() -> None:
    if len(sys.argv) > 1:
        command = sys.argv[1]
        since_days = 0
        run_date = date.today()  # the only place that reads today's date
        i = 2
        while i < len(sys.argv):
            if sys.argv[i] == "--since-days":
                since_days = int(sys.argv[i + 1])
                i = i + 2
            elif sys.argv[i] == "--run-date":
                run_date = date.fromisoformat(sys.argv[i + 1])
                i = i + 2
            else:
                i = i + 1  # not a flag, like the file name after check or import

        try:
            if command == "subscribers":
                report = read_subscribers("data/subscribers.csv", run_date)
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
                issue = read_issue(file_argument(command))
                problems = check_issue(issue)
                if len(problems) == 0:
                    print("OK")
                else:
                    for problem in problems:
                        print(problem)
                    sys.exit(1)
            elif command == "import":
                any_rejected = False
                for result in import_subscribers(file_argument(command), run_date):
                    if result.subscriber is not None:
                        print("row " + str(result.row) + ", " + result.first_name + ": accepted")
                    else:
                        print("row " + str(result.row) + ", " + result.first_name + ": rejected, " + result.reason)
                        any_rejected = True
                if any_rejected:
                    sys.exit(1)
        except FileNotFoundError as error:
            print("Can't find " + str(error.filename) + ". Check the path and try again.")
            sys.exit(2)
        except ColumnsError as error:
            print(error)
            sys.exit(2)


if __name__ == "__main__":
    main()
