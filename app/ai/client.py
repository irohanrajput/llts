"""The only place the LLM SDK is imported. Domains call app.ai, never a vendor."""

from google import genai
from pydantic import BaseModel

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


async def ask(prompt: str, schema: type[BaseModel]) -> BaseModel | None:
    """One call, one structured answer. None if the model is unavailable or errors —
    the caller treats that as 'no result', never as a failure of the request."""
    if not settings.gemini_api_key:
        return None

    try:
        response = await genai.Client(api_key=settings.gemini_api_key).aio.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": schema},
        )
        return response.parsed
    except Exception as exc:
        logger.error("llm call failed: %s", exc)
        return None
