"""Shared demo-token authentication dependency."""

from typing import Any, Callable, Dict, Optional

from fastapi import HTTPException

from providers import ProviderRegistry


def make_current_user(get_providers: Callable[[], ProviderRegistry]) -> Callable[[Optional[str]], Dict[str, Any]]:
    def current_user(authorization: Optional[str]) -> Dict[str, Any]:
        token = (authorization or "").removeprefix("Bearer ").strip()
        if not token.startswith("demo-token-"):
            raise HTTPException(status_code=401, detail="Sign in first (missing or invalid token).")
        user = get_providers().store.get_user(token.removeprefix("demo-token-"))
        if not user:
            raise HTTPException(status_code=401, detail="Unknown user for this token.")
        return user

    return current_user
