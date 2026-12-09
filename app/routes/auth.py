"""账号注册、登录、刷新和会话撤销。"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import Authentication, token_hash, unauthorized
from app.db.tables import AuthSession, User
from app.db.travel import TravelStore
from app.dependencies import get_access_payload, get_auth, get_current_user, get_store
from app.models.auth import (
    Login,
    Refresh,
    Register,
    TokenPair,
    TokenPayload,
    UserInfo,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenPair, status_code=201)
async def register(
    body: Register,
    response: Response,
    auth: Authentication = Depends(get_auth),
    store: TravelStore = Depends(get_store),
):
    response.headers["Cache-Control"] = "no-store"
    async with AsyncSession(store.engine) as session, session.begin():
        return await auth.register(
            session, body.username, body.password.get_secret_value(), body.invite_code
        )


@router.post("/login", response_model=TokenPair)
async def login(
    body: Login,
    response: Response,
    auth: Authentication = Depends(get_auth),
    store: TravelStore = Depends(get_store),
):
    response.headers["Cache-Control"] = "no-store"
    async with AsyncSession(store.engine) as session, session.begin():
        return await auth.login(
            session, body.username, body.password.get_secret_value()
        )


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    body: Refresh,
    response: Response,
    auth: Authentication = Depends(get_auth),
    store: TravelStore = Depends(get_store),
):
    response.headers["Cache-Control"] = "no-store"
    raw = body.refresh_token.get_secret_value()
    payload = auth.verify(raw, "refresh")
    async with AsyncSession(store.engine) as session, session.begin():
        user, login = await auth.identity(session, payload, lock=True)
        if login.refresh_token_hash != token_hash(raw):
            raise unauthorized()
        pair = auth.pair(user.id, login.id, login.expires_at)
        login.refresh_token_hash = token_hash(pair.refresh_token)
        return pair


@router.get("/me", response_model=UserInfo)
async def me(
    response: Response,
    user: User = Depends(get_current_user),
    store: TravelStore = Depends(get_store),
):
    response.headers["Cache-Control"] = "no-store"
    preferences = await store.preferences.get(user.id)
    return UserInfo(
        id=user.id,
        username=user.username,
        invite_code=user.invite_code,
        onboarding_required=preferences.onboarding_required,
    )


@router.post("/logout", status_code=204)
async def logout(
    payload: TokenPayload = Depends(get_access_payload),
    user: User = Depends(get_current_user),
    store: TravelStore = Depends(get_store),
):
    async with AsyncSession(store.engine) as session, session.begin():
        await session.execute(
            delete(AuthSession).where(
                AuthSession.id == payload.sid,
                AuthSession.user_id == user.id,
            )
        )
