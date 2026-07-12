"""Grounded answering.

The model is handed numbered evidence and may only rearrange it. Whatever it emits is
then verified in code — not in the prompt:

  1. every citation must point at an entry we actually retrieved
  2. every number in a claim must appear verbatim in an entry that claim cites

A claim that fails either check is stripped, and the log says exactly why. That is what
makes a hallucinated order number impossible to show the owner, rather than unlikely.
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
    insufficient_evidence: bool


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


async def summarize(question: str, evidence: list[str]) -> tuple[list[Claim], bool, int]:
    """-> (verified claims, insufficient_evidence, claims the gate stripped)"""
    if not evidence:
        logger.info("no evidence for %r — the model is not asked", question)
        return [], True, 0

    numbered = "\n".join(f"[{n}] {body}" for n, body in enumerate(evidence, 1))
    logger.info("asking: %r over %d entries", question, len(evidence))

    answer = await ask(GROUNDED_ANSWER.format(evidence=numbered, question=question), Answer)
    if answer is None:
        logger.error("no answer from the model for %r", question)
        return [], True, 0

    kept: list[Claim] = []
    for claim in answer.claims:
        why = rejection(claim, evidence)
        if why is None:
            kept.append(claim)
            logger.info("  kept    %r %s", claim.text, claim.cites)
        else:
            logger.warning("  DROPPED %r %s — %s", claim.text, claim.cites, why)

    dropped = len(answer.claims) - len(kept)
    insufficient = answer.insufficient_evidence or not kept

    logger.info(
        "answered %r: %d/%d claims survived the gate%s",
        question,
        len(kept),
        len(answer.claims),
        ", model said the evidence was insufficient" if answer.insufficient_evidence else "",
    )
    return kept, insufficient, dropped
