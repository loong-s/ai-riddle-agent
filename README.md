# 汉字谜盒 · AI 字谜助手

基于 FastAPI + DeepSeek 的汉字字谜对话应用。用户在网页中猜字谜，AI 负责出题、判对错、给提示，支持多会话管理与会话历史持久化。

## 功能

- **会话管理**：新建会话、会话列表（按时间倒序）、查看指定会话、删除会话；会话历史以 JSON 文件持久化在 `sessions/` 目录。
- **字谜对话**：系统提示词约束 AI 只做字谜互动，包含出题、判题、提示、公布答案、换题等规则，并给出常见字谜类型示例。
- **多轮上下文**：按「系统提示词 + 历史消息 + 当前用户消息」组装 `messages` 调用模型，并把本轮问答追加回会话。
- **统一响应与异常处理**：所有接口返回 `{code, message, data}` 结构，全局异常处理器捕获未处理异常并返回结构化错误。
- **前端页面**：原生 HTML / CSS / JS 实现的聊天界面，由 FastAPI 托管静态资源。

## 技术栈

Python 3 · FastAPI · Pydantic · Uvicorn · OpenAI SDK（DeepSeek 兼容接口）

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

3. 启动服务（在项目根目录执行）

```bash
python main.py
```

浏览器打开 <http://127.0.0.1:8000> 即可使用，也可访问 <http://127.0.0.1:8000/docs> 查看接口文档。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 聊天页面 |
| POST | `/api/sessions` | 新建会话，返回 session_id |
| GET | `/api/sessions` | 获取会话列表 |
| GET | `/api/sessions/{session_id}` | 获取指定会话的历史消息 |
| DELETE | `/api/sessions/{session_id}` | 删除指定会话 |
| POST | `/api/chat` | 发送消息并获取 AI 回复（body: session_id, message） |

## 目录结构

```
main.py            # FastAPI 应用：接口、会话持久化、模型调用、异常处理
static/index.html  # 页面结构
static/style.css   # 页面样式
static/app.js      # 前端交互逻辑
sessions/          # 会话历史（JSON 文件，运行时自动创建，已忽略提交）
```
