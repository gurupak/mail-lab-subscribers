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


def check_preview_repeats_subject(issue: Issue) -> list[str]:
    # A missing or empty subject or preview is already reported above, so there is nothing to compare.
    if issue.subject is None or issue.preview is None:
        return []
    if issue.subject == "" or issue.preview == "":
        return []
    if issue.preview.lower() == issue.subject.lower():
        return ["preview repeats the subject"]
    return []


def check_greeting(issue: Issue) -> list[str]:
    if "{{first_name}}" in issue.body:
        return []
    return ["greeting has no {{first_name}}"]


def check_link(issue: Issue) -> list[str]:
    if len(issue.links) == 0:
        return ["link is missing"]
    problems: list[str] = []
    # One main link. A second link is allowed only when it uses the same URL as the main link.
    if len(issue.links) > 2:
        problems.append("more than one link")
    elif len(issue.links) == 2 and issue.links[0] != issue.links[1]:
        problems.append("more than one link")
    for link in issue.links:
        if not link.startswith("https://"):
            problems.append("link is not https")
    return problems


def check_footer(issue: Issue) -> list[str]:
    lines = issue.body.strip().splitlines()
    if len(lines) < 2:
        return ["footer is missing"]
    reason = lines[len(lines) - 2]
    unsubscribe = lines[len(lines) - 1]
    if reason.startswith("You're getting this because") and "Unsubscribe: {{unsubscribe_url}}" in unsubscribe:
        return []
    return ["footer is missing"]


BANNED_WORDS = ["guaranteed", "risk-free", "100%"]


def check_banned_words(issue: Issue) -> list[str]:
    # Looks in the subject, the preview and the body, in any letter case.
    # The footer's last two lines are not checked. Without a footer, the whole body is checked.
    lines = issue.body.strip().splitlines()
    end = len(lines)
    if len(check_footer(issue)) == 0:
        end = end - 2
    text = (issue.subject or "").lower() + "\n" + (issue.preview or "").lower() + "\n"
    number = 0
    for line in lines:
        number = number + 1
        if number <= end:
            text = text + line.lower() + "\n"
    problems: list[str] = []
    for word in BANNED_WORDS:
        if word in text:
            problems.append('uses "' + word + '"')
    return problems


def check_issue(issue: Issue) -> list[str]:
    return (
        check_subject(issue)
        + check_preview(issue)
        + check_preview_repeats_subject(issue)
        + check_greeting(issue)
        + check_link(issue)
        + check_footer(issue)
        + check_banned_words(issue)
    )
