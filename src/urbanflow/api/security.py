from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
) -> None:
    expected = request.app.state.runtime.settings.api_key
    if expected and (x_api_key is None or not hmac.compare_digest(expected, x_api_key)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")


async def actor_name(x_actor: str | None = Header(default=None)) -> str:
    return x_actor or "api-user"
