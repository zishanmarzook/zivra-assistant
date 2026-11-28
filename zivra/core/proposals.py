"""Finite native tool schemas. The model can name a proposal but cannot approve it."""
from dataclasses import dataclass

from .commands import Intent
from .permissions import Permissions


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    capability: str
    effect: str
    intent: Intent

    def schema(self):
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}}


TOOLS = {tool.name: tool for tool in (
    Tool("system_get_status", "Read this computer's system resource report.", "system.read",
         "Read only", Intent("status")),
    Tool("media_next", "Send Next Track to the active Windows media session.", "media.control",
         "Changes playback", Intent("media_next")),
)}


def validate(calls) -> Tool:
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        raise ValueError("Expected one tool proposal.")
    fn = calls[0].get("function")
    if not isinstance(fn, dict) or not isinstance(fn.get("name"), str) or fn.get("arguments") != {}:
        raise ValueError("Invalid tool arguments.")
    if set(fn) - {"name", "arguments", "index"} or set(calls[0]) - {"function", "type", "id"}:
        raise ValueError("Unexpected tool fields.")
    if fn["name"] not in TOOLS:
        raise ValueError("Unknown tool.")
    return TOOLS[fn["name"]]


def execute(tool: Tool, dispatch, *, approved: bool):
    Permissions.confirm(approved)
    if TOOLS.get(tool.name) != tool:
        raise ValueError("Unknown tool.")
    Permissions().require((tool.capability,))
    return dispatch(tool.intent)
