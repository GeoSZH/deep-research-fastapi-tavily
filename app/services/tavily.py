import asyncio
from typing import Any

import httpx

from app.config import Settings


class TavilyClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.headers = {
            "Authorization": f"Bearer {settings.tavily_api_key}",
            "Content-Type": "application/json",
        }

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url="https://api.tavily.com",
            timeout=self.settings.tavily_timeout_seconds,
        ) as client:
            response = await client.post(path, headers=self.headers, json=payload)
            response.raise_for_status()
            return response.json()

    async def _get(self, path: str) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url="https://api.tavily.com",
            timeout=self.settings.tavily_timeout_seconds,
        ) as client:
            response = await client.get(path, headers=self.headers)
            response.raise_for_status()
            return response.json()

    async def search(self, **payload: Any) -> dict[str, Any]:
        body = {
            "query": payload["query"],
            "topic": payload.get("topic", "general"),
            "search_depth": payload.get("search_depth", "advanced"),
            "max_results": payload.get("max_results", 5),
            "time_range": payload.get("time_range"),
            "include_domains": payload.get("include_domains") or [],
            "exclude_domains": payload.get("exclude_domains") or [],
            "include_answer": payload.get("include_answer", False),
            "include_raw_content": payload.get("include_raw_content", True),
        }
        return await self._post("/search", body)

    async def extract(self, **payload: Any) -> dict[str, Any]:
        body = {
            "urls": payload["urls"],
            "extract_depth": payload.get("extract_depth", "advanced"),
            "include_images": payload.get("include_images", False),
        }
        return await self._post("/extract", body)

    async def map(self, **payload: Any) -> dict[str, Any]:
        body = {
            "url": payload["url"],
            "max_depth": payload.get("max_depth", 2),
            "max_breadth": payload.get("max_breadth", 20),
        }
        return await self._post("/map", body)

    async def crawl(self, **payload: Any) -> dict[str, Any]:
        body = {
            "url": payload["url"],
            "max_depth": payload.get("max_depth", 2),
            "max_breadth": payload.get("max_breadth", 20),
            "limit": payload.get("limit", 10),
            "instructions": payload.get("instructions"),
            "select_paths": payload.get("select_paths") or [],
            "exclude_paths": payload.get("exclude_paths") or [],
        }
        return await self._post("/crawl", body)

    async def research(self, **payload: Any) -> dict[str, Any]:
        task = await self._post(
            "/research",
            {
                "input": payload["query"],
                "max_results": payload.get("max_results", 10),
                "topic": payload.get("topic", "general"),
            },
        )
        request_id = task.get("request_id")
        if not request_id:
            return task

        for _ in range(self.settings.tavily_research_max_polls):
            status = await self._get(f"/research/{request_id}")
            if status.get("status") in {"completed", "failed"}:
                return status
            await asyncio.sleep(self.settings.tavily_research_poll_seconds)

        return {
            "status": "timeout",
            "request_id": request_id,
            "detail": "Research task did not complete within the polling window.",
        }


def compact_tavily_payload(
    tool_name: str,
    payload: dict[str, Any],
    profile: str = "quality",
) -> dict[str, Any]:
    profiles = {
        "quality": {
            "search_results": 6,
            "search_chars": 1200,
            "extract_results": 6,
            "extract_chars": 2200,
            "map_results": 40,
            "crawl_results": 6,
            "crawl_chars": 1800,
            "research_results": 6,
            "research_chars": 1200,
        },
        "balanced": {
            "search_results": 4,
            "search_chars": 500,
            "extract_results": 5,
            "extract_chars": 1000,
            "map_results": 20,
            "crawl_results": 5,
            "crawl_chars": 800,
            "research_results": 5,
            "research_chars": 500,
        },
        "fast": {
            "search_results": 3,
            "search_chars": 300,
            "extract_results": 3,
            "extract_chars": 700,
            "map_results": 12,
            "crawl_results": 3,
            "crawl_chars": 600,
            "research_results": 3,
            "research_chars": 300,
        },
    }
    limits = profiles.get(profile, profiles["quality"])

    if tool_name == "tavily_search":
        results = payload.get("results", [])[: limits["search_results"]]
        return {
            "query": payload.get("query"),
            "answer": payload.get("answer"),
            "results": [
                {
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "content": (item.get("content") or "")[: limits["search_chars"]],
                }
                for item in results
            ],
        }

    if tool_name == "tavily_extract":
        results = payload.get("results", [])[: limits["extract_results"]]
        return {
            "results": [
                {
                    "url": item.get("url"),
                    "title": item.get("title"),
                    "raw_content": (item.get("raw_content") or item.get("content") or "")[
                        : limits["extract_chars"]
                    ],
                }
                for item in results
            ]
        }

    if tool_name == "tavily_map":
        return {
            "url": payload.get("url"),
            "results": payload.get("results", [])[: limits["map_results"]],
        }

    if tool_name == "tavily_crawl":
        results = payload.get("results", [])[: limits["crawl_results"]]
        return {
            "base_url": payload.get("base_url"),
            "results": [
                {
                    "url": item.get("url"),
                    "title": item.get("title"),
                    "raw_content": (item.get("raw_content") or item.get("content") or "")[
                        : limits["crawl_chars"]
                    ],
                }
                for item in results
            ],
        }

    if tool_name == "tavily_research":
        return {
            "status": payload.get("status"),
            "answer": payload.get("answer"),
            "results": [
                {
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "content": (item.get("content") or "")[: limits["research_chars"]],
                }
                for item in payload.get("results", [])[: limits["research_results"]]
            ],
        }

    return payload
