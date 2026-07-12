"""Party names. A party has no identifier, so the number grammar cannot find one.

Once a name is known it is a dictionary lookup — the LLM is only needed the first time
a name is ever seen, not once per message.
"""

import re

from app.domains.entities.parser.types import EntityMatch


def normalize(name: str) -> str:
    return " ".join(name.lower().split())


def locate(text: str, name: str) -> tuple[int, int] | None:
    """Where does `name` actually appear in `text`? None if it doesn't.

    This is the gate on LLM output: the model proposes a name, we find it ourselves.
    A name it invented has nowhere to land.
    """
    match = re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE)
    return (match.start(), match.end()) if match else None


def find_known(text: str, parties: dict[str, str]) -> list[EntityMatch]:
    """parties: canonical_key -> display_name."""
    return [
        EntityMatch("party", key, display, *span)
        for key, display in parties.items()
        if (span := locate(text, key))
    ]
