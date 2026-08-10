from abc import ABC, abstractmethod
from langchain_openai import ChatOpenAI
from ..common.models.globals import Config, ServerLocation, LLMProvider

PROVIDER_BASE_URLS = {
    LLMProvider.GROQ: "https://api.groq.com/openai/v1",
    LLMProvider.OPENROUTER: "https://openrouter.ai/api/v1",
    LLMProvider.GEMINI: "https://generativelanguage.googleapis.com/v1beta/openai/",
    LLMProvider.OPENAI: "https://api.openai.com/v1",
}


class LLMService(ABC):
    """Abstract base class for text/vision chat model providers."""

    @abstractmethod
    def create_text_model(self) -> ChatOpenAI:
        pass

    @abstractmethod
    def create_image_model(self) -> ChatOpenAI:
        pass


class DockerLLMService(LLMService):
    """Self-hosted OpenAI-compatible endpoint (e.g. local Ollama) - no API key required."""

    def __init__(self, config: Config):
        self.config = config
        self.base_url = config.llm_base_url or "http://localhost:11434/v1"

    def create_text_model(self) -> ChatOpenAI:
        return ChatOpenAI(model=self.config.llm_text_model, api_key="ollama", base_url=self.base_url)

    def create_image_model(self) -> ChatOpenAI:
        return ChatOpenAI(model=self.config.llm_image_model, api_key="ollama", base_url=self.base_url)


class ExternalLLMService(LLMService):
    """Hosted provider (Groq, OpenRouter, Gemini, OpenAI) - reads the provider and API key
    from the admin-configured DB Config, so the key can be rotated from the admin panel
    without touching code or .env."""

    def __init__(self, config: Config):
        if not config.llm_provider:
            raise ValueError("llm_provider must be set in admin config when llm_location is EXTERNAL")
        if not config.llm_api_key:
            raise ValueError("llm_api_key must be set in admin config when llm_location is EXTERNAL")
        self.config = config
        self.base_url = config.llm_base_url or PROVIDER_BASE_URLS[config.llm_provider]

    def create_text_model(self) -> ChatOpenAI:
        return ChatOpenAI(model=self.config.llm_text_model, api_key=self.config.llm_api_key, base_url=self.base_url)

    def create_image_model(self) -> ChatOpenAI:
        return ChatOpenAI(model=self.config.llm_image_model, api_key=self.config.llm_api_key, base_url=self.base_url)


def get_llm_service(config: Config) -> LLMService:
    """Factory - returns the correct LLMService based on admin config."""
    if config.llm_location == ServerLocation.DOCKER:
        return DockerLLMService(config)
    elif config.llm_location == ServerLocation.EXTERNAL:
        return ExternalLLMService(config)
    raise ValueError(f"Unsupported LLM location: {config.llm_location}")