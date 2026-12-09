"""用户填写和编辑的旅行偏好。"""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

CONTENT_LIMIT = 10_000
PreferenceText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=CONTENT_LIMIT, pattern=r"^[^\x00]*$"
    ),
]
Answer = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[^\x00]*$")
]


class Preferences(BaseModel):
    content: str = ""
    onboarding_required: bool = False
    updated_at: AwareDatetime | None = None


class EditPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: PreferenceText
    updated_at: AwareDatetime | None


class PreferenceAnswers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: Answer = ""
    transport: Answer = ""
    accommodation: Answer = ""
    interests: Answer = ""
    budget: Answer = ""

    def to_text(self) -> str:
        answers = (
            ("常住城市", self.city),
            ("出行方式", self.transport),
            ("住宿偏好", self.accommodation),
            ("旅行兴趣", self.interests),
            ("预算偏好", self.budget),
        )
        return "\n".join(f"{label}：{answer}" for label, answer in answers if answer)


class CompletePreferenceOnboarding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: PreferenceAnswers


class PreferenceEdit(BaseModel):
    before: Annotated[
        PreferenceText | None,
        Field(
            description="要修改或删除的原文，逐字引用且只出现一次。新增偏好时填 null。"
        ),
    ]
    after: Annotated[
        PreferenceText, Field(description="替换或追加的自然语言，删除时填空字符串。")
    ]
