"""Finite native tool schemas. The model can name a proposal but cannot approve it."""
from dataclasses import dataclass, replace
from time import monotonic

from .commands import Intent
from .permissions import Permissions


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    capability: str
    effect: str
    intent: Intent

    parameter: str = ""
    timeout: float = 10

    def schema(self):
        params = {"type": "object", "properties": {}, "additionalProperties": False}
        if self.parameter:
            params["properties"][self.parameter] = {"type": "string", "minLength": 1, "maxLength": 180}
            params["required"] = [self.parameter]
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                "parameters": params}}


TOOLS = {tool.name: tool for tool in (
    Tool("system_get_status", "Read this computer's system resource report.", "system.read",
         "Read only", Intent("status")),
    Tool("knowledge_search", "Search passages in imported documents.", "knowledge.read",
         "Read only", Intent("knowledge.search"), "query"),
    Tool("memory_search", "Search explicitly saved memories.", "memory.read",
         "Read only", Intent("memory.search"), "query"),
    Tool("launch_calculator", "Open the built-in Windows Calculator.", "applications.launch",
         "Opens Calculator", Intent("launch_builtin", "calculator")),
    Tool("launch_notepad", "Open the built-in Windows Notepad.", "applications.launch",
         "Opens Notepad", Intent("launch_builtin", "notepad")),
    Tool("task_create", "Save one local task, normal priority, without a reminder.", "tasks.write",
         "Creates a task", Intent("task.create"), "title"),
    Tool("task_search", "Find tasks by title or category.", "tasks.read",
         "Read only", Intent("task.search"), "query"),
    Tool("workflow_system_report", "Run the bundled read-only system report.", "system.read",
         "Read only", Intent("workflow.system_report")),
    Tool("media_next", "Send Next Track to the active Windows media session.", "media.control",
         "Changes playback", Intent("media_next")),
)}


def validate(calls) -> Tool:
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        raise ValueError("Expected one tool proposal.")
    fn = calls[0].get("function")
    if not isinstance(fn, dict) or not isinstance(fn.get("name"), str) or type(fn.get("arguments")) is not dict:
        raise ValueError("Invalid tool arguments.")
    if set(fn) - {"name", "arguments", "index"} or set(calls[0]) - {"function", "type", "id"}:
        raise ValueError("Unexpected tool fields.")
    if calls[0].get("type", "function") != "function":
        raise ValueError("Invalid tool call type.")
    if "id" in calls[0] and (not isinstance(calls[0]["id"], str) or len(calls[0]["id"]) > 128):
        raise ValueError("Invalid tool call identifier.")
    if "index" in fn and (type(fn["index"]) is not int or fn["index"] != 0):
        raise ValueError("Unexpected tool call index.")
    if fn["name"] not in TOOLS:
        raise ValueError("Unknown tool.")
    tool = TOOLS[fn["name"]]
    args = fn["arguments"]
    if set(args) != ({tool.parameter} if tool.parameter else set()):
        raise ValueError("Unexpected tool arguments.")
    if tool.parameter:
        detail = args[tool.parameter]
        if type(detail) is not str or not detail.strip() or len(detail) > 180 or not detail.isprintable():
            raise ValueError("Invalid tool argument.")
        return replace(tool, intent=Intent(tool.intent.action, detail.strip()))
    return tool


def execute(tool: Tool, dispatch, *, approved: bool, started: float | None = None):
    Permissions.confirm(approved)
    args = {tool.parameter: tool.intent.detail} if tool.parameter else {}
    canonical = validate([{"function": {"name": tool.name, "arguments": args}}])
    if canonical != tool:
        raise ValueError("Unknown tool.")
    if tool.capability in {"system.read", "media.control", "applications.launch"}:
        Permissions().require((tool.capability,))
    deadline = (monotonic() if started is None else started) + tool.timeout
    if monotonic() >= deadline:
        raise TimeoutError("Approval expired before dispatch. Request the action again.")
    result = dispatch(tool.intent)
    if monotonic() >= deadline:
        return f"Completed after the time budget. Result: {result}"
    return result
