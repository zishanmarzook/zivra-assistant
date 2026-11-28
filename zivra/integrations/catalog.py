"""Trusted desktop bindings. Account data access must use a separate authorized adapter."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Integration:
    name: str
    capability: str
    requirements: str
    authentication: str
    operation: str
    command: str = ""
    page: str = ""
    version: str = "1"


INTEGRATIONS = (
    Integration("Local knowledge", "knowledge.read", "Explicitly imported documents", "Local OS user",
                "Open Knowledge", page="Knowledge"),
    Integration("Local tasks", "tasks.read", "Local task storage", "Local OS user",
                "Open Tasks", page="Tasks"),
    Integration("Spotify", "applications.launch", "Windows shortcut or browser fallback", "No account connection",
                "Launch Spotify", command="open spotify"),
    Integration("Phone Link", "applications.launch", "Windows Phone Link; pair devices in that app", "No account connection",
                "Launch Phone Link", command="open phone link"),
    Integration("Instagram", "applications.launch", "Browser shortcut", "No account connection",
                "Launch Instagram", command="open instagram"),
    Integration("GhostLink", "applications.launch", "Configure a trusted executable alias in Applications",
                "No account connection", "Launch GhostLink", command="open ghostlink"),
)


def availability(integration, *, windows, launcher):
    if integration.page:
        return "Local workspace available"
    if not windows:
        return "Launch unavailable on this platform"
    if not launcher:
        return "Applications plugin disabled"
    return "Launch handler available · external account unconnected"
