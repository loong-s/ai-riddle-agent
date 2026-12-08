"""
状态定义：整局猜字谜过程中需要在节点之间传递的全部数据。

LangGraph 的 State 就是一个 TypedDict：
  - 节点函数接收当前状态，返回“要更新的字段”；
  - 框架把返回值合并回状态，再交给下一个节点。
"""
from typing import Annotated, Any, TypedDict


def merge_messages(existing: list, new: list) -> list:
    """
    messages 字段的合并规则：追加而不是覆盖。
    节点只需返回“本节点新增的消息”，框架会自动拼到已有消息后面。
    """
    return existing + new


class RiddleState(TypedDict):
    # 对话历史：[{"role": "user"|"assistant", "content": "..."}]
    messages: Annotated[list[dict[str, Any]], merge_messages]

    # 当前谜面，例如「一口咬掉牛尾巴」（打一字）
    current_riddle: str

    # 当前谜底，例如「告」
    current_answer: str

    # 当前谜题的提示（出题时一并生成，用户要提示时使用）
    current_hint: str

    # 本局已经出过的谜面，避免重复出题
    used_riddles: list[str]

    # 当前阶段：asking 出题中 / correct 已答对 / wrong 答错 / revealed 已公布答案
    status: str
