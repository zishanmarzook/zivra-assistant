# Architecture

For the current memory, embedding, agent, workflow and observability architecture, see [the engineering guide](ENGINEERING-GUIDE.md#phase-2-implementation).

`python -m zivra` loads Settings, the per-user instance guard, then the Qt window.
The UI owns a bounded QThreadPool and a 2-second metrics timer. Worker results
return through Qt signals; widgets are only updated on the main thread. Shutdown
stops sampling, waits for owned jobs, then shuts down features and releases IPC.
Microphone work starts only on Listen once and has a subprocess timeout.

- `config.py`: per-user storage, validated settings and schema version migrations.
- `core/commands.py`: intent classification refactored from V2, without side effects.
- `core/assistant.py`: routing, feature dispatch, truthful fallback and optional history.
- `core/permissions.py`: builtin capabilities and explicit consent boundary.
- `core/workflows.py`: manual typed steps, permissions and stop-on-failure results.
- `plugins/base.py`: feature manifest and initialize/execute/health/shutdown interface.
- `plugins/manager.py`: explicit builtin factory registry, lifecycle, capability checks,
  enable/disable persistence, load failure isolation and serialized dispatch.
- `system/`: platform adapters and read-only sampling, independently testable.
- `ui/`: presentation, job transport, single-instance restoration, no command IPC.
- `voice.py` and `resources/recognize_once.ps1`: optional retained V2 speech experiment.

Add a trusted builtin by declaring its manifest, factory and permissions, then
adding explicit intent routes and tests. Update settings validation/migration if
the plugin has persistent preferences. No filesystem plugin discovery or execution
of downloaded modules. Future untrusted extensions need a separate process and
narrow message interface; the current Python allowlist is not a sandbox.

## Platform branch

```mermaid
flowchart LR
    Commands --> Classifier --> Plugins --> OS
    Knowledge --> Worker --> SQLite
    SQLite --> Passages --> Context
    Chat --> Context --> Ollama
    Ollama -->|stream| Transcript
    Ollama -->|optional native proposal| Validator
    Validator --> Review -->|user approves| Plugins
```

The local inference client shares the Qt event loop using nonblocking network I/O. Each selected-document request includes bounded excerpts as untrusted user data. Tool proposals are disabled in document-grounded chats. In other chats a user can enable proposals for one send. After validation a separate approval is required to execute a bundled intent. See [the source walkthrough](ENGINEERING-GUIDE.md) and [the original decision](decisions/001-local-chat.md).

## Coordinated objectives and local automation

```mermaid
flowchart TD
    User -->|objective and source choices| Preview
    Preview -->|Run| Coordinator
    Coordinator -->|typed read and grant| Registry
    Registry --> Project[Selected project]
    Registry --> Stores[Knowledge, memory and tasks]
    Registry --> Metrics[System adapter]
    Registry --> Evidence
    Evidence -->|bounded labeled excerpts| LocalOllama[Optional local synthesis]
    LocalOllama --> Report
    Evidence --> Report
    Coordinator -->|typed effect or exact workflow| Review[Desktop approval]
    Review --> Executor[Trusted dispatcher or workflow runner]
    Executor --> Evidence
    Schedule[Reviewed local schedule] --> Claim[SQLite occurrence claim]
    Claim --> Runner[Read-only workflow runner]
    Runner --> Registry
```

The coordinator freezes an objective and its grants at preview. It spends steps sequentially and retains partial evidence after a failure. Text from a repository, document or model cannot add a step or grant. Report workflows share the scoped tool registry. Scheduled occurrences persist in the routines store, while multi-step objective events live only in the desktop session. [Planner and lifecycle](../zivra/ai/orchestration.py) · [Scoped tools](../zivra/tools/local.py) · [Workflow storage and execution](../zivra/productivity/routines.py)

## Release candidate boundaries

After the exclusive instance lock is acquired, startup reconciles durable workflow claims and saved objectives. Command Centre persists a bounded, explicitly requested read-only snapshot between steps. Resume uses a new objective with current source selection and budget. The backup reader validates logical records against the domain stores in a staged directory before publishing a separate profile.

The optional companion serves a static shell and versioned local reads from a bounded standard-library HTTP server. Qt owns enablement, pairing display and revocation. Credentials stay in process memory. The API has no reference to the command executor or the inference transport. [Recovery and backup](PHASE-4.md) · [API boundary](MOBILE-COMPANION.md)
