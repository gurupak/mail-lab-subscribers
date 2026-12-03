class Issue:
    def __init__(self, text: str) -> None:
        self.text = text
        lines = text.splitlines()

        self.subject: str | None = None
        if len(lines) > 0 and lines[0].startswith("Subject:"):
            self.subject = lines[0][8:].strip()

        self.preview: str | None = None
        if len(lines) > 1 and lines[1].startswith("Preview:"):
            self.preview = lines[1][8:].strip()

        self.body = ""
        for line in lines[2:]:
            self.body = self.body + line + "\n"

        # The footer is the body's last two lines, but only when both are right.
        self.has_footer = False
        body_lines = self.body.strip().splitlines()
        if len(body_lines) >= 2:
            reason = body_lines[len(body_lines) - 2]
            unsubscribe = body_lines[len(body_lines) - 1]
            if reason.startswith("You're getting this because") and "Unsubscribe: {{unsubscribe_url}}" in unsubscribe:
                self.has_footer = True

        # Every link in the file, the footer's included.
        self.links = find_links(text)

        # The links outside a valid footer. Without a footer, every link.
        self.main_links = self.links
        if self.has_footer:
            text_lines = text.strip().splitlines()
            self.main_links = find_links("\n".join(text_lines[: len(text_lines) - 2]))

    def personalize(self, first_name: str) -> str:
        return self.text.replace("{{first_name}}", first_name)


def find_links(text: str) -> list[str]:
    links: list[str] = []
    for piece in text.split("](")[1:]:
        link = piece.split(")")[0]
        if link.startswith("http"):
            links.append(link)
    return links


def read_issue(path: str) -> Issue:
    with open(path) as file:
        return Issue(file.read())
