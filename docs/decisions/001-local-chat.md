# Add a separate local inference path

At baseline 8858a68 the command classifier and trusted plugin manager implement real desktop commands. The Automation page runs a bundled system report. Voice wraps a Windows recognition script. Integrations launch applications or URLs. The AI Chat page was a command console. The Python entry point is zivra/__main__.py. The repository has no license file. MIT is proposed pending owner approval.

Keep command dispatch, SQLite schema, the voice module and packaging entry point intact. Introduce a separate provider interface, bounded conversation context and a desktop chat page. Model output has one destination, a plain text widget. The inference path receives no assistant, plugin, shell or filesystem capability. Keep conversations in process memory until a separate persistence consent design is implemented.

Use Qt's asynchronous HTTP client for cancellable local requests. The event loop receives small bounded records. No worker thread has to wait for a stalled model on shutdown. Use an IPv4 loopback literal, disable proxies and redirects, and offer models from local discovery. Trust the local Ollama installation and its model metadata. Do not pull models or enable cloud endpoints from the application.
