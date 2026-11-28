"""Provider interfaces for external dependencies.

Every external dependency sits behind a small interface so the prototype
uses lightweight implementations that can be swapped in production without
changing interview, analysis, or reporting logic.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class LLMClient(ABC):
    """Interface for text and structured JSON generation via an LLM."""

    provider_name: str = "base"

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> Dict[str, Any]:
        """Generate a response and return metadata + text."""

    @abstractmethod
    async def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        """Generate a structured JSON object."""


class STTClient(ABC):
    """Interface for speech-to-text transcription."""

    provider_name: str = "base"

    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, *, filename: str = "audio.webm") -> Dict[str, Any]:
        """Transcribe audio bytes into text and word timestamps."""


class TTSClient(ABC):
    """Interface for text-to-speech synthesis."""

    provider_name: str = "base"

    @abstractmethod
    async def synthesize(self, text: str, *, voice: str = "default") -> Dict[str, Any]:
        """Synthesize text into audio bytes or client-side speech instructions."""


class CodeRunner(ABC):
    """Interface for executing candidate code against test cases."""

    provider_name: str = "base"

    @abstractmethod
    async def run_code(
        self,
        language: str,
        source_code: str,
        test_cases: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Execute code against test cases and return per-test verdicts."""


class Storage(ABC):
    """Interface for storing uploaded resumes, generated PDFs, and artifacts."""

    provider_name: str = "base"

    @abstractmethod
    def save_bytes(self, relative_path: str, data: bytes) -> str:
        """Persist bytes and return the stored path or URI."""

    @abstractmethod
    def read_bytes(self, relative_path: str) -> bytes:
        """Read bytes from storage."""

    @abstractmethod
    def exists(self, relative_path: str) -> bool:
        """Return whether an object exists at relative_path."""


class Store(ABC):
    """Interface for persistent application state (SQLite in prototype)."""

    provider_name: str = "base"

    @abstractmethod
    def init_schema(self) -> None:
        """Create required tables if they do not exist."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verify store connectivity."""

    @abstractmethod
    def get_or_create_demo_user(self, email: str, name: str) -> Dict[str, Any]:
        """Fetch or create the fixed demo user."""

    @abstractmethod
    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a user by ID."""

    @abstractmethod
    def save_profile(
        self,
        user_id: str,
        *,
        source_type: str,
        raw_text: str,
        parsed: Dict[str, Any],
        skill_check: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Create or replace the user's profile (resets the baseline)."""

    @abstractmethod
    def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the user's profile with JSON columns decoded."""

    @abstractmethod
    def save_baseline(self, user_id: str, score: float, feedback: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Store the baseline communication score on the user's profile."""

    # ---- Phase 2+ persistence (implemented in providers/store_app.py for SQLite) ----

    @abstractmethod
    def save_plan(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def get_latest_plan(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def get_plan(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def create_session(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def get_session(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def update_session(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def list_sessions(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def add_turn(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def list_turns(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def save_scores(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def get_scores(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def upsert_weakness(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""

    @abstractmethod
    def list_weaknesses(self, *args: Any, **kwargs: Any) -> Any:
        """See providers/store_app.py for the contract."""
