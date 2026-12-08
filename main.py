"""
汉字谜盒 · AI 字谜助手（LangGraph 版）

接口层只做三件事：
  1. 读取 / 保存会话（JSON 文件）；
  2. 把用户消息交给 graph 处理，拿到回复；
  3. 处理 interrupt：图在中断点暂停时，把问题返回给用户，下一条消息用于恢复执行。
"""
import json
import logging
import os
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from pydantic import BaseModel

import graph as riddle_graph

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s"
)

app = FastAPI(title="汉字谜盒")

app.mount("/static", StaticFiles(directory="static"), name="static")

if not os.path.exists("sessions"):
    os.mkdir("sessions")

# 会话 JSON 中需要持久化的字谜状态字段
RIDDLE_FIELDS = ("current_riddle", "current_answer", "current_hint", "used_riddles", "status")


# ---------- 会话文件读写 ----------

def generate_session_id() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def get_session_file_name(session_id: str) -> str:
    return f"sessions/{session_id}.json"


def load_session(session_id: str) -> dict:
    """读取会话；兼容旧版只有 message 字段的会话文件。"""
    with open(get_session_file_name(session_id), "r", encoding="utf-8") as f:
        session_data = json.load(f)
    for field in RIDDLE_FIELDS:
        session_data.setdefault(field, [] if field == "used_riddles" else "")
    session_data.setdefault("pending_interrupt", False)
    return session_data


def save_session(session_id: str, session_data: dict) -> None:
    with open(get_session_file_name(session_id), "w", encoding="utf-8") as f:
        json.dump(session_data, f, ensure_ascii=False, indent=2)


# ---------- 数据模型 ----------

class ApiResponse(BaseModel):
    code: int
    message: str
    data: Any


class ChatRequest(BaseModel):
    session_id: str
    message: str


# ---------- 页面 ----------

@app.get("/")
def root():
    return FileResponse("static/index.html")


# ---------- 对话（LangGraph） ----------

def run_graph(session_data: dict, session_id: str, message: str) -> str:
    """
    执行一次流程图，返回要展示给用户的文本。

    - 正常流程：把用户消息作为输入启动图，图运行到 END 返回回复；
    - 中断流程：hint 节点调用 interrupt() 暂停，本次返回 interrupt 中的问题；
    - 恢复流程：会话标记了 pending_interrupt，用 Command(resume=消息) 从中断点继续。
    """
    cfg = riddle_graph.config_for(session_id)
    snapshot = riddle_graph.graph.get_state(cfg)
    has_checkpoint = bool(snapshot.values)

    if session_data.get("pending_interrupt"):
        if has_checkpoint:
            # 从 hint 节点的 interrupt() 处恢复，用户这条消息就是 interrupt() 的返回值
            result = riddle_graph.graph.invoke(Command(resume=message), cfg)
            session_data["pending_interrupt"] = False
        else:
            # 服务重启后内存中的检查点丢失，放弃中断，按普通消息处理
            session_data["pending_interrupt"] = False
            return run_graph(session_data, session_id, message)
    else:
        # 输入：本轮新增的用户消息 + 从会话文件恢复的字谜状态
        state_input = {field: session_data[field] for field in RIDDLE_FIELDS}
        if has_checkpoint:
            state_input["messages"] = [{"role": "user", "content": message}]
        else:
            state_input["messages"] = session_data["message"] + [{"role": "user", "content": message}]
        result = riddle_graph.graph.invoke(state_input, cfg)

    messages = result.get("messages", [])

    if "__interrupt__" in result:
        # 图已暂停，把问题返回给用户；下一条消息会作为 resume 的值
        question = result["__interrupt__"][0].value.get("question", "请继续")
        session_data["pending_interrupt"] = True
        session_data["message"] = messages + [{"role": "assistant", "content": question}]
        return question

    session_data["message"] = messages
    for field in RIDDLE_FIELDS:
        session_data[field] = result.get(field, session_data[field])
    return messages[-1]["content"] if messages else ""


@app.post("/api/sessions")
def create_session() -> ApiResponse:
    logging.info("创建会话")
    session_id = generate_session_id()
    session_data = {"current_session": session_id, "message": [],
                    "pending_interrupt": False,
                    **{field: ([] if field == "used_riddles" else "") for field in RIDDLE_FIELDS}}
    save_session(session_id, session_data)
    return ApiResponse(code=200, message="创建会话成功", data=session_id)


@app.post("/api/chat")
def chat(request: ChatRequest) -> ApiResponse:
    logging.info(f"与AI交互：{request.session_id} : {request.message}")
    session_data = load_session(request.session_id)
    ai_response = run_graph(session_data, request.session_id, request.message)
    save_session(request.session_id, session_data)
    logging.info(f"<-------AI回复：{ai_response}")
    return ApiResponse(code=200, message="请求成功", data=ai_response)


@app.get("/api/sessions")
def get_sessions() -> ApiResponse:
    session_files = os.listdir("sessions")
    session_ids = [file.split(".")[0] for file in session_files if file.endswith(".json")]
    session_ids.sort(reverse=True)
    return ApiResponse(code=200, message="获取会话列表成功", data=session_ids)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> ApiResponse:
    with open(get_session_file_name(session_id), "r", encoding="utf-8") as f:
        session_data = json.load(f)
    return ApiResponse(code=200, message="获取会话信息成功", data=session_data)


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str) -> ApiResponse:
    session_file = get_session_file_name(session_id)
    if os.path.exists(session_file):
        os.remove(session_file)
    return ApiResponse(code=200, message="删除会话成功", data=None)


@app.exception_handler(Exception)
def handle_exception(request: Request, exc: Exception):
    logging.error(f"处理异常，请求路径: {request.url}, 捕获到异常: {exc}")
    return JSONResponse(content={"code": 500, "message": "服务器内部错误，请联系管理员~", "data": None})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
