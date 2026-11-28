# Extending ZIVRA

Choose an existing entry point based on who supplies the arguments and who authorizes the operation. A trusted command, a model proposal and an objective evidence read have different callers. Adding one does not expose a handler to the other two.

## Add a read-only tool

1. Implement a handler accepting `(context, query, check)`. Read application-owned stores from `context.directory`. Take file access only from the selection supplied by the desktop. Bound bytes, entries and output, and call `check()` between units of work.
2. Register a `LocalTool` with a unique name, capability, argument policy and timeout. For example, `tasks.open` returns matching open tasks. The current schema accepts either an empty object or exactly one string field named `query`. A tool with different arguments needs an explicit validator.
3. Pass the tool through `run_tool` with the caller's actual grants and cancellation event. Keep granting decisions in the trusted caller. If a routine may use it, add an explicit validated action in the routine vocabulary and a readable preview.
4. Exercise successful execution, missing capability, unexpected fields, bounded output, timeout and cancellation. For project reads include ignored files, links, nested repositories and malformed text. [Registry and dispatch](../zivra/tools/local.py) · [Project inspector](../zivra/tools/project.py) · [Routine actions](../zivra/productivity/routines.py) · [Permission tests](../tests/test_scoped_tools.py)

## Add a model-proposable action

Implement a narrow typed handler first. Map the proposed name to a fixed intent, capability, argument schema and visible effect. Use a bounded string argument only when the handler validates its meaning. The native-call validator accepts one call. The trusted chat page owns approval, the deadline and consuming the pending proposal. Return the actual execution result even when it reports a platform error. Document-grounded requests and objective synthesis disable native tools. For a state change, test rejection, changed parameters, repeat clicks, permission revocation and the effect on the target store. [Proposal schemas](../zivra/core/proposals.py) · [Reviewed dispatch](../zivra/core/assistant.py) · [Chat approval UI](../zivra/ui/ai_chat.py) · [HTTP and desktop tests](../tests/test_ai.py)

## Add an agent or objective source

The Agents workspace pairs one evidence collection step with optional inference. Define an `Agent` in `AGENTS`, map its tool and grant, and give it a concise reporting instruction. Update `Task.collect` if the tool needs a query. Provide a selection UI for any new data source. The model receives evidence as untrusted input. [Agents and budgets](../zivra/agents/runtime.py) · [Agent workspace](../zivra/ui/agents.py)

For multi-step work, extend the `Source` enumeration and `ROUTES` in the coordinator. A route associates a source with a role, a registry tool and suggestion terms. The UI renders user-selectable grants. If a source accesses personal data, implement consent, temporary-mode exclusion and revocation before using it in a plan or a nested workflow. Preserve the fixed plan length and one-model-call budget. Test starting, refusing, cancelling and completing it through the desktop. [Planner and objective state](../zivra/ai/orchestration.py) · [Command Centre](../zivra/ui/centre.py) · [Coordinator tests](../tests/test_orchestration.py)

## Add an inference provider

Implement `ChatProvider.discover`, `generate` and `cancel`. Discovery emits models. A stream emits text through `delta`, an optional validated native proposal through `proposal`, and exactly one terminal `finished` with an error message or an empty success string. Split network frames may contain part of a record. Bound response size, buffer through record boundaries and treat premature EOF as a failure. Protect concurrent generation and release resources on every terminal path.

Some pages instantiate Ollama directly or use its native discovery metadata, metrics and vision capability checks. A second backend needs a provider selector/factory and explicit capability adapters at those call sites. Embeddings have their own contract, model identity and index namespace. Preserve the default loopback behavior. A remote service would need consent for each data source, destination visibility and safe credential storage. Use a fake HTTP server for reproducible tests and run the live probe separately. [Contract](../zivra/ai/provider.py) · [Ollama transport](../zivra/ai/ollama.py) · [Embedding adapter](../zivra/memory/embeddings.py) · [Live acceptance](../zivra/ai/acceptance.py)

## Add an integration or trusted bundled plugin

An integration declares its version, requirements, authentication, capability, operation and a destination page or trusted command. Add a catalog entry, derive availability from actual runtime state, wire the operation and test its unavailable path. The current Spotify and Phone Link entries launch external applications. Account-based operations need an independently authorized service adapter. [Catalog](../zivra/integrations/catalog.py) · [Integration tests](../tests/test_integrations.py)

For a versioned bundled plugin, follow Runtime information. Its factory returns a manifest and a handler validating a fixed intent. Use `initialize`, `health` and `shutdown` for owned resources. Register the factory in the manager, declare capabilities in permissions, add the trusted command phrase to the classifier and update settings validation where the identifier is persisted. Enable **Runtime information** in the plugin controls and submit `runtime info` in Commands to exercise the example. Registration of tools and agents is explicit in their Python registries. Third-party Python modules have no isolated runtime or automatic discovery. [Example](../zivra/plugins/runtime_info.py) · [Manifest](../zivra/plugins/base.py) · [Manager](../zivra/plugins/manager.py) · [Permissions](../zivra/core/permissions.py) · [Classifier](../zivra/core/commands.py) · [Settings](../zivra/config.py)

## Verify a change

Run `python -m pytest -q`, `python scripts/evaluate.py` and `python -m zivra --smoke-test` in the project environment. On headless Linux set `QT_QPA_PLATFORM=offscreen`. Add a regression test for a changed boundary. For packaging changes verify the Windows artifact from CI. For model behavior record the actual installed model tags and the result of the live probe. [Phase 3 acceptance checklist](PHASE-3.md#device-acceptance-still-required)

For changes that add durable state, define migration, opt-in retention, an export decision and recovery tests alongside the domain store. For new companion reads, document the schema, write a narrow authenticated handler, render untrusted values with text nodes and test revoked, expired and cross-origin requests. The desktop executor remains outside this service. [Recovery and release guide](PHASE-4.md) · [Companion API](MOBILE-COMPANION.md)
