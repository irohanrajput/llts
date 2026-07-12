"""Grounded answering.

The model is handed numbered evidence and may only rearrange it. Whatever it emits is
then verified in code — not in the prompt:

  1. every citation must point at an entry we actually retrieved
  2. every number in a claim must appear verbatim in an entry that claim cites

A claim that fails either check is stripped. That is what makes a hallucinated order
number impossible to show the owner, rather than merely unlikely.
"""

import re

from pydantic import BaseModel

from app.ai.client import ask
from app.ai.prompts import GROUNDED_ANSWER

NUMBER = re.compile(r"\d[\d,]*")


class Claim(BaseModel):
    text: str
    cites: list[int]


class Answer(BaseModel):
    claims: list[Claim]
    insufficient_evidence: bool


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in NUMBER.findall(text)}


def grounded(claim: Claim, evidence: list[str]) -> bool:
    if not claim.cites or any(n < 1 or n > len(evidence) for n in claim.cites):
        return False

    cited = " ".join(evidence[n - 1] for n in claim.cites)
    return _numbers(claim.text) <= _numbers(cited)


async def summarize(question: str, evidence: list[str]) -> tuple[list[Claim], bool, int]:
    """-> (verified claims, insufficient_evidence, claims the gate stripped)"""
    if not evidence:
        return [], True, 0

    numbered = "\n".join(f"[{n}] {body}" for n, body in enumerate(evidence, 1))
    answer = await ask(GROUNDED_ANSWER.format(evidence=numbered, question=question), Answer)
    if answer is None:
        return [], True, 0

    kept = [c for c in answer.claims if grounded(c, evidence)]
    dropped = len(answer.claims) - len(kept)

    return kept, answer.insufficient_evidence or not kept, dropped
