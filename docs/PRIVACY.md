# Privacy and local data

Chat sessions, model choices and generation settings live in process memory. Exiting ZIVRA drops them. Closing to tray keeps the process alive. Copy answer places the answer on the OS clipboard, which can have its own history or sync settings.

Model discovery and generation contact 127.0.0.1:11434 explicitly. The client bypasses proxies, declines redirects and filters remote-backed catalog entries. Your Ollama installation and its configuration must be trusted. Only select local models. Imported excerpts accompany questions in document chats. ZIVRA writes no prompt logs. The local provider, OS, crash dumps and backups have separate retention policies.

**Stored data.** Settings and optional command history use settings.sqlite3. Importing a document deliberately saves a searchable text copy with its basename and content hash to knowledge.sqlite3 in the same data directory. Windows uses %LOCALAPPDATA%\ZIVRA. Linux uses $XDG_DATA_HOME/zivra or ~/.local/share/zivra. ZIVRA_DATA_DIR overrides the location. No account tokens are needed. Knowledge data is unencrypted.

**Deletion and backup.** Remove deletes the indexed document and its passages. Previously retrieved excerpts in a chat last until that session is deleted or ZIVRA exits. Settings history controls apply to commands only. For a backup, quit from the tray and copy the data directory. Restore it while ZIVRA is closed using a compatible version. To erase the entire knowledge library, quit and delete knowledge.sqlite3 and its SQLite sidecars if present. SQLite logical deletion does not guarantee forensic erasure.

**Execution.** Commands explicitly entered or recognized in command mode use existing trusted routes. Native tool proposals in ordinary AI chat require both per-send enablement and separate confirmation. Document chats disable tools. Browser and application shortcuts may open programs with their own network access. Voice starts only on explicit activation.
