from pydantic import BaseModel

from app.ai.client import ask
from app.ai.prompts import CUE_TRIAGE


class Verdict(BaseModel):
    is_entity: bool
    reason: str


# parser -> here -> the human. The model only gets to say "no" (cheap to undo).
# Deciding a word IS a cue stays with the human, because that creates entities.
# None (model unavailable) means ask the human — silence is not a "no".
async def is_entity_cue(term: str, samples: list[str]) -> bool | None:
    verdict = await ask(
        CUE_TRIAGE.format(term=term, samples="\n".join(f"  - {s}" for s in samples)),
        Verdict,
    )
    return verdict.is_entity if verdict else None
