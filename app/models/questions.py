"""聊天中的选择题。"""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class Question(BaseModel):
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ] = Field(description="简短明确的问题文本，不重复用户已知信息。")
    answer_label: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=24),
        ]
        | None
    ) = Field(
        default=None,
        description="简短名词短语，用作用户答案前缀（如「出发城市」「旅行时长」），不加问号或冒号。",
    )
    options: Annotated[
        list[
            Annotated[
                str,
                StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
            ]
        ],
        Field(
            min_length=2,
            max_length=4,
            description="2 至 4 个互不重复、常见或具代表性的参考选项（前端支持用户不选选项而直接自由输入回答）。",
        ),
    ]


class Questions(BaseModel):
    """用一张问题卡片向用户询问 1 至 3 个彼此独立的问题；调用后本轮立即结束，等待用户回复。

    凡是需要向用户提问时统一使用此工具——既可用于理解用户的当下状态、想经历的氛围、节奏与留白，
    也可用于补充出发地、时长、预算等客观条件，或请用户做选择与确认。
    前端支持用户对每题自由输入回答，不受限于给定选项，因此为每题提供 2 至 4 个贴合语境的参考选项即可。
    只问真正能帮用户理清想法或推进当前对话的内容，不重复已知信息；题目和选项只放在卡片中，无需在正文重复。
    每题提供简短问题、答案前缀（如问「这趟更想怎样度过？」时前缀写「期待体验」，
    问「你想从哪个城市出发？」时前缀写「出发城市」）以及 2 至 4 个参考选项。
    """

    questions: Annotated[list[Question], Field(min_length=1, max_length=3)]
