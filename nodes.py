"""
节点与路由：流程图里的每个“方块”和“箭头”。

流程（见 graph.py）：
  用户消息 ──路由──> ask_riddle（出题 / 换题 / 还没有题）
                  ├─> judge（正常回答）──答对──> ask_riddle
                  │                   └─答错──> END（等待用户继续猜）
                  ├─> hint（用户要提示，先 interrupt 询问提示类型）
                  └─> reveal（用户放弃，公布答案）

模型只在节点内部负责“具体的语言工作”（出题、判题、组织回复），
“下一步去哪”全部由代码里的条件边决定。
"""
import json
import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.types import interrupt

import llm as llm_factory
import prompts
from tools import bank, get_answer, get_hint


# ---------- 工具函数 ----------

def last_user_message(state: dict) -> str:
    """取用户最近一条消息（跳过工具节点写入的中间消息）。"""
    for msg in reversed(state["messages"]):
        if msg.get("role") == "user":
            return msg.get("content", "")
    return ""


def ask_llm(system_prompt: str, user_text: str, temperature: float = 0.3) -> str:
    """最简单的模型调用：系统提示词 + 用户输入 -> 文本回复。"""
    llm = llm_factory.get_llm(temperature)
    response = llm.invoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_text),
    ])
    return response.content


def ask_llm_with_tools(system_prompt: str, user_text: str, tools: list) -> str:
    """
    把工具绑定到模型上，并处理“模型要求调用工具 -> 执行 -> 回填结果 -> 模型继续回答”的循环。

    流程：
      1. llm.bind_tools(tools)：把工具的名称、说明、参数结构告诉模型；
      2. 模型返回 AIMessage.tool_calls（含工具名和解析好的参数）；
      3. 代码执行对应工具，把结果作为 ToolMessage 追加到对话；
      4. 再调用一次模型，模型基于工具结果生成最终回复。
    """
    llm = llm_factory.get_llm(0.3).bind_tools(tools)
    tool_map = {t.name: t for t in tools}

    history = [SystemMessage(content=system_prompt), HumanMessage(content=user_text)]
    response = llm.invoke(history)
    history.append(response)

    # 模型可能连续调用多个工具，所以用循环处理
    while getattr(response, "tool_calls", None):
        for call in response.tool_calls:
            tool_fn = tool_map[call["name"]]
            result = tool_fn.invoke(call["args"])       # 参数已由框架解析成 dict
            history.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
        response = llm.invoke(history)                   # 带着工具结果再问一次
        history.append(response)

    return response.content


def parse_riddle_json(text: str) -> dict:
    """解析出题节点返回的 JSON；模型偶尔会在 JSON 外多写几句话，这里做容错。"""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group())
        raise


# ---------- 节点 ----------

def ask_riddle(state: dict) -> dict:
    """出题节点：生成一道没出过的字谜，并把谜面 / 谜底 / 提示登记到题库。"""
    used = state.get("used_riddles") or []
    used_text = "\n".join(f"- {r}" for r in used) or "（暂无）"
    raw = ask_llm(prompts.ASK_RIDDLE_PROMPT.format(used_riddles=used_text),
                  "请出题", temperature=0.8)
    data = parse_riddle_json(raw)
    riddle, answer, hint = data["riddle"].strip(), data["answer"].strip(), data["hint"].strip()

    bank.register(riddle, answer, hint)

    return {
        "current_riddle": riddle,
        "current_answer": answer,
        "current_hint": hint,
        "used_riddles": used + [riddle],
        "status": "asking",
        "messages": [{"role": "assistant", "content": prompts.ASK_RIDDLE_REPLY.format(riddle=riddle)}],
    }


def judge(state: dict) -> dict:
    """判题节点：谜底由代码保管，模型只判断用户答案是否正确。"""
    user_answer = last_user_message(state)
    riddle, answer = state["current_riddle"], state["current_answer"]
    verdict = ask_llm(prompts.JUDGE_PROMPT.format(
        riddle=riddle, answer=answer, user_answer=user_answer), "请判断", temperature=0.0)

    if verdict.strip().startswith("对"):
        reply = prompts.JUDGE_CORRECT_REPLY.format(answer=answer)
        status = "correct"
    else:
        reply = prompts.JUDGE_WRONG_REPLY
        status = "wrong"
    return {"status": status, "messages": [{"role": "assistant", "content": reply}]}


def hint(state: dict) -> dict:
    """
    提示节点：先 interrupt 暂停，等用户选择提示类型，再恢复执行。

    interrupt() 返回的值就是用户恢复时传入的内容（Command(resume=...)）。
    """
    choice = interrupt({"question": "你想要哪种提示？回复 1：字形提示，回复 2：字义提示"})
    kind = "2" if "2" in str(choice) else "1"

    reply = ask_llm_with_tools(
        prompts.HINT_PROMPT.format(riddle=state["current_riddle"], hint_kind=kind),
        "请给我提示", tools=[get_hint])
    return {
        "status": "asking",
        "messages": [{"role": "user", "content": f"提示类型：{kind}"},
                    {"role": "assistant", "content": reply}],
    }


def reveal(state: dict) -> dict:
    """公布答案节点：通过工具获取谜底并解释。"""
    reply = ask_llm_with_tools(
        prompts.REVEAL_PROMPT.format(riddle=state["current_riddle"]),
        "请公布答案", tools=[get_answer])
    return {"status": "revealed", "messages": [{"role": "assistant", "content": reply}]}


# ---------- 条件边 ----------

WANT_HINT = ("提示", "线索")
WANT_NEW = ("换一题", "换题", "再来一题", "再来一个", "下一题", "新题", "出题", "开始", "重新出题")
WANT_ANSWER = ("不知道", "公布答案", "公布", "答案是什么", "告诉我答案")


def route_user_message(state: dict) -> str:
    """根据用户最近一条消息决定进入哪个节点；规则由代码控制，模型无法绕过。"""
    text = last_user_message(state)

    # 还没有题，或者明确要新题：直接出题
    if not state.get("current_riddle") or any(k in text for k in WANT_NEW):
        return "ask_riddle"
    if any(k in text for k in WANT_ANSWER):
        return "reveal"
    if any(k in text for k in WANT_HINT):
        return "hint"
    return "judge"


def route_after_judge(state: dict) -> str:
    """判题之后的走向：答对自动出下一题，答错结束本轮等待用户。"""
    return "ask_riddle" if state["status"] == "correct" else "__end__"
