# Engineering guide

## Follow a request

Start at [the entry point](../zivra/__main__.py). It acquires the single-instance guard, creates the Qt application and opens [MainWindow](../zivra/ui/main_window.py). The page you choose determines the authority of the request.

**Commands.** A typed command or recognized voice input goes through [Assistant](../zivra/core/assistant.py) and the [classifier](../zivra/core/commands.py). The result is an Intent. The [plugin manager](../zivra/plugins/manager.py) checks a bundled plugin's capabilities and dispatches it. The voice page currently submits recognized commands directly.

**AI Chat.** [ChatPage](../zivra/ui/ai_chat.py) selects a session, assembles messages and starts the selected model. The [provider contract](../zivra/ai/provider.py) describes discovery, streaming, completion and cancellation. [Ollama](../zivra/ai/ollama.py) discovers models with GET /api/tags and sends an ordered list of role/content messages to POST /api/chat. Model weights and inference belong to Ollama. A new provider should implement the same lifecycle. Remote providers need a separate consent and secret-storage design.

## Streaming and bounded memory

A TCP read may contain half a JSON record or several. The Ollama adapter buffers through newline boundaries, decodes completed records and emits visible answer fragments. The terminal record completes the turn and may contain token counts. The chat widget inserts fragments as plain text. A real elapsed-time clock measures latency. Stop aborts the active reply. A timeout, malformed stream or early EOF preserves the last completed transcript and leaves the user's question available.

[Context assembly](../zivra/ai/conversation.py) reserves room for the prompt and question first, then fits whole recent exchanges in reverse order. The budget uses UTF-8 byte counts plus per-message overhead as a conservative heuristic. Actual tokenization and chat templates vary by model. The server receives a 4096-token context request. Older turns can disappear from model context before they disappear from the visible session. The app holds up to 12 sessions with bounded transcripts. Generation has one slot and one explicit attempt. Users can retry after an error.

## Retrieval and sources

[Knowledge](../zivra/memory/knowledge.py) reads a selected UTF-8 file, hashes its bytes, and stores overlapping 480-character chunks with passage numbers. SQLite FTS5 builds an inverted index. BM25 ranks matches to the question's terms within the selected document. The top two passages appear in the [knowledge page](../zivra/ui/knowledge.py). Ask starts a new chat with these passages and an instruction to cite evidence. Follow-ups reuse this evidence. Search again from Knowledge to retrieve different passages. The visible source excerpts let a reader check a model's citations. Answers can still be wrong.

Vector retrieval is a future extension. An embedding model maps each chunk and query to numerical vectors. Ranking them by cosine similarity can find related concepts with different wording. A practical extension would store each vector with its embedding model identifier and chunk ID, re-embed after a model change, then evaluate the ranking against the current keyword baseline.

## Tools and agents

A tool-using agent can propose an action, receive a result and choose its next step within a budget. This implementation ends after one proposal and a human decision. There is no autonomous planning loop. [Tool definitions](../zivra/core/proposals.py) map native Ollama function calls to two fixed intents. Both require an empty argument object. Unknown names, extra arguments and multiple calls fail validation. To add a tool, implement and test its trusted handler, define its schema and effect, and test forged approvals and invalid arguments.

The desktop owns the approval dialog. Only its Yes response can invoke the executor through the bounded worker pool. Completed tool output appears in the status area. The model never receives an executor or approval token. Plain prose, quoted commands and retrieved documents cannot initiate dispatch. In-process plugins remain trusted Python code.

## Storage and recovery

[Settings](../zivra/config.py) owns the original SQLite preferences and opt-in command history. The knowledge database uses its own schema version, a uniqueness constraint for hashes and parameterized queries. Ingestion and removal update both the document and passage tables in a transaction. Schema errors propagate without deleting the database. Conversations remain in memory. See [privacy and backups](PRIVACY.md).

## How to test and extend

From the activated project environment, run `python -m pytest -q`. [HTTP integration tests](../tests/test_ai.py) operate a real local socket with synthetic records and exercise Qt controls. [Retrieval tests](../tests/test_knowledge.py) check matches, file limits and removal. Windows adapter tests use controlled substitutes for system calls. These results measure application behavior. Model quality requires a separate real-model evaluation.

[GitHub Actions](../.github/workflows/checks.yml) installs hash-locked dependencies on Linux and Windows, runs tests and the application smoke check, then builds and smoke-tests a Windows folder distribution. Inspect the actual run for your commit before treating the artifact as verified. Extend features in small vertical slices, including UI failure states and at least one test through the normal user entry point.
