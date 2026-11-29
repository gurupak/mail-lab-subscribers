import sys
from datetime import date

from maillab.checks import check_issue
from maillab.dates import next_send
from maillab.issue import read_issue
from maillab.subscribers import count_groups, count_since, count_total, import_subscribers, read_subscribers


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

        if command == "subscribers":
            report = read_subscribers("data/subscribers.csv", run_date)
            print("Total:", count_total(report.subscribers))
            groups = count_groups(report.subscribers)
            for group in sorted(groups):
                print(group + ":", groups[group])
            if since_days > 0:
                print("Run date:", run_date)
                print("Joined in the last", since_days, "days:", count_since(report.subscribers, run_date, since_days))
        elif command == "next-send":
            print("Run date:", run_date)
            print("Next send:", next_send(run_date))
        elif command == "check":
            issue = read_issue(sys.argv[2])
            problems = check_issue(issue)
            if len(problems) == 0:
                print("OK")
            else:
                for problem in problems:
                    print(problem)
                sys.exit(1)
        elif command == "import":
            for result in import_subscribers(sys.argv[2], run_date):
                if result.subscriber is not None:
                    print(result.first_name + ": accepted")
                else:
                    print(result.first_name + ": rejected, " + result.reason)


if __name__ == "__main__":
    main()
