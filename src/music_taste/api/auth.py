"""Sign-in routes. The session token travels only in an HttpOnly cookie."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from music_taste.api.deps import SESSION_COOKIE, SessionDep, SettingsDep, require_login
from music_taste.security import LoginLockedError, LoginService

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1000)


class Me(BaseModel):
    username: str


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
def login(
    credentials: Credentials, response: Response, session: SessionDep, settings: SettingsDep
) -> None:
    if not settings.login_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="ログインが未設定です。")
    try:
        token = LoginService(session, settings).sign_in(credentials.username, credentials.password)
    except LoginLockedError as e:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="ログインの失敗が続いたため、しばらく待ってからやり直してください。",
            headers={"Retry-After": str(math.ceil(e.retry_after.total_seconds()))},
        ) from None
    if token is None:
        # The failure is recorded; commit it even though the request fails.
        session.commit()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="ユーザー名かパスワードが違います。"
        )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        # Lax: the cookie is not sent on cross-site POSTs, which blocks CSRF on the API.
        samesite="lax",
        path="/",
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> None:
    LoginService(session, settings).sign_out(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=settings.cookie_secure, samesite="lax", path="/"
    )


@router.get("/me", dependencies=[Depends(require_login)])
def me(settings: SettingsDep) -> Me:
    return Me(username=settings.login_username or "")
