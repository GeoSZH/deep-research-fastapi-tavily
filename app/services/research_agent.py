import json
from datetime import datetime
from typing import Any, AsyncIterator

from app.config import Settings
from app.models import ResearchResponse, SourceItem, StreamEvent, TimelineEntry
from app.prompts import SYSTEM_PROMPT
from app.services.llm import build_openai_client
from app.services.tavily import TavilyClient, compact_tavily_payload


TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "tavily_search",
            "description": "全网搜索，适合获取最新信息、对比来源、发现高价值链接。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "topic": {"type": "string", "enum": ["general", "news", "finance"]},
                    "search_depth": {"type": "string", "enum": ["basic", "advanced"]},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 10},
                    "time_range": {
                        "type": "string",
                        "enum": ["day", "week", "month", "year"],
                    },
                    "include_answer": {"type": "boolean"},
                    "include_raw_content": {"type": "boolean"},
                    "include_domains": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "exclude_domains": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tavily_extract",
            "description": "对明确 URL 列表做内容提取，适合已经锁定来源页面时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "urls": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                    },
                    "extract_depth": {"type": "string", "enum": ["basic", "advanced"]},
                    "include_images": {"type": "boolean"},
                },
                "required": ["urls"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tavily_map",
            "description": "先获取站点结构，适合官方文档、产品站、博客站这类问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_depth": {"type": "integer", "minimum": 1, "maximum": 5},
                    "max_breadth": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tavily_crawl",
            "description": "沿网站抓取多个页面，适合在已经知道站点边界后做定向研究。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "instructions": {"type": "string"},
                    "max_depth": {"type": "integer", "minimum": 1, "maximum": 5},
                    "max_breadth": {"type": "integer", "minimum": 1, "maximum": 50},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 30},
                    "select_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "exclude_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tavily_research",
            "description": "复杂开放问题的 Tavily 研究任务，适合需要更大范围探索时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "topic": {"type": "string", "enum": ["general", "news", "finance"]},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 15},
                },
                "required": ["query"],
            },
        },
    },
]


class ResearchAgent:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = build_openai_client(settings)
        self.tavily = TavilyClient(settings)

    async def run(self, question: str) -> ResearchResponse:
        answer = ""
        timeline: list[TimelineEntry] = []
        sources: list[SourceItem] = []

        async for event in self.stream(question):
            if event.event == "timeline":
                timeline.append(TimelineEntry(**event.data["entry"]))
            elif event.event == "sources":
                sources = [SourceItem(**item) for item in event.data["items"]]
            elif event.event == "final_delta":
                answer += event.data["text"]
            elif event.event == "final":
                answer = event.data["answer"]

        return ResearchResponse(
            answer=answer or "没有生成有效答案。",
            timeline=timeline,
            sources=sources,
        )

    async def stream(self, question: str) -> AsyncIterator[StreamEvent]:
        current_date = datetime.now().strftime("%Y-%m-%d")
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": f"{SYSTEM_PROMPT}\n\n当前日期：{current_date}",
            },
            {"role": "user", "content": question},
        ]
        timeline: list[TimelineEntry] = [
            TimelineEntry(
                type="user",
                title="研究问题",
                detail=question,
            )
        ]
        source_map: dict[str, SourceItem] = {}
        yield StreamEvent(
            event="status",
            data={"message": "已接收问题，开始规划研究路径。"},
        )
        yield StreamEvent(
            event="timeline",
            data={"entry": timeline[0].model_dump()},
        )

        for round_index in range(1, self.settings.max_tool_call_rounds + 1):
            yield StreamEvent(
                event="status",
                data={"message": f"第 {round_index} 轮，模型正在决定下一步。"},
            )
            response = self.client.chat.completions.create(
                model=self.settings.openai_model,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.2,
            )
            message = response.choices[0].message

            assistant_message = {
                "role": "assistant",
                "content": message.content or "",
            }
            reasoning_content = getattr(message, "reasoning_content", None)
            if reasoning_content:
                assistant_message["reasoning_content"] = reasoning_content
            if message.tool_calls:
                assistant_message["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": call.type,
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in message.tool_calls
                ]
            messages.append(assistant_message)

            if not message.tool_calls:
                final_entry = TimelineEntry(
                    type="final",
                    title="最终回答",
                    detail="研究完成，正在生成最终答案。",
                )
                timeline.append(final_entry)
                yield StreamEvent(
                    event="timeline",
                    data={"entry": final_entry.model_dump()},
                )
                async for event in self._stream_final_answer(messages, source_map):
                    yield event
                return

            for tool_call in message.tool_calls:
                arguments = json.loads(tool_call.function.arguments or "{}")
                timeline_entry = TimelineEntry(
                    type="tool",
                    title=f"第 {round_index} 轮: {tool_call.function.name}",
                    detail=self._describe_tool_call(tool_call.function.name, arguments),
                )
                timeline.append(timeline_entry)
                yield StreamEvent(
                    event="timeline",
                    data={"entry": timeline_entry.model_dump()},
                )
                yield StreamEvent(
                    event="status",
                    data={"message": timeline_entry.detail},
                )
                result = await self._run_tool(tool_call.function.name, arguments)
                compact = compact_tavily_payload(
                    tool_call.function.name,
                    result,
                    profile=self.settings.tool_context_profile,
                )
                self._collect_sources(tool_call.function.name, compact, source_map)
                latest_entry = timeline[-1].model_dump()
                latest_entry["payload"] = compact
                timeline[-1] = TimelineEntry(**latest_entry)
                yield StreamEvent(
                    event="sources",
                    data={
                        "items": [
                            item.model_dump() for item in source_map.values()
                        ]
                    },
                )
                yield StreamEvent(
                    event="tool_result",
                    data={
                        "tool": tool_call.function.name,
                        "payload": compact,
                    },
                )

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(compact, ensure_ascii=False),
                    }
                )

        messages.append(
            {
                "role": "user",
                "content": (
                    "不要再调用工具。请基于当前已获得的材料直接给出最终中文回答，"
                    "先给结论，再说明关键依据，并在文中尽量附上来源链接。"
                ),
            }
        )
        yield StreamEvent(
            event="status",
            data={"message": "已达到工具轮数上限，正在强制收敛最终回答。"},
        )
        yield StreamEvent(
            event="timeline",
            data={
                "entry": TimelineEntry(
                    type="final",
                    title="最终回答",
                    detail="达到工具轮数上限后收敛回答。",
                ).model_dump()
            },
        )
        async for event in self._stream_final_answer(
            messages,
            source_map,
        ):
            yield event

    async def _stream_final_answer(
        self,
        messages: list[dict[str, Any]],
        source_map: dict[str, SourceItem],
        seed_answer: str | None = None,
    ) -> AsyncIterator[StreamEvent]:
        final_messages = messages + [
            {
                "role": "user",
                "content": (
                    "现在直接输出最终中文 Markdown 回答，不要再调用工具。"
                    "结论先行，结构清晰，尽量附上来源链接。"
                ),
            }
        ]
        yield StreamEvent(
            event="status",
            data={"message": "正在流式生成最终答案。"},
        )
        yield StreamEvent(event="final_start", data={})

        chunks: list[str] = []
        stream = self.client.chat.completions.create(
            model=self.settings.openai_model,
            messages=final_messages,
            temperature=0.2,
            stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta
            text = delta.content or ""
            if not text:
                continue
            chunks.append(text)
            yield StreamEvent(
                event="final_delta",
                data={"text": text},
            )

        answer = "".join(chunks).strip() or (seed_answer or "没有生成有效答案。")
        yield StreamEvent(
            event="final",
            data={"answer": answer},
        )
        yield StreamEvent(
            event="sources",
            data={"items": [item.model_dump() for item in source_map.values()]},
        )
        yield StreamEvent(event="done", data={})

    async def _run_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "tavily_search":
            return await self.tavily.search(**arguments)
        if tool_name == "tavily_extract":
            return await self.tavily.extract(**arguments)
        if tool_name == "tavily_map":
            return await self.tavily.map(**arguments)
        if tool_name == "tavily_crawl":
            return await self.tavily.crawl(**arguments)
        if tool_name == "tavily_research":
            return await self.tavily.research(**arguments)
        raise ValueError(f"Unsupported tool: {tool_name}")

    def _collect_sources(
        self,
        tool_name: str,
        compact: dict[str, Any],
        source_map: dict[str, SourceItem],
    ) -> None:
        for item in compact.get("results", []):
            if isinstance(item, str):
                url = item
                title = item
            else:
                url = item.get("url")
                title = item.get("title") or url
            if not url or url in source_map:
                continue
            source_map[url] = SourceItem(
                title=title,
                url=url,
                tool=tool_name,
            )

    def _describe_tool_call(self, tool_name: str, arguments: dict[str, Any]) -> str:
        if tool_name == "tavily_search":
            return f"搜索：{arguments.get('query', '')}"
        if tool_name == "tavily_extract":
            return f"提取 {len(arguments.get('urls', []))} 个页面"
        if tool_name == "tavily_map":
            return f"站点结构分析：{arguments.get('url', '')}"
        if tool_name == "tavily_crawl":
            return f"站点抓取：{arguments.get('url', '')}"
        if tool_name == "tavily_research":
            return f"深度研究：{arguments.get('query', '')}"
        return tool_name
