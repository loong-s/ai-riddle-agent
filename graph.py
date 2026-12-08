"""
用 LangGraph 把节点和条件边连成一张流程图。

StateGraph(RiddleState)   以 RiddleState 作为图的状态
add_node                 注册节点函数
add_conditional_edges    条件边：由路由函数的返回值决定下一个节点
MemorySaver + thread_id  保存每局游戏的执行进度，interrupt 暂停后才能从中断点恢复
"""
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

import nodes
from state import RiddleState

builder = StateGraph(RiddleState)

# 注册四个节点
builder.add_node("ask_riddle", nodes.ask_riddle)
builder.add_node("judge", nodes.judge)
builder.add_node("hint", nodes.hint)
builder.add_node("reveal", nodes.reveal)

# 入口：根据用户消息路由到对应节点
builder.add_conditional_edges(START, nodes.route_user_message,
                              ["ask_riddle", "judge", "hint", "reveal"])

# 出题 / 提示 / 公布答案之后，本轮结束，等待用户下一条消息
builder.add_edge("ask_riddle", END)
builder.add_edge("hint", END)
builder.add_edge("reveal", END)

# 判题之后：答对自动出下一题，答错结束本轮
builder.add_conditional_edges("judge", nodes.route_after_judge, ["ask_riddle", END])

# checkpointer：按 thread_id（这里用 session_id）保存每局游戏的进度
checkpointer = MemorySaver()
graph = builder.compile(checkpointer=checkpointer)


def config_for(session_id: str) -> dict:
    """每个会话一个 thread_id，彼此互不干扰。"""
    return {"configurable": {"thread_id": session_id}}
