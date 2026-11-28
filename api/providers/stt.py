"""STTClient implementations (Mock / Whisper stub for Phase 0)."""

from typing import Any, Dict

from providers.base import STTClient


class MockSTTClient(STTClient):
    """Prototype fallback when speech recognition runs in the browser."""

    provider_name = "mock"

    async def transcribe(self, audio_bytes: bytes, *, filename: str = "audio.webm") -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "filename": filename,
            "bytes_received": len(audio_bytes),
            "text": "Sample transcribed candidate response.",
            "words": [
                {"word": "Sample", "start": 0.0, "end": 0.4},
                {"word": "transcribed", "start": 0.45, "end": 1.0},
                {"word": "candidate", "start": 1.05, "end": 1.5},
                {"word": "response.", "start": 1.55, "end": 2.0},
            ],
        }
