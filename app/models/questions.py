"""聊天中的选择题。"""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class Question(BaseModel):
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    answer_label: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=24),
        ]
        | None
    ) = Field(
        default=None,
        description="每题都提供一个简短的名词短语，用作用户答案的前缀，如出发城市、旅行时长。不加问号或冒号。",
    )
    options: Annotated[
        list[
            Annotated[
                str,
                StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
            ]
        ],
        Field(min_length=2, max_length=4),
    ]


class Questions(BaseModel):
    """用一张卡询问最多三个可独立回答的选择题，然后结束本轮，等待用户回复。

    只问当前推进旅行所需且尚未了解的内容。每题写一个简短问题、一个答案前缀和两到四个不同的单选项。
    例如问「你想从哪个城市出发？」时，答案前缀写「出发城市」，用户选上海后显示「出发城市：上海」。
    用户可以只答其中几题，也可以直接用文字回答。开放题直接用文字问。
    """

    questions: Annotated[list[Question], Field(min_length=1, max_length=3)]
