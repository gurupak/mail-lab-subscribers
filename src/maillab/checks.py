from maillab.issue import Issue


def check_subject(issue: Issue) -> list[str]:
    if issue.subject is None:
        return ["subject is missing"]
    if issue.subject == "":
        return ["subject is empty"]
    if len(issue.subject) > 50:
        return ["subject is too long"]
    return []


def check_preview(issue: Issue) -> list[str]:
    if issue.preview is None:
        return ["preview is missing"]
    if issue.preview == "":
        return ["preview is empty"]
    if len(issue.preview) > 90:
        return ["preview is too long"]
    return []


def check_greeting(issue: Issue) -> list[str]:
    if "{{first_name}}" in issue.body:
        return []
    return ["greeting has no {{first_name}}"]


def check_link(issue: Issue) -> list[str]:
    if len(issue.links) == 0:
        return ["link is missing"]
    if len(issue.links) > 1:
        return ["more than one link"]
    return []


def check_footer(issue: Issue) -> list[str]:
    lines = issue.body.strip().splitlines()
    if len(lines) < 2:
        return ["footer is missing"]
    reason = lines[len(lines) - 2]
    unsubscribe = lines[len(lines) - 1]
    if reason.startswith("You're getting this because") and "Unsubscribe: {{unsubscribe_url}}" in unsubscribe:
        return []
    return ["footer is missing"]


def check_issue(issue: Issue) -> list[str]:
    return (
        check_subject(issue)
        + check_preview(issue)
        + check_greeting(issue)
        + check_link(issue)
        + check_footer(issue)
    )
