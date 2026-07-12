from pydantic import BaseModel

from app.ai.client import ask
from app.ai.prompts import PARTY_NAMES


class Parties(BaseModel):
    names: list[str]


# Names only — never spans, never ids. The caller finds each name in the source text
# itself, so a name the model invented has nowhere to land.
async def propose_parties(body: str) -> list[str]:
    result = await ask(PARTY_NAMES.format(body=body), Parties)
    return result.names if result else []
