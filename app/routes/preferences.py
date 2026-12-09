"""当前账号的旅行偏好。"""

from fastapi import APIRouter, Depends, HTTPException, Response

from app.db.preferences import PreferencesChanged
from app.db.tables import User
from app.db.travel import TravelStore
from app.dependencies import get_current_user, get_store
from app.models.preferences import (
    CompletePreferenceOnboarding,
    EditPreferences,
    Preferences,
)

router = APIRouter(
    prefix="/api/me/preferences",
    tags=["preferences"],
    dependencies=[Depends(get_current_user)],
)


@router.get("")
async def get_preferences(
    response: Response,
    user: User = Depends(get_current_user),
    store: TravelStore = Depends(get_store),
) -> Preferences:
    response.headers["Cache-Control"] = "no-store"
    return await store.preferences.get(user.id)


@router.patch("")
async def update_preferences(
    change: EditPreferences | CompletePreferenceOnboarding,
    response: Response,
    user: User = Depends(get_current_user),
    store: TravelStore = Depends(get_store),
) -> Preferences:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await store.preferences.save(user.id, change)
    except PreferencesChanged:
        raise HTTPException(409, "旅行偏好已更新，请重新读取后再保存。") from None
