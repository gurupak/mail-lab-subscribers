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

        self.links: list[str] = []
        for piece in text.split("](")[1:]:
            link = piece.split(")")[0]
            if link.startswith("http"):
                self.links.append(link)

    def personalize(self, first_name: str) -> str:
        return self.text.replace("{{first_name}}", first_name)


def read_issue(path: str) -> Issue:
    with open(path) as file:
        return Issue(file.read())
