from app.generation.base import LLMProvider

from app.generation.openai_provider import OpenAIProvider
from app.generation.gemini_provider import GeminiProvider
from app.generation.mistral_provider import MistralProvider


def get_llm_provider(provider: str) -> LLMProvider:

    provider = provider.lower()

    if provider == "openai":
        return OpenAIProvider()

    if provider == "gemini":
        return GeminiProvider()

    if provider == "mistral":
        return MistralProvider()

    raise ValueError(
        f"Unsupported LLM provider: {provider}"
    )