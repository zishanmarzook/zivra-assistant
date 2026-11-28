from zivra.core.commands import classify
from zivra.core.workflows import SYSTEM_REPORT, run_workflow
from zivra.plugins.manager import PluginManager

HELP = ("Local commands: open Spotify / Instagram / Phone Link / GhostLink / Chrome / browser / Files / Downloads / Settings / ChatGPT / Notepad / Calculator / Task Manager / Roblox Studio; "
        "system status; pause music; next song; previous song; volume up/down; mute. "
        "Configure executable aliases in Applications. Use AI Chat for local model conversations.")


class Assistant:
    def __init__(self, settings):
        self.settings = settings
        self.plugins = PluginManager(settings)

    def respond(self, command):
        try:
            intent = classify(command, self.settings.get("application_aliases"))
            if intent.action == "help":
                response = HELP
            elif intent.action == "blocked":
                response = "Command blocked. Shell commands, destructive actions and private-account access are not enabled."
            elif intent.action == "unknown":
                response = "Unrecognized local command. Type 'help'. This rule-based engine is not conversational AI."
            elif intent.action == "messages_info":
                response = "Instagram message reading is not connected. Official messaging access requires an eligible account and Meta authorization. ZIVRA does not scrape private inboxes."
            elif intent.action == "organize_info":
                response = "File organization is planned. No files were changed; a future workflow will require preview and confirmation."
            else:
                response = self.plugins.execute(intent)
        except Exception as error:
            response = f"Could not complete action: {error}"
        self.settings.record(command, response)
        return response

    def dispatch_reviewed(self, intent):
        from threading import Event
        from zivra.tools.local import Context, REGISTRY, run_tool
        from zivra.productivity.tasks import Tasks
        if intent.action in ("knowledge.search", "memory.search"):
            ctx = Context(self.settings.directory, self.plugins.execute)
            return run_tool(intent.action, {"query": intent.detail}, ctx,
                            frozenset({REGISTRY[intent.action].capability}), Event())
        if intent.action == "task.create":
            identifier = Tasks(self.settings.directory).add(intent.detail)
            return f"Created task #{identifier}."
        if intent.action == "task.search":
            rows = Tasks(self.settings.directory).rows(intent.detail)
            return "\n".join(f"#{r[0]} {r[2]}" for r in rows[:20]) or "No matching tasks."
        if intent.action == "workflow.system_report":
            return run_workflow(SYSTEM_REPORT, self.plugins.execute, raise_on_failure=True)
        return self.plugins.execute(intent)

    def system_workflow(self):
        return run_workflow(SYSTEM_REPORT, self.plugins.execute)

    def shutdown(self):
        self.plugins.shutdown()
