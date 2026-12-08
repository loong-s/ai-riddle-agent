# 汉字谜盒 · AI 字谜助手（LangGraph 版）

基于 FastAPI + LangGraph + DeepSeek 的汉字字谜对话应用。用户在网页中猜字谜，AI 负责出题、判对错、给提示，支持多会话管理与会话历史持久化。

与“一段长提示词 + 一次模型调用”的写法不同，本项目把对话流程定义成一张 LangGraph 流程图：出题、判题、提示、公布答案各自是一个节点，下一步去哪由代码中的条件边决定，模型只负责节点内的语言工作。

## 流程图

```
用户消息 ──route_user_message──┬──> ask_riddle（出题 / 换题 / 还没有题）──> END
                               ├──> judge（正常回答）──答对──> ask_riddle
                               │                    └──答错──> END
                               ├──> hint（要提示）──interrupt 询问类型──> 恢复后调用工具 ──> END
                               └──> reveal（放弃）──调用工具取谜底并解释──> END
```

## 功能

- **状态编排**：`RiddleState`（TypedDict）保存对话历史、当前谜面 / 谜底 / 提示、已出过的谜题列表和当前阶段。
- **条件边路由**：`route_user_message` 根据用户消息决定进入出题、判题、提示或公布答案节点；`route_after_judge` 决定答对后自动出下一题、答错则结束本轮。
- **人工介入（interrupt）**：提示节点先 `interrupt()` 暂停，向用户询问提示类型，收到回复后用 `Command(resume=...)` 从中断点继续。
- **工具绑定**：`@tool` 定义 `get_hint`、`get_answer`，通过 `bind_tools` 绑定到模型，模型按需调用，框架完成参数解析与结果回填。
- **会话管理**：新建会话、会话列表（按时间倒序）、查看指定会话、删除会话；会话历史与字谜状态以 JSON 文件持久化在 `sessions/` 目录。
- **统一响应与异常处理**：所有接口返回 `{code, message, data}` 结构，全局异常处理器捕获未处理异常并返回结构化错误。
- **前端页面**：原生 HTML / CSS / JS 实现的聊天界面，由 FastAPI 托管静态资源。

## 技术栈

Python 3.10+ · FastAPI · Pydantic · Uvicorn · LangGraph · LangChain Core · LangChain OpenAI（DeepSeek 兼容接口）

## 快速开始

1. 安装依赖

```bash
pip install -r requirements.txt
```

2. 配置 DeepSeek API Key（通过环境变量注入，不要写进代码）

```bash
# Windows PowerShell
$env:DEEPSEEK_API_KEY="你的APIKey"

# Linux / macOS
export DEEPSEEK_API_KEY=你的APIKey
```

可选环境变量：`DEEPSEEK_MODEL`（默认 `deepseek-chat`）、`DEEPSEEK_BASE_URL`（默认 `https://api.deepseek.com`）。

3. 启动服务（在项目根目录执行）

```bash
python main.py
```

浏览器打开 <http://127.0.0.1:8000> 即可使用，也可访问 <http://127.0.0.1:8000/docs> 查看接口文档。

## 使用方式

| 你输入 | 系统行为 |
| --- | --- |
| 开始 / 出题 / 换一题 / 再来一题 | 出一道新题，自动避开本局已出过的谜面 |
| 直接回复你的答案 | 判题：答对自动出下一题，答错等待继续猜 |
| 提示 | 先询问提示类型（1 字形 / 2 字义），选择后给出提示 |
| 不知道 / 公布答案 | 公布谜底并解释字谜逻辑 |

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 聊天页面 |
| POST | `/api/sessions` | 新建会话，返回 session_id |
| GET | `/api/sessions` | 获取会话列表 |
| GET | `/api/sessions/{session_id}` | 获取指定会话的历史消息与字谜状态 |
| DELETE | `/api/sessions/{session_id}` | 删除指定会话 |
| POST | `/api/chat` | 发送消息并获取 AI 回复（body: session_id, message） |

## 目录结构

```
main.py            # 接口层：会话读写、调用流程图、处理 interrupt 与恢复
graph.py           # 流程图：注册节点、连接条件边、配置检查点
nodes.py           # 节点函数（出题 / 判题 / 提示 / 公布答案）与路由函数
state.py           # 状态定义 RiddleState（TypedDict）及 messages 合并规则
tools.py           # @tool 工具：get_hint、get_answer，以及本局题库 RiddleBank
prompts.py         # 各节点的提示词
llm.py             # 模型工厂：创建 DeepSeek 对话模型
static/            # 前端页面（index.html / style.css / app.js）
sessions/          # 会话历史（JSON 文件，运行时自动创建，已忽略提交）
```

## 阅读建议

1. 先看 `graph.py`，了解节点如何连接、条件边如何选择路径。
2. 再看 `state.py`，了解每个节点读写哪些字段。
3. 最后逐个阅读 `nodes.py` 中的节点函数，每个函数只做一件事。
