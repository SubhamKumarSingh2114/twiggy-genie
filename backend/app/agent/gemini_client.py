from typing import Any
from google import genai
from google.genai import types

from app.agent.prompts import SYSTEM_PROMPT
from app.core.config import settings


def mcp_tools_to_gemini_declarations(mcp_tools: list[Any]) -> list[types.Tool]:
    declarations = []
    for t in mcp_tools:
        schema = t.inputSchema if hasattr(t, "inputSchema") else t.get("inputSchema", {})
        # Clean JSON schema fields not supported by Gemini FunctionDeclaration
        cleaned_schema = {
            k: v for k, v in schema.items() if k in ("type", "properties", "required")
        }
        declarations.append(
            types.FunctionDeclaration(
                name=t.name if hasattr(t, "name") else t["name"],
                description=(t.description if hasattr(t, "description") else t.get("description", "")) or "",
                parameters=cleaned_schema if cleaned_schema.get("properties") else None,
            )
        )
    return [types.Tool(function_declarations=declarations)]


class GeminiClient:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL
        self._client = genai.Client(api_key=self.api_key) if self.api_key else None

    async def generate_turn(
        self,
        contents: list[types.Content],
        tools: list[types.Tool],
    ) -> types.GenerateContentResponse:
        if self._client is None:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        return await self._client.aio.models.generate_content(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=tools,
                temperature=0.2,
            ),
        )
