# Deep Research FastAPI + Tavily

一个面向中文场景的 Deep Research 服务，技术栈是：

- `FastAPI` 提供 API 和页面
- `OpenAI-compatible Chat API` 负责工具调用与最终回答
- `Tavily` 提供 `search / extract / crawl / map / research`
- 原生 HTML + CSS + JS 单页前端，避免再引入一套前端构建链

一个更准确的描述是：这是一个“中文优先”的 research agent 应用，而不是简单的搜索摘要器。它会用 OpenAI-compatible tool calling 自主决定何时使用 Tavily 的不同能力，并在前端实时展示研究过程与最终答案。

## Features

- 中文优先的 Deep Research 工作流
- Tavily 多工具调用：`search / extract / map / crawl / research`
- OpenAI-compatible 模型接入，已兼容 DeepSeek tool calling
- FastAPI 后端 + 轻量单页前端
- 实时流式展示工具调用过程、来源和最终答案
- Markdown 渲染，支持标题、表格、引用块、代码块

## 核心思路

这个项目不把 Tavily 固定成“search 后直接摘要”的单一流程，而是把 Tavily 的多个能力暴露成工具，让模型根据问题自己决定：

- 什么时候先 `search`
- 什么时候对特定 URL 做 `extract`
- 什么时候先 `map` 站点结构再 `crawl`
- 什么时候直接用 `research`

这样更适合复杂中文研究问题，尤其是：

- 技术方案设计
- 产品/竞品/行业研究
- 多来源冲突信息核查
- 官方文档或站点级信息抽取

## 启动

先创建 `.env`：

```env
OPENAI_API_KEY=your_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4.1

TAVILY_API_KEY=your_tavily_key

APP_NAME=Deep Research
APP_ENV=development
MAX_TOOL_CALL_ROUNDS=8
TOOL_CONTEXT_PROFILE=quality
TAVILY_TIMEOUT_SECONDS=120
TAVILY_RESEARCH_POLL_SECONDS=2
TAVILY_RESEARCH_MAX_POLLS=30
```

用 `uv` 安装并运行：

```bash
uv sync
uv run deep-research
```

默认地址是 `http://127.0.0.1:8000`。

`TOOL_CONTEXT_PROFILE` 用来控制每轮回传给模型的网页内容多少：

- `quality`：效果优先，默认值
- `balanced`：平衡速度和效果
- `fast`：速度优先

## API

- `GET /`：前端页面
- `GET /health`：健康检查
- `POST /api/research`：提交研究问题
- `POST /api/research/stream`：流式返回研究过程与最终答案

请求体示例：

```json
{
  "question": "帮我设计一个面向中文用户的 deep research 服务，要求模型自行决定 Tavily 工具调用策略"
}
```

## 目录

```text
app/
  main.py
  config.py
  models.py
  prompts.py
  services/
    llm.py
    tavily.py
    research_agent.py
  static/
    app.js
    styles.css
  templates/
    index.html
```

## License

[MIT](./LICENSE)
