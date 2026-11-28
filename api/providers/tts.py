"""TTSClient implementations (Browser speech synthesis descriptor / Mock)."""

from typing import Any, Dict

from providers.base import TTSClient


class BrowserTTSClient(TTSClient):
    """Delegates audio synthesis to the browser Web Speech API."""

    provider_name = "browser"

    async def synthesize(self, text: str, *, voice: str = "default") -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "mode": "client_speech_synthesis",
            "voice": voice,
            "text": text,
        }
