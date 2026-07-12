import re

from pydantic import BaseModel

from app.ai.client import ask
from app.ai.prompts import GROUNDED_ANSWER
from app.core.logging import get_logger

logger = get_logger(__name__)

NUMBER = re.compile(r"\d[\d,]*")


class Claim(BaseModel):
    text: str
    cites: list[int]


class Answer(BaseModel):
    claims: list[Claim]
    note: str | None
    insufficient_evidence: bool


class Result(BaseModel):
    claims: list[Claim] = []
    note: str | None = None
    insufficient_evidence: bool = True
    dropped: int = 0


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in NUMBER.findall(text)}


# The gate. The prompt asks the model to behave; this is what makes it. A hallucinated
# order number is not unlikely — it is unrepresentable.
def rejection(claim: Claim, evidence: list[str]) -> str | None:
    if not claim.cites:
        return "cites nothing"

    missing = [n for n in claim.cites if n < 1 or n > len(evidence)]
    if missing:
        return f"cites {missing}, but only {len(evidence)} entries were retrieved"

    cited = " ".join(evidence[n - 1] for n in claim.cites)
    invented = _numbers(claim.text) - _numbers(cited)
    if invented:
        return f"states {sorted(invented)}, which is not in the evidence it cites"

    return None


def grounded(claim: Claim, evidence: list[str]) -> bool:
    return rejection(claim, evidence) is None


async def summarize(question: str, evidence: list[str]) -> Result:
    if not evidence:
        return Result()

    numbered = "\n".join(f"[{n}] {body}" for n, body in enumerate(evidence, 1))
    logger.info("asking: %r over %d entries", question, len(evidence))

    answer = await ask(GROUNDED_ANSWER.format(evidence=numbered, question=question), Answer)
    if answer is None:
        return Result()

    kept = []
    for claim in answer.claims:
        why = rejection(claim, evidence)
        if why is None:
            kept.append(claim)
            logger.info("  kept    %r %s", claim.text, claim.cites)
        else:
            logger.warning("  DROPPED %r %s — %s", claim.text, claim.cites, why)

    # a caveat asserts no fact, so it cites nothing — but it may not smuggle in a number
    note = answer.note
    if note and (invented := _numbers(note) - _numbers(" ".join(evidence))):
        logger.warning("  DROPPED note %r — states %s", note, sorted(invented))
        note = None

    logger.info("answered %r: %d/%d claims survived", question, len(kept), len(answer.claims))
    return Result(
        claims=kept,
        note=note,
        insufficient_evidence=answer.insufficient_evidence or not kept,
        dropped=len(answer.claims) - len(kept),
    )
