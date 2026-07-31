import logging

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion

from ..config import settings

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Single source of truth for which models back every agentic LLM call in the app.
# Callers should not hardcode model names of their own — go through LLMService's defaults.
DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"


class LLMService:
    """Chat-completions client — calls Gemini first, falling back to Groq if Gemini errors."""

    def __init__(self):
        self._primary = AsyncOpenAI(api_key=settings.gemini_api_key, base_url=GEMINI_BASE_URL)
        self._fallback = AsyncOpenAI(api_key=settings.groq_api_key, base_url=GROQ_BASE_URL)

    async def chat_completion(
        self,
        *,
        model: str = DEFAULT_GEMINI_MODEL,
        fallback_model: str = DEFAULT_GROQ_MODEL,
        **kwargs,
    ) -> ChatCompletion:
        try:
            return await self._primary.chat.completions.create(model=model, **kwargs)
        except Exception:
            logger.warning("Gemini request failed, falling back to Groq", exc_info=True)
            return await self._fallback.chat.completions.create(model=fallback_model, **kwargs)

    async def groq_chat_completion(self, *, model: str, **kwargs) -> ChatCompletion:
        """Calls Groq directly, skipping the Gemini primary — use for models (e.g. vision)
        that Gemini's endpoint doesn't serve, so callers don't pay a guaranteed-failed round trip."""
        return await self._fallback.chat.completions.create(model=model, **kwargs)

    async def close(self):
        await self._primary.close()
        await self._fallback.close()


def get_llm_service() -> LLMService:
    """Factory — returns the LLM client (Gemini primary, Groq fallback) used for every agentic operation."""
    return LLMService()
