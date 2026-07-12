"""Grounded answering.

The model is handed numbered evidence and may only rearrange it. Whatever it emits is
verified in code — not in the prompt:

  1. every CLAIM must cite an entry we actually retrieved
  2. every number in a claim must appear verbatim in an entry that claim cites

A claim failing either check is stripped, and the log says why. A hallucinated order
number is therefore impossible to show the owner, not merely unlikely.

`note` is separate on purpose. "The messages do not state a total" asserts no fact and
so has nothing to cite — but it must still not smuggle in a number, so it is checked
against the whole evidence set.
"""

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


def rejection(claim: Claim, evidence: list[str]) -> str | None:
    """Why this claim may not be shown. None if it is grounded."""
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
        logger.info("no evidence for %r — the model is not asked", question)
        return Result()

    numbered = "\n".join(f"[{n}] {body}" for n, body in enumerate(evidence, 1))
    logger.info("asking: %r over %d entries", question, len(evidence))

    answer = await ask(GROUNDED_ANSWER.format(evidence=numbered, question=question), Answer)
    if answer is None:
        logger.error("no answer from the model for %r", question)
        return Result()

    kept: list[Claim] = []
    for claim in answer.claims:
        why = rejection(claim, evidence)
        if why is None:
            kept.append(claim)
            logger.info("  kept    %r %s", claim.text, claim.cites)
        else:
            logger.warning("  DROPPED %r %s — %s", claim.text, claim.cites, why)

    # a caveat may not smuggle in a number that no message states
    note = answer.note
    if note and (invented := _numbers(note) - _numbers(" ".join(evidence))):
        logger.warning("  DROPPED note %r — states %s", note, sorted(invented))
        note = None

    logger.info(
        "answered %r: %d/%d claims survived the gate%s",
        question,
        len(kept),
        len(answer.claims),
        ", model said the evidence was insufficient" if answer.insufficient_evidence else "",
    )
    return Result(
        claims=kept,
        note=note,
        insufficient_evidence=answer.insufficient_evidence or not kept,
        dropped=len(answer.claims) - len(kept),
    )
