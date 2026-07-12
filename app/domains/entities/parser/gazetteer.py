import re

from app.domains.entities.parser.types import EntityMatch


def normalize(name: str) -> str:
    return " ".join(name.lower().split())


def locate(text: str, name: str) -> tuple[int, int] | None:
    match = re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE)
    return (match.start(), match.end()) if match else None


def find_known(text: str, parties: dict[str, str]) -> list[EntityMatch]:
    return [
        EntityMatch("party", key, display, *span)
        for key, display in parties.items()
        if (span := locate(text, key))
    ]
