"""Provider factory wiring configuration to concrete implementations."""

from dataclasses import dataclass

from config import Settings
from providers.base import CodeRunner, LLMClient, STTClient, Storage, Store, TTSClient
from providers.code_runner import MockCodeRunner
from providers.llm import AnthropicLLMClient, GeminiLLMClient, MockLLMClient, OpenAILLMClient
from providers.storage import LocalStorage
from providers.store import SQLiteStore
from providers.stt import MockSTTClient
from providers.tts import BrowserTTSClient


@dataclass
class ProviderRegistry:
    llm: LLMClient
    stt: STTClient
    tts: TTSClient
    code_runner: CodeRunner
    storage: Storage
    store: Store


def build_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider.lower()
    if provider == "openai":
        return OpenAILLMClient(api_key=settings.openai_api_key, model=settings.llm_model)
    if provider == "gemini":
        return GeminiLLMClient(api_key=settings.gemini_api_key, model=settings.llm_model)
    if provider == "anthropic":
        return AnthropicLLMClient(api_key=settings.anthropic_api_key, model=settings.llm_model)
    return MockLLMClient(model=settings.llm_model)


def build_providers(settings: Settings) -> ProviderRegistry:
    return ProviderRegistry(
        llm=build_llm_client(settings),
        stt=MockSTTClient(),
        tts=BrowserTTSClient(),
        code_runner=MockCodeRunner(),
        storage=LocalStorage(settings.storage_dir),
        store=SQLiteStore(settings.database_path),
    )
