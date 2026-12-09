"""按账号读取和保存旅行偏好。"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.tables import User, UserPreference
from app.models.preferences import (
    CompletePreferenceOnboarding,
    EditPreferences,
    Preferences,
)


class PreferencesChanged(Exception):
    """偏好已由另一个入口更新。"""


class PreferenceStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    @staticmethod
    def _snapshot(row: UserPreference | None) -> Preferences:
        if row is None:
            return Preferences()
        return Preferences(
            content=row.content,
            onboarding_required=row.onboarding_completed_at is None,
            updated_at=row.updated_at,
        )

    async def get(self, user_id: str) -> Preferences:
        async with AsyncSession(self.engine) as session:
            return self._snapshot(await session.get(UserPreference, user_id))

    async def save(
        self, user_id: str, change: EditPreferences | CompletePreferenceOnboarding
    ) -> Preferences:
        async with AsyncSession(self.engine) as session, session.begin():
            # 老账号第一次保存时还没有偏好行，统一锁账号行来串行化写入。
            await session.scalar(
                select(User.id).where(User.id == user_id).with_for_update()
            )
            row = await session.get(UserPreference, user_id)
            current = self._snapshot(row)
            if isinstance(change, CompletePreferenceOnboarding):
                if not current.onboarding_required:
                    return current
                content = change.answers.to_text()
            else:
                content = change.content
                if current.content == content and not current.onboarding_required:
                    return current
                if (
                    current.onboarding_required
                    or current.updated_at != change.updated_at
                ):
                    raise PreferencesChanged

            now = datetime.now(UTC)
            if row is None:
                row = UserPreference(user_id=user_id, onboarding_completed_at=now)
                session.add(row)
            elif current.onboarding_required:
                row.onboarding_completed_at = now
            row.content = content
            row.updated_at = now
            return self._snapshot(row)
