"""会话 API 的请求与响应模型。"""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    outcome: str
    updated_at: Annotated[
        datetime, AfterValidator(lambda value: value.replace(tzinfo=UTC))
    ]


class ConversationTitle(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]
