"""
工具定义：用 LangChain 的 @tool 装饰器把普通 Python 函数注册为模型可调用的工具。

出题节点会把“谜面 -> 谜底 / 提示”登记到 RiddleBank；
提示节点、公布答案节点把工具绑定到模型上，模型决定调用哪个工具、传什么参数，
框架负责解析参数、执行函数，并把返回结果回填到对话中。
"""
from langchain_core.tools import tool


class RiddleBank:
    """本局已出字谜的题库：谜面 -> {"answer": 谜底, "hint": {"1": 字形提示, "2": 字义提示}}"""

    def __init__(self):
        self._bank: dict[str, dict] = {}

    def register(self, riddle: str, answer: str, hint: str) -> None:
        self._bank[riddle] = {
            "answer": answer,
            "hint": {
                "1": f"从字形上想：{hint}",
                "2": f"从字义上想：{hint}",
            },
        }

    def get(self, riddle: str) -> dict | None:
        # 精确匹配失败时，用“包含”关系再找一次，容忍模型复述谜面时的细微差异
        if riddle in self._bank:
            return self._bank[riddle]
        for key, value in self._bank.items():
            if key in riddle or riddle in key:
                return value
        return None


bank = RiddleBank()


@tool
def get_hint(riddle: str, kind: str) -> str:
    """根据谜面和提示类型获取字谜提示。riddle 是谜面原文，kind 为 "1"（字形提示）或 "2"（字义提示）。"""
    data = bank.get(riddle)
    if not data:
        return "未找到这道题的提示"
    return data["hint"].get(kind, data["hint"]["1"])


@tool
def get_answer(riddle: str) -> str:
    """根据谜面获取字谜谜底。riddle 是谜面原文。"""
    data = bank.get(riddle)
    if not data:
        return "未找到这道题的谜底"
    return data["answer"]
