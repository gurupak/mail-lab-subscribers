class Issue:
    def __init__(self, text: str) -> None:
        self.text = text
        self.subject: str | None = None
        self.preview: str | None = None
        self.body = ""
        self.links: list[str] = []

    def personalize(self, first_name: str) -> str:
        return ""


def read_issue(path: str) -> Issue:
    with open(path) as file:
        return Issue(file.read())
