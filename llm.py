"""
模型工厂：创建一个兼容 OpenAI 接口的对话模型（DeepSeek）。

API Key 通过环境变量 DEEPSEEK_API_KEY 注入，不要写进代码。
"""
import os

from langchain_openai import ChatOpenAI

# 模型名可通过环境变量覆盖，默认使用 deepseek-chat
DEFAULT_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")


def get_llm(temperature: float = 0.3) -> ChatOpenAI:
    """返回一个对话模型实例。temperature 越低，输出越稳定。"""
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("请先设置环境变量 DEEPSEEK_API_KEY")
    return ChatOpenAI(
        model=DEFAULT_MODEL,
        api_key=api_key,
        base_url=BASE_URL,
        temperature=temperature,
    )
