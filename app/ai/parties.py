"""Party-name proposal.

The model returns names — never spans, never identifiers. The caller locates each name
in the source text itself, so a name the model invented has nowhere to land.
"""

from pydantic import BaseModel

from app.ai.client import ask
from app.ai.prompts import PARTY_NAMES


class Parties(BaseModel):
    names: list[str]


async def propose_parties(body: str) -> list[str]:
    result = await ask(PARTY_NAMES.format(body=body), Parties)
    return result.names if result else []
