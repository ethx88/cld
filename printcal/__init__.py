from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Problem(Exception):
    """A list of human-readable findings that stops a command."""

    def __init__(self, items):
        self.items = [items] if isinstance(items, str) else list(items)
        super().__init__("\n".join(self.items))
