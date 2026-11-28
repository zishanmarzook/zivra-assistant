# Engineering guide

## Follow a request

Start at [the entry point](../zivra/__main__.py). It acquires the single-instance guard, creates the Qt application and opens [MainWindow](../zivra/ui/main_window.py). The page you choose determines the authority of the request.

**Commands.** A typed command or recognized voice input goes through [Assistant](../zivra/core/assistant.py) and the [classifier](../zivra/core/commands.py). The result is an Intent. The [plugin manager](../zivra/plugins/manager.py) checks a bundled plugin's capabilities and dispatches it. The voice page waits for the user to submit the reviewed transcription.

**AI Chat.** [ChatPage](../zivra/ui/ai_chat.py) selects a session, assembles messages and starts the selected model. The [provider contract](../zivra/ai/provider.py) describes discovery, streaming, completion and cancellation. [Ollama](../zivra/ai/ollama.py) discovers models with GET /api/tags and sends an ordered list of role/content messages to POST /api/chat. Model weights and inference belong to Ollama. A new provider should implement the same lifecycle. Remote providers need a separate consent and secret-storage design.

## Streaming and bounded memory

A TCP read may contain half a JSON record or several. The Ollama adapter buffers through newline boundaries, decodes completed records and emits visible answer fragments. The terminal record completes the turn and may contain token counts. The chat widget inserts fragments as plain text. A real elapsed-time clock measures latency. Stop aborts the active reply. A timeout, malformed stream or early EOF preserves the last completed transcript and leaves the user's question available.

[Context assembly](../zivra/ai/conversation.py) reserves room for the prompt and question first, then fits whole recent exchanges in reverse order. The budget uses UTF-8 byte counts plus per-message overhead as a conservative heuristic. Actual tokenization and chat templates vary by model. The server receives a 4096-token context request. Older turns can disappear from model context before they disappear from the visible session. The app holds up to 12 sessions with bounded transcripts. Generation has one slot and one explicit attempt. Users can retry after an error.

## Retrieval and sources

[Knowledge](../zivra/memory/knowledge.py) reads a selected UTF-8 file, hashes its bytes, and stores overlapping 480-character chunks with passage numbers. SQLite FTS5 builds an inverted index. BM25 ranks matches to the question's terms within the selected document. The top two passages appear in the [knowledge page](../zivra/ui/knowledge.py). Ask starts a new chat with these passages and an instruction to cite evidence. Follow-ups reuse this evidence. Search again from Knowledge to retrieve different passages. The visible source excerpts let a reader check a model's citations. Answers can still be wrong.

The Phase 2 implementation also supports vector retrieval. An embedding model maps each chunk and query to numerical vectors. Ranking them by cosine similarity can find related concepts with different wording. The current index stores the model identity and passage number with each vector. See the Phase 2 section for scoring and evaluation.

## Tools and agents

A tool-using agent can propose an action, receive a result and choose its next step within a budget. This implementation ends after one proposal and a human decision. Chat has no autonomous planning loop. [Tool definitions](../zivra/core/proposals.py) map native Ollama function calls to fixed intent types. Search and task creation permit one validated string argument. Unknown names, extra arguments and multiple calls fail validation. To add a tool, implement and test its trusted handler, define its schema and effect, and test forged approvals and invalid arguments.

The desktop owns the approval dialog. Only its Yes response can invoke the executor through the bounded worker pool. Completed tool output appears in the status area. The model never receives an executor or approval token. Plain prose, quoted commands and retrieved documents cannot initiate dispatch. In-process plugins remain trusted Python code.

## Storage and recovery

[Settings](../zivra/config.py) owns the original SQLite preferences and opt-in command history. The knowledge database uses its own schema version, a uniqueness constraint for hashes and parameterized queries. Ingestion and removal update both the document and passage tables in a transaction. Schema errors propagate without deleting the database. Conversations remain temporary until the user saves a reviewed checkpoint. See [privacy and backups](PRIVACY.md).

## How to test and extend

From the activated project environment, run `python -m pytest -q`. [HTTP integration tests](../tests/test_ai.py) operate a real local socket with synthetic records and exercise Qt controls. [Retrieval tests](../tests/test_knowledge.py) check matches, file limits and removal. Windows adapter tests use controlled substitutes for system calls. These results measure application behavior. Model quality requires a separate real-model evaluation.

[GitHub Actions](../.github/workflows/checks.yml) installs hash-locked dependencies on Linux and Windows, runs tests and the application smoke check, then builds and smoke-tests a Windows folder distribution. Inspect the actual run for your commit before treating the artifact as verified. Extend features in small vertical slices, including UI failure states and at least one test through the normal user entry point.

## Phase 2 implementation

The earlier sections describe the initial platform. The following paths extend that design.

- [Personal memory](../zivra/memory/personal.py) checks consent inside the same SQLite transaction as each write. An import validates the whole batch and rolls back on duplicates or invalid data. Search ranks overlap with category, title, tags and content. [Memory UI](../zivra/ui/memory.py) separates proposing, editing, saving and reopening. A persisted conversation is a manually reviewed checkpoint.
- [Extraction](../zivra/memory/extraction.py) handles bounded text, DOCX main-body XML and PDF text using the existing Qt dependency. [Knowledge](../zivra/memory/knowledge.py) upgrades the original FTS index in place. Passage numbers join lexical and vector results within each document. The [embedding provider](../zivra/memory/embeddings.py) obtains a local model identity including its digest, sends batches to the native Ollama embed endpoint and normalizes vectors. A dot product of unit vectors yields cosine similarity. Reciprocal rank fusion adds 1/(60 + rank) for each ranking containing a candidate. Scores indicate ordering, not answer confidence.
- [Scoped tools](../zivra/tools/local.py) run with a trusted selection context and capability set. Model arguments cannot select new paths. [Native proposals](../zivra/core/proposals.py) remain separate from [trusted dispatch](../zivra/core/assistant.py). The desktop reviews the exact proposed argument before a call. Fixed launch tools bypass application aliases. Document-grounded replies and agent synthesis have no native tool authority.
- [Agent runtime](../zivra/agents/runtime.py) uses fixed plans. A capability-scoped read produces evidence. A second, optional local inference step produces a written report. Starting a step consumes budget. Cancellation and elapsed-time checks surround reads. The [workspace](../zivra/ui/agents.py) reports actual lifecycle events. Add a scoped tool and tests before adding an agent that needs a new capability.
- [Tasks](../zivra/productivity/tasks.py) enforces parent and child relationships with SQLite foreign keys. [Manual workflows](../zivra/productivity/routines.py) validate their ordered steps both when saved and when run. Only built-in report steps can run. [Speech output](../zivra/ui/speech.py) loads Windows SAPI on explicit activation. [Laboratory](../zivra/ui/laboratory.py) displays at most 200 events and requires no external telemetry service.

See [the current handoff and evaluation steps](PHASE-2.md).

## From an objective to a reviewed result

In Command Centre, try `Compare my project and documents`. Selecting Project and Knowledge constructs a request with those two source grants. Preview fixes the order of reads and shows the tools. Run sends each read to a worker and attaches its actual result to the objective as labeled evidence. A failed read preserves earlier results and offers one explicit retry. Selecting local synthesis adds a single final model call with a byte budget divided among the evidence items. The reviewer checks whether cited IDs exist. Read the referenced excerpt to judge factual support. [Command Centre](../zivra/ui/centre.py) · [Objective state transitions](../zivra/ai/orchestration.py)

A saved workflow is an ordered list of validated report actions. At execution each step re-enters the scoped tool registry. A schedule stores local due time and recurrence. The poller claims a due occurrence and advances the schedule in a transaction before starting a worker. Two polls cannot claim the same occurrence. A crash after the claim can leave an incomplete run. [Editor and polling](../zivra/ui/routines.py) · [Storage and claims](../zivra/productivity/routines.py)

To build your own extension or reproduce the acceptance evidence, follow the [extension guide](EXTENDING-ZIVRA.md) and [Phase 3 handoff](PHASE-3.md).

## Release engineering

A scheduled occurrence is claimed before dispatch. Startup reconciles abandoned claims under the profile's single-instance lock. A saved objective can restore historical reads under fresh permissions. Restoring an archive rebuilds validated logical records in a fresh profile. Follow these paths when adding a persistent capability. [Workflow store](../zivra/productivity/routines.py) · [Checkpoints](../zivra/agents/checkpoints.py) · [Backup format](../zivra/backup.py)

The Windows job tests the executable, compares its ProductVersion with the Python version, then hashes the folder. For a new capability, distinguish a deterministic application assertion from a live-model observation and a physical-device test. [Phase 4 procedures](PHASE-4.md) · [Release checklist](RELEASE-CHECKLIST.md)
