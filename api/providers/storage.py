"""Storage implementations (Local filesystem for prototype)."""

from pathlib import Path

from providers.base import Storage


class LocalStorage(Storage):
    """Stores resumes, reports, and artifacts under a local directory."""

    provider_name = "local"

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, relative_path: str) -> Path:
        target = (self.base_dir / relative_path).resolve()
        if not target.is_relative_to(self.base_dir.resolve()):
            raise ValueError("Path escapes storage root")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def save_bytes(self, relative_path: str, data: bytes) -> str:
        target = self._resolve(relative_path)
        target.write_bytes(data)
        return str(target)

    def read_bytes(self, relative_path: str) -> bytes:
        target = self._resolve(relative_path)
        return target.read_bytes()

    def exists(self, relative_path: str) -> bool:
        target = self._resolve(relative_path)
        return target.is_file()
