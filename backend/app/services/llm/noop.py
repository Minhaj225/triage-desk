"""Default provider: summaries are disabled and nothing leaves the process."""


class NoopProvider:
    name = "none"
    model = ""

    def summarize(self, text: str) -> str | None:
        del text
        return None
