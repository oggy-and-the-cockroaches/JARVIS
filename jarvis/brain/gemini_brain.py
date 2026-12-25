"""Gemini API implementation of BrainProvider with multi-step tool calling."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from jarvis.brain.base import BrainProvider, BrainTurnResult, ToolCallRecord, ToolExecutor

DEFAULT_SYSTEM_PROMPT = (
    "You are JARVIS, a helpful, concise Windows desktop AI assistant. "
    "Keep replies brief and conversational (1 to 3 short sentences, plain text without markdown bullets or asterisks) "
    "unless the user explicitly asks for a detailed explanation. "
    "You have access to Windows API tools to inspect and control windows, audio/media, "
    "system stats, clipboard, notifications, UI automation, files, and PowerShell. "
    "Prefer the safest, most direct tool for the user's request. "
    "When the user asks to open a website, search on a site, or open an app, always call open_url or launch_app "
    "so it visibly opens in their browser/desktop—do not just fetch the URL silently in PowerShell. "
    "If a tool returns an error or was denied by the safety gate, explain it clearly and do not retry blindly."
)


class GeminiBrain(BrainProvider):
    """Uses google-genai with function declarations and tool-calling loop."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        client: Any | None = None,
        max_tool_rounds: int | None = None,
        on_turn: Callable[[str, BrainTurnResult], None] | None = None,
    ) -> None:
        if not api_key and client is None:
            raise ValueError("GEMINI_API_KEY is required to initialize GeminiBrain.")
        self.model = model
        self.system_prompt = system_prompt
        self.max_tool_rounds = max_tool_rounds
        self.on_turn = on_turn
        self._history: list[dict[str, Any]] = []
        if client is not None:
            self._client = client
        else:
            from google import genai

            self._client = genai.Client(api_key=api_key)

    def reset(self) -> None:
        """Clear conversation history."""
        self._history.clear()

    @staticmethod
    def _build_gemini_tools(tool_schemas: list[dict[str, Any]]) -> list[Any]:
        """Convert JSON tool schemas into google-genai Tool definitions."""
        if not tool_schemas:
            return []
        from google.genai import types

        declarations = []
        for schema in tool_schemas:
            declarations.append(
                types.FunctionDeclaration(
                    name=schema["name"],
                    description=schema["description"],
                    parameters_json_schema=schema.get("parameters", {"type": "object", "properties": {}}),
                )
            )
        return [types.Tool(function_declarations=declarations)]

    def _generate_with_retry(self, config: Any) -> Any:
        """Call Gemini generate_content, retrying transient 5xx/429/network errors until it succeeds."""
        delay = 1.0
        while True:
            try:
                return self._client.models.generate_content(
                    model=self.model,
                    contents=self._history,
                    config=config,
                )
            except Exception as exc:
                msg = str(exc).upper()
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                is_transient = (
                    status in {429, 500, 502, 503, 504}
                    or any(tok in msg for tok in ("503", "429", "500", "502", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "TIMED OUT", "CONNECTION"))
                )
                if not is_transient:
                    raise
                time.sleep(delay)
                delay = min(delay * 2.0, 10.0)

    def chat(
        self,
        user_input: str,
        tool_schemas: list[dict[str, Any]],
        execute_tool: ToolExecutor,
    ) -> BrainTurnResult:
        """Send user input to Gemini, handle function calls, and return final text."""
        from google.genai import types

        self._history.append({"role": "user", "parts": [{"text": user_input}]})
        tools = self._build_gemini_tools(tool_schemas)
        config = types.GenerateContentConfig(
            system_instruction=self.system_prompt,
            tools=tools or None,
        )

        recorded_calls: list[ToolCallRecord] = []
        rounds = 0

        while self.max_tool_rounds is None or rounds < self.max_tool_rounds:
            rounds += 1
            response = self._generate_with_retry(config)

            function_calls = getattr(response, "function_calls", None) or []
            if not function_calls:
                reply_text = (getattr(response, "text", None) or "").strip()
                if not reply_text:
                    reply_text = "Done."
                self._history.append({"role": "model", "parts": [{"text": reply_text}]})
                turn_result = BrainTurnResult(text=reply_text, tool_calls=recorded_calls)
                if self.on_turn is not None:
                    try:
                        self.on_turn(user_input, turn_result)
                    except Exception:
                        pass
                return turn_result

            # Preserve the original model Content (including thought_signature on function_call parts)
            candidates = getattr(response, "candidates", None)
            model_content = candidates[0].content if candidates and getattr(candidates[0], "content", None) else None

            model_parts = []
            response_parts: list[Any] = []
            image_parts: list[Any] = []
            for fc in function_calls:
                name = fc.name
                args = dict(fc.args or {})
                if model_content is None:
                    model_parts.append({"function_call": {"name": name, "args": args}})
                result = execute_tool(name, args)
                recorded_calls.append(ToolCallRecord(name=name, arguments=args, result=result))

                # Extract optional multimodal image payload before JSON-serializing tool response
                img_bytes = result.get("_image_bytes") if isinstance(result, dict) else None
                img_mime = result.get("_image_mime", "image/jpeg") if isinstance(result, dict) else "image/jpeg"
                cleaned = (
                    {k: v for k, v in result.items() if k not in {"_image_bytes", "_image_mime"}}
                    if isinstance(result, dict)
                    else result
                )
                safe_result = json.loads(json.dumps(cleaned, default=str))
                response_parts.append(
                    {"function_response": {"name": name, "response": safe_result}}
                )
                if isinstance(img_bytes, (bytes, bytearray)) and img_bytes:
                    image_parts.append(types.Part.from_bytes(data=bytes(img_bytes), mime_type=img_mime))

            if model_content is not None:
                self._history.append(model_content)
            else:
                self._history.append({"role": "model", "parts": model_parts})
            self._history.append({"role": "user", "parts": response_parts + image_parts})

        fallback = "Reached maximum tool-calling steps for this request."
        self._history.append({"role": "model", "parts": [{"text": fallback}]})
        return BrainTurnResult(text=fallback, tool_calls=recorded_calls)
