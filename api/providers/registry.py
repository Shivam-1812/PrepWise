"""Provider factory wiring configuration to concrete implementations."""

from dataclasses import dataclass

from config import Settings
from providers.base import CodeRunner, LLMClient, STTClient, Storage, Store, TTSClient
from providers.code_runner import Judge0CodeRunner, LocalCodeRunner, MockCodeRunner
from providers.llm_cache import CachingLLMClient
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


def _maybe_cached(llm: LLMClient, settings: Settings) -> LLMClient:
    mode = settings.llm_cache.lower()
    if mode == "off" or llm.provider_name == "mock":
        return llm
    return CachingLLMClient(llm, f"{settings.storage_dir}/llm_cache.json", mode)


def build_code_runner(settings: Settings) -> CodeRunner:
    provider = settings.code_runner_provider.lower()
    if provider == "judge0":
        return Judge0CodeRunner(settings.judge0_api_url, settings.judge0_api_key)
    if provider == "mock":
        return MockCodeRunner()
    return LocalCodeRunner()


def build_providers(settings: Settings) -> ProviderRegistry:
    return ProviderRegistry(
        llm=_maybe_cached(build_llm_client(settings), settings),
        stt=MockSTTClient(),
        tts=BrowserTTSClient(),
        code_runner=build_code_runner(settings),
        storage=LocalStorage(settings.storage_dir),
        store=SQLiteStore(settings.database_path),
    )
